"""Offline Xenia pacing checks. Run with -B and all three TEMP variables set to a private Sweet lease."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PATCH = HERE / 'xenia-io.patch'
PINS = {
    'src/xenia/emulator.cc': '7b980249a9c5aae10b07b066e144650ae8eb0b67a5c8a6c5cb2eb3d700bbc593',
    'src/xenia/kernel/xfile.cc': '4cc7e70fd5fedb4e3332e87943e5dfd036f86a16c8fd9bb821b02d59fdc3f39d',
    'src/xenia/kernel/xboxkrnl/xboxkrnl_io_info.cc': '8844eff40c5ce1242a974ada9c0b2f1ca5ebd9c7091416c1d6bab6ea43072a1a',
}
KEYS = ('DVD_READ', 'DVD_SEEK', 'HDD_READ', 'HDD_WRITE', 'HDD_SEEK')


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def run(work, snapshot):
    if snapshot:
        for name, expected in PINS.items():
            raw = (snapshot / name).read_bytes()
            check(sha256(raw).hexdigest() == expected, name)
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    apply = ['git', 'apply', '--whitespace=error']
    if not snapshot:
        apply.append('--include=src/xenia/kernel/helworks_io.h')
    subprocess.run([*apply, '--check', str(PATCH)], check=True, cwd=work)
    subprocess.run([*apply, str(PATCH)], check=True, cwd=work)
    if snapshot:
        hooks = (work / 'src/xenia/kernel/xfile.cc').read_text()
        for method, count in [('ReadSync', 'bytes_read'), ('WriteSync', 'bytes_written')]:
            call = hooks.index('file_->' + method)
            gate = hooks.index('if (XSUCCEEDED(result) && ' + count + ')', call)
            end = hooks.index('helworks_io::model().finish(', gate)
            check(end < hooks.index('NotifyIOCompletionPorts(', call), 'completion before pacing')
        check(hooks.count('helworks_io::model().finish(') == 2, 'duplicate hook')
        volume = (work/'src/xenia/kernel/xboxkrnl/xboxkrnl_io_info.cc').read_text()
        check(volume.count('helworks_io::model().volume(') == 1, 'missing volume hook')
        check('if (!helworks_io::model().valid())' in (work/'src/xenia/emulator.cc').read_text(), 'setup')

    binary = work / 'test_io.exe'
    subprocess.run(['g++', '-std=c++20', '-O2', '-Wall', '-Wextra', '-Werror', '-pthread',
                    '-I', str(work/'src'), str(HERE/'io_test.cc'), '-o', str(binary)], check=True, cwd=work)
    base = {k: v for k, v in os.environ.items() if not k.upper().startswith('HELWORKS_')}

    def launch(env, sample=False, valid=True):
        directory = Path(tempfile.mkdtemp(dir=work, prefix='sample-')) if sample else work
        result = subprocess.run([str(binary)] + ([str(directory)] if sample else []), cwd=directory, timeout=10,
                                env={**base, **{'HELWORKS_'+k: v for k, v in env.items()}},
                                capture_output=True, text=True)
        lines = result.stderr.splitlines()
        if not valid:
            check(result.returncode == 2 and len(lines) == 1 and lines[0].startswith('HELWORKS_IO_ERROR '),
                  'invalid setting accepted ' + str(env))
            return
        check(result.returncode == 0 and lines[0].startswith('HELWORKS_IO '), result.stderr)
        config = json.loads(lines[0].split(' ', 1)[1])
        check(config['platform'] == 'x360' and config['clock'] == 'host_steady', config)
        if config['mode'] == 'bypass':
            check(len(lines) == 1, 'bypass counters')
        else:
            check(len(lines) == 2 and lines[1].startswith('HELWORKS_IO_STATS '), lines)
        return config, lines, result.stdout

    config, _, _ = launch({}, True)
    check(config['mode'] == 'bypass' and 'run_id' not in config, config)
    for key in KEYS:
        for invalid in ('0', '17', '-1', 'x', '1.5', '', ' 2', '03'):
            launch({key: invalid}, valid=False)
        for value in (1, 2, 16):
            config, _, _ = launch({'IO_MODE': 'model', key: str(value)})
            check(config['io'] == {k.lower(): value if k == key else 1 for k in KEYS}, config)
    for key, value in [('IO_MODE', 'speed'), ('DVD_SEEK_US', '1000001'), ('DVD_READ_BPS', '0'),
                       ('HDD_SEEK_US', '-1'), ('DVD_CAPACITY_MIB', '65537'), ('HDD_CAPACITY_MIB', '4194305'),
                       ('HDD_READ_BPS', '4000000001'), ('HDD_WRITE_BPS', '65535'),
                       ('IO_RUN_ID', 'f'*31), ('IO_RUN_ID', 'g'*32)]:
        launch({key: value}, valid=False)
    env = dict(IO_MODE='model', IO_RUN_ID='abC0'*8, DVD_READ_BPS='1000000', DVD_SEEK_US='40000',
               HDD_READ_BPS='1000000', HDD_WRITE_BPS='1000000', HDD_SEEK_US='12000',
               HDD_SEEK='2', DVD_CAPACITY_MIB='8192', HDD_CAPACITY_MIB='131072',
               DVD_READ='4', DVD_SEEK='2', HDD_READ='8', HDD_WRITE='16')
    config, lines, out = launch(env, True)
    check(config['run_id'] == env['IO_RUN_ID'] and config['mode'] == 'paced', config)
    check(config['baseline'] == dict(dvd_read_bps=1000000, dvd_seek_us=40000,
                                    hdd_read_bps=1000000, hdd_write_bps=1000000, hdd_seek_us=12000), config)
    check(config['capacity_mib'] == dict(dvd=8192, hdd=131072), config)
    stats = json.loads(lines[1].split(' ', 1)[1])
    check(stats == dict(platform='x360', run_id=env['IO_RUN_ID'], dvd_bytes=10000, dvd_seeks=1,
                        hdd_read_bytes=10000, hdd_write_bytes=10000, hdd_seeks=1), stats)
    check(int(out) >= 30375, 'actual wait shorter than scheduled')
    bypass, _, _ = launch(dict(env, IO_MODE='bypass'), True)
    check(bypass['mode'] == 'bypass', bypass)
    print('PASS', 'full patch' if snapshot else 'header only', 'sample_us', int(out))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expires', required=True, type=datetime.fromisoformat)
    parser.add_argument('--snapshot', action='store_true', help='Use pinned input files in LEASE/snapshot')
    args = parser.parse_args()
    lease = Path(os.environ['TMPDIR'])
    check(lease.is_absolute() and lease.resolve(strict=True) == lease and
          lease.parent == Path('C:/sweet-temp') and lease.name.startswith('agent-') and
          all(os.environ[k] == str(lease) for k in ('TEMP', 'TMP', 'TMPDIR')) and
          datetime.now(timezone.utc) < args.expires, 'expected a current private Sweet Storage lease')
    with tempfile.TemporaryDirectory(dir=lease, prefix='io-check-') as temp:
        run(Path(temp), lease/'snapshot' if args.snapshot else None)

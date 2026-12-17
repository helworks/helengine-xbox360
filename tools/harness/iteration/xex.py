"""Recompile just the Harness C# units and relink against a verified X360 Release build."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from time import perf_counter

import gameplay

sys.path.insert(0, str(gameplay.REPO / 'tools'))
import xexcheck
import xexpack

GUEST = gameplay.REPO / 'src/platform/xenia_guest'
HEADER = 'HarnessSceneComponent.hpp'
BASE = 0x82000000
PRESENT = '_ZN21HarnessSceneComponent11PresentCodeEv'


def match_text(data, address, code):
    """Compare the entire linked .text in the uncompressed XEX with its ELF counterpart."""
    offset = struct.unpack_from('>I', data, 8)[0] + address - BASE
    if data[:4] != b'XEX2' or address < BASE or not code or data[offset:offset+len(code)] != code:
        raise ValueError('XEX does not contain the linked ELF code')


def compare_header(original, actual, gain):
    """Reject stale output, additional edits and changes to the class layout."""
    expected = f'CodeGain = {gain}U;'.encode()
    if original.count(b'CodeGain = 3U;') != 1 or original.split(b'CodeGain = 3U;') != actual.split(expected):
        raise ValueError('Unexpected generated header change')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stage(root, core, objects):
    """Snapshot one validated build. Never execute the CLI's cached shell scripts."""
    manifest = json.loads((objects / 'objects.json').read_bytes())
    names = []
    for obj in manifest['objects']:
        name = obj['name']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+\.o', name) or digest(objects / name) != obj['sha256'].lower():
            raise ValueError(f'Invalid object {name}')
        names.append(name)
    content = 'content.S.o'
    if digest(objects / content) != (objects / 'content-object.sha256').read_text().strip().lower():
        raise ValueError('Content hash mismatch')
    names.append(content)
    if len(set(names)) != len(names) or 'scene_catalog_generated.cpp.o' not in names:
        raise ValueError('Incomplete or duplicate platform objects')
    (root / 'objects.txt').write_text(''.join('objects/' + name + '\n' for name in names), newline='\n')

    unity = (core / 'helengine_core_unity.cpp').read_text(encoding='utf-8-sig')
    archive = objects.parent / 'x360-core/libhelcore.a'
    if ('HarnessSceneComponent' in unity or
            digest(archive) != 'c4d883f6897f122ac4f234bac54394b6e65e4b992b6629f91f489cffab1c9be7' or
            digest(objects / 'objects.json') != 'ce7b3e92a9e1ad9e4b7b4ea8d42606f23d744fb2370083282e717181f0aea70e'):
        raise ValueError('Unrecognized Release link probe fixture')
    game = ['HarnessSceneComponent.cpp', 'HarnessState.cpp']
    lines = ''.join(f'#include "game/{name}"\n' for name in game)
    (root / 'gameplay.cpp').write_text(lines)
    with tarfile.open(root / 'source.tar', 'w') as tar:
        for name in ('gameplay.cpp', 'objects.txt'):
            tar.add(root / name, name)
        tar.add(GUEST, 'guest')
        tar.add(core, 'core')
        tar.add(archive, 'libhelcore.a')
        for name in names:
            tar.add(objects / name, 'objects/' + name)


def command(root):
    script = Path(__file__).with_name('worker.sh').read_text()
    (root / 'worker.sh').write_text(script, newline='\n')
    image = json.loads((gameplay.REPO / 'tools/config.local.json').read_bytes())['docker_image']
    if not re.fullmatch(r'devkitpro/devkitppc@sha256:[0-9a-f]{64}', image):
        raise ValueError('Expected a pinned devkitPPC image')
    return ['docker', 'run', '--platform=linux/amd64', '--network=none', '--read-only', '--pull=never',
            '--rm', '--cpus=2', '-i', '-v', f'{root}:/slot', '--tmpfs', '/slot/ram:rw,exec,size=1g',
            image, 'bash', '/slot/worker.sh']


def expect(process, root, message):
    reply = process.stdout.readline().strip()
    if reply != message:
        log = root / 'native.log'
        detail = log.read_bytes()[-2400:].decode(errors='replace') if log.exists() else ''
        raise RuntimeError(f'devkitPPC expected {message!r}, received {reply!r}\n{detail}')


class Checks:
    """Pass the platform checker a fail-fast reporter to avoid logging every import."""
    @staticmethod
    def ok(condition, message):
        if not condition:
            raise ValueError(message)


def native_gain(code):
    """Check GCC's shift-add multiply and increment against the independent UI immediate."""
    if len(code) % 4:
        raise ValueError('Unaligned PowerPC function')
    words = [word for word, in struct.iter_unpack('>I', code)]
    found = []
    for index, word in enumerate(words):
        if word & 0xfc0007ff != 0x5400003c and word & 0xfc0007ff != 0x5400003a:
            continue
        source = word >> 21 & 31
        target = word >> 16 & 31
        shift = word >> 11 & 31
        if source == target or shift not in (1, 2) or (word & 0x7ff) != (31 - shift) * 2:
            continue
        # slwi t,s,n / add t,t,s / addi t,t,1. Scheduling may interleave loads.
        add = 0x7c000214 | target << 21 | target << 16 | source << 11
        inc = 0x38000001 | target << 21 | target << 16
        if add in words[index+1:index+10]:
            position = words.index(add, index+1)
            if inc in words[position+1:position+10]:
                found.append((1 << shift) + 1)
    if len(found) != 1 or (0x38800000 | found[0]) not in words:
        raise ValueError('Missing or ambiguous PresentCode gain')
    return found[0]


def compare_pair(a, b, start, end):
    """Only two instructions inside PresentCode may differ in the entire XEX."""
    if not 0 <= start < end <= len(a) or a[:start] != b[:start] or a[end:] != b[end:]:
        raise ValueError('XEX changed outside PresentCode')
    if native_gain(a[start:end]) != 3 or native_gain(b[start:end]) != 5:
        raise ValueError('Wrong gain transition')
    changes = [i for i in range(start, end, 4) if a[i:i+4] != b[i:i+4]]
    if len(changes) != 2:
        raise ValueError('Expected exactly two changed PowerPC instructions')
    return changes


def inspect_image(folder, *, build=False):
    """Read and verify the artifacts. Only the build path may create an XEX."""
    elf = xexpack.ElfImage((folder / 'game.elf').read_bytes())
    symbols = xexpack.parse_nm((folder / 'game.nm').read_text(encoding='ascii'))
    imports = xexpack.parse_imports((GUEST / 'imports.inc').read_text())
    required = ['_start', 'hel_demo_main', 'hel_video_init', 'hel_frame_present', 'hel_vdswap',
                PRESENT]
    xexcheck.check_elf(Checks, elf, symbols, required)
    if build:
        data = xexpack.build_xex(elf, symbols, imports, BASE, 0x10000, 0x40000, 0x1000, {})
        (folder / 'game.xex').write_bytes(data)
    data = (folder / 'game.xex').read_bytes()
    xexcheck.check_xex(Checks, data, elf, symbols, imports)
    text, = [s for s in elf.sections if s['name'] == '.text']
    match_text(data, text['addr'], elf.data[text['offset']:text['offset'] + text['size']])
    address, kind = symbols[PRESENT]
    end = min(value for value, _ in symbols.values() if value > address)
    if kind != 'T' or not text['addr'] <= address < end <= text['addr'] + text['size']:
        raise ValueError('PresentCode is outside .text')
    origin = struct.unpack_from('>I', data, 8)[0] - BASE
    first, last = origin + address, origin + end
    return dict(xex=sha256(data).hexdigest(), elf=sha256(elf.data).hexdigest(),
                gain=native_gain(data[first:last]), presentOffset=first, presentEnd=last)


def elapsed(start):
    return round((perf_counter() - start) * 1000)


def iterate(root, process):
    records = []
    with gameplay.session() as build:
        baseline = None
        for index, variant in enumerate('ABA'):
            start = perf_counter()
            source = gameplay.INPUTS / 'pair' / variant / gameplay.MODULE
            gain, = re.findall(rb'\bCodeGain = (\d+)u;', (source / gameplay.CS[0]).read_bytes())
            if int(gain) != (3, 5, 3)[index]:
                raise ValueError('Unexpected CodeGain in the C# pair')
            converted, conversion = build(source)
            if baseline is None:
                baseline = converted
            folder = root / f'edit-{index}'
            folder.mkdir()
            for name in gameplay.UNITS:
                expected = (baseline / name).read_bytes()
                actual = (converted / name).read_bytes()
                if name == HEADER:
                    compare_header(expected, actual, int(gain))
                elif actual != expected:
                    raise ValueError(f'{name} differs from the baseline')
                shutil.copyfile(converted / name, folder / name)
            native_start = perf_counter()
            process.stdin.write(folder.name + '\n')
            process.stdin.flush()
            expect(process, root, folder.name)
            native_ms = elapsed(native_start)
            pack_start = perf_counter()
            checked = inspect_image(folder, build=True)
            if checked['gain'] != int(gain):
                raise ValueError('PowerPC gain differs from C#')
            record = dict(**checked, variant=variant, conversionMs=conversion, nativeMs=native_ms,
                          packCheckMs=elapsed(pack_start), totalMs=elapsed(start))
            print(json.dumps(record), flush=True)
            records.append(record)
    return records


def validate_repetition(records):
    for name in ('elf', 'xex'):
        a, b, repeat = [record[name] for record in records]
        if a == b or a != repeat:
            raise ValueError(f'{name} did not reproduce A/B/A')


def verify(root):
    """Reopen A/B/A independently of Roslyn, Docker, the packer and result.json."""
    records = [inspect_image(root / f'edit-{i}') for i in range(3)]
    validate_repetition(records)
    changes = compare_pair((root / 'edit-0/game.xex').read_bytes(), (root / 'edit-1/game.xex').read_bytes(),
                           records[0]['presentOffset'], records[0]['presentEnd'])
    print(json.dumps(dict(changedWordOffsets=changes, gains=[r['gain'] for r in records])), flush=True)
    return records, changes


def run():
    base = gameplay.shared.sweet_root()
    cache = gameplay.BUILD / 'helengine-x360/cache'
    profile = 'b/x360/Release/release'
    project, = (cache / 'v2').glob(f'*/{profile}')
    core = project / 'generated-core'
    objects, = project.glob('native/*/x360-image-objects')
    root = Path(tempfile.mkdtemp(dir=base, prefix='x360-iteration-'))
    print(root, flush=True)
    started = perf_counter()
    stage(root, core, objects)
    with subprocess.Popen(command(root), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                          env=gameplay.shared.leased_environment(os.environ)) as process:
        process.stdin.reconfigure(newline='\n')
        try:
            expect(process, root, 'ready')
            setup = dict(linkProbeOnly=True, emulatorRun=False, setupMs=elapsed(started))
            print(json.dumps(setup), flush=True)
            records = iterate(root, process)
        finally:
            process.stdin.close()
    if process.returncode:
        raise RuntimeError('Docker worker failed')
    verified, changes = verify(root)
    if any(checked.items() - measured.items() for checked, measured in zip(verified, records, strict=True)):
        raise RuntimeError('Artifacts changed before independent verification')
    result = dict(**setup, records=records, changedWordOffsets=changes)
    (root / 'result.json').write_text(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--link-probe', action='store_true', help='link with the pinned old Release catalog without Code')
    mode.add_argument('--verify', type=Path, help='independently verify an existing iteration directory')
    args = parser.parse_args()
    if args.verify:
        verify(args.verify)
    else:
        run()

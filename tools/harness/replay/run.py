"""Play a saved input script from a cold boot inside the pinned Code container."""
import json
import os
from pathlib import Path
import socket

import code_run as code
from timeline import BINARY, PRESENT, XEX, actions, digest, load_plan, mask, require

private = code.private
root = private.WORK
title = Path('/pair/A/game.xex')
binary = private.JIT / 'xenia_canary'


def play(call, plan, report):
    call('bootstrap', {})
    launch = call('launch_plan', dict(system='x360', content_path=str(title)))
    args = dict(launch['preferred_launcher']['args'], start_frozen=True)
    require(args['system'] == 'x360' and args['content_path'] == str(title), 'launcher')
    display, _ = code.surface.private()
    require(not code.surface.windows(display), 'occupied display')
    opened = call('launch', args)
    identity = report['launch'] = opened['launch_id']
    try:
        status = call('status', {})
        private.a.check_status(status, identity, 0)
        pid = status['runtime_instance']['emulator_pid']
        exe = Path('/proc') / str(pid) / 'exe'
        require(opened['connected'] and opened['launched'] and opened['pid'] == pid and
                status['launch_start']['controlled'] and exe.resolve(strict=True) == binary and
                digest(exe) == BINARY and status['emulator_identity']['content'] == str(title)
                and digest(title) == XEX, 'launch binding')
        owner = report['owner'] = code.surface.bind(display, pid)
        frame, held = 0, []
        for method, arg in actions(plan['script'],plan['stop'],plan['checks']):
            if method == 'sample':
                require(arg == frame, 'sample position')
                before = private.a.read_registers(call, frame)
                image = root / f'frame-{frame}.png'
                png = call('screenshot', {'save_path': str(image)})['provenance']
                require(png['frame'] == frame and png['freshness'] == 'current' and
                        png['sha256'] == digest(image), 'screenshot')
                for address, size in ((code.start,code.length), (0x83c9337c,4)):
                    data = call('read_memory', dict(memory_type='vm',address=address,length=size))
                    require(data['execution_state']=='frozen' and data['frame']==frame, 'VM stop')
                    value = bytes.fromhex(data['hex'])
                    if size == 4:
                        require(value == frame.to_bytes(4,'big'), 'guest frame')
                    else:
                        require(code.sha256(value).hexdigest() == PRESENT, 'guest instructions')
                require(private.a.read_registers(call, frame) == before, 'CPU drift')
                print('sample',frame,held,before['cpu.code.tick'],png['sha256'],flush=True)
            else:
                if method == 'set_input':
                    result = call('debug', dict(operation='set_input', arguments=arg,
                                                known_capability_revision=status['capability_revision']))
                else:
                    result = call(method,arg)
                if method == 'step':
                    require(result['frame_before']==frame and result['completed']==arg['count'], 'step')
                    frame += arg['count']
                elif method == 'tap':
                    require(result['tapped'] == arg['buttons'], 'navigation')
                    frame += arg['press_frames'] + arg['after_frames']
                else:
                    held = arg['buttons']
                    require(result['applied_buttons']==held and int(result['applied_mask'],16)==mask(held),
                            'input mismatch')
            status = call('status', {})
            private.a.check_status(status, identity, frame)
            require(code.surface.windows(display)==[owner] and status['input_override']['pressed_mask']==mask(held),
                    'owner or buttons changed')
    finally:
        result = call('stop', {'launch_id': identity})
        require(result['stopped'] and result['processes']['completed'], 'stop')


def main():
    plan = load_plan(root/'plan.json')
    build = private.a.checked_json(private.JIT/'result.json', os.environ['BUILD_SHA'])
    require(build['base']==code.BASE_RESULT and build['sites']==list(code.SITES) and
            digest(binary)==build['binary']==BINARY and digest(title)==XEX and
            digest(code.admit.SERVER)==code.admit.SERVER_SHA, 'build pins')
    for name, pin in build['outputs'].items():
        require(digest(private.JIT/'src/xenia'/name)==pin, 'private source')
    for name in ('emu-home','runtime'):
        (root/name).mkdir()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = str(sock.getsockname()[1])
    env = dict(os.environ, EMUCAP_REPO_ROOT=str(private.d.EMU), EMUCAP_PORT=port,
               EMUCAP_EMU_HOME=str(root/'emu-home'), EMUCAP_NATIVE_RUNTIME_DIR=str(root/'runtime'),
               EMUCAP_XENIA_DETERMINISTIC='1', EMUCAP_DET_TRACE='0', EMUCAP_XENIA_SCHED_TRACE='0',
               EMUCAP_XENIA_EXE=str(binary), EMUCAP_XENIA_BIN=str(private.d.NATIVE/'emucap-xenia-host'))
    report = dict(qualification=False, plan=digest(root/'plan.json'), binary=BINARY, xex=XEX)
    client = private.Mcp(str(code.admit.SERVER),env,str(root))
    try:
        with (root/'calls.jsonl').open('x') as stream:
            require(digest(Path('/proc')/str(client.proc.pid)/'exe')==code.admit.SERVER_SHA, 'MCP')
            play(private.journal(client,stream),plan,report)
    finally:
        client.close()
    report['calls'] = digest(root/'calls.jsonl')
    (root/'diagnostic.json').write_text(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()

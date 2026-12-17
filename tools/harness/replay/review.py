"""Reconstruct each cold boot from the MCP journal and reopen the guest PNG files."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from timeline import BASE, BINARY, PRESENT, XEX, actions, digest, fork, load_plan, mask, require

TITLE = '/pair/A/game.xex'
CODE = 0x8201e694
FRAME = 0x83c9337c


def read_hud(bank, frame):
    """Read strings captured at the PowerPC HUD setters and check executed instructions."""
    require(all(type(bank.get(f'cpu.r{i}')) is int for i in range(32)) and
            all(type(bank.get(key)) is int for key in ('cpu.lr','cpu.ctr','thread.id')),
            'incomplete PPC register file')
    row = {k[9:]:v for k,v in bank.items() if k.startswith('cpu.code.')}
    for name in ('label','value'):
        size = row[name]
        require(0 < size <= 48, 'HUD length')
        row[name] = b''.join(row[f'{name}.{i}'].to_bytes(8,'little')
                             for i in range(0,size,8))[:size].decode('ascii')
    tick = frame - 229
    require(row['frame']==frame-1 and row['tick']==tick and row['hits']==tick+1 and
            row['thread']==bank['thread.id']>0 and row['valid']==1, 'Code identity or tick')
    require(row['li']==0x38800003 and row['shift']==0x56bc083c and row['gain']==3 and
            row['product']==3*tick and row['result']==3*tick+1 and row['label']=='REV 1  GAIN 3'
            and row['value']==f'RESULT {3*tick+1}', 'HUD or arithmetic')
    return dict(tick=tick, label=row['label'], value=row['value'])


def inspect(root):
    plan = load_plan(root/'plan.json')
    receipt = json.loads((root/'diagnostic.json').read_bytes())
    require(receipt['qualification'] is False and receipt['plan']==digest(root/'plan.json') and
            receipt['calls']==digest(root/'calls.jsonl') and receipt['xex']==XEX and
            receipt['binary']==BINARY, 'identity or artifact hash')
    rows = [json.loads(row) for row in (root/'calls.jsonl').read_bytes().splitlines()]
    previous = 0
    for index, row in enumerate(rows,1):
        require(row['i']==index and row['failed'] is False and previous<=row['start_ns']<=row['end_ns'],
                'journal order or failure')
        previous = row['end_ns']
    events = iter(rows)

    def take(name, args):
        event = next(events)
        require(event['name']==name and event['args']==args, f'unexpected call {event["i"]}, expected {name}')
        return event['result']

    take('bootstrap', {})
    proposed = take('launch_plan', dict(system='x360', content_path=TITLE))
    request = dict(proposed['preferred_launcher']['args'], start_frozen=True)
    opened = take('launch', request)
    identity = receipt['launch']
    require(request['content_path']==TITLE and request['system']=='x360' and
            opened['launch_start']['controlled'] is True and opened['launch_id']==identity
            and opened['pid']==receipt['owner']['pid'], 'boot identity')
    frame, held = 0, []

    def status():
        state = take('status', {})
        require(state['frame']==frame and state['state']=='frozen' and state['system']=='x360' and
                state['runtime_instance']['launch_id']==state['emulator_identity']['launch_id']==identity and
                state['runtime_instance']['emulator_pid']==opened['pid'] and
                state['emulator_identity']['content']==TITLE and state['input_override']['observable'] and
                state['input_override']['pressed_mask']==mask(held), 'status or held mask')
        return state['capability_revision']

    def cpu():
        reply = take('get_state', dict(cpu='main_thread'))
        require(reply['execution_state']=='frozen' and reply['frame']==frame and
                reply['cpu']=='main_thread', 'register stop')
        return reply['state']

    revision = status()
    samples = {}
    for method, args in actions(plan['script'], plan['stop'], plan['checks']):
        if method == 'step':
            reply = take(method,args)
            require(reply['state']=='frozen' and reply['status']=='completed' and
                    reply['requested']==reply['completed']==args['count'] and
                    reply['frame_before']==frame and reply['frame']==frame+args['count'], 'step')
            frame += args['count']
        elif method == 'tap':
            reply = take(method,args)
            require(reply['state']=='frozen' and reply['tapped']==args['buttons'] and
                    all(reply[k]==args[k] for k in ('press_frames','after_frames')), 'menu tap')
            frame += args['press_frames'] + args['after_frames']
        elif method == 'set_input':
            reply = take('debug', dict(operation='set_input',arguments=args,known_capability_revision=revision))
            held = args['buttons']
            require(reply['applied'] is True and reply['status']=='completed' and
                    reply['applied_buttons']==held and int(reply['applied_mask'],16)==mask(held), 'input')
        else:
            require(args==frame and frame not in samples, 'sample position')
            before = cpu()
            name = f'frame-{frame}.png'
            image = take('screenshot',dict(save_path='/trial/'+name))['provenance']
            png = (root/name).read_bytes()
            require(png.startswith(b'\x89PNG\r\n\x1a\n') and image['frame']==frame and
                    image['state']=='frozen' and image['freshness']=='current' and image['byte_len']==len(png)
                    and image['sha256']==sha256(png).hexdigest(), 'guest image')
            for addr,length in ((CODE,2300),(FRAME,4)):
                data = take('read_memory', dict(memory_type='vm',address=addr,length=length))
                raw = bytes.fromhex(data['hex'])
                require(data['frame']==frame and data['address']==addr and data['memory_type']=='vm' and
                        data['execution_state']=='frozen' and len(raw)==length and
                        (raw==frame.to_bytes(4,'big') if addr==FRAME else sha256(raw).hexdigest()==PRESENT),
                        'PowerPC VM')
            require(before==cpu(), 'register drift')
            fingerprint = sha256(json.dumps(before,sort_keys=True).encode()).hexdigest()
            samples[frame] = dict(image=image['sha256'], cpu=fingerprint, held=held, **read_hud(before,frame))
        revision = status()
    stop = take('stop', dict(launch_id=identity))
    require(next(events,None) is None and stop['stopped'] and stop['processes']['completed'] and
            frame==plan['stop'], 'stop or extra call')
    elapsed = (rows[-1]['end_ns'] - rows[0]['start_ns']) / 1e9
    return dict(trial=root.name, launch=identity, samples=samples, plan=plan, journal=receipt['calls'],
                receipt=digest(root/'diagnostic.json'), calls=len(rows), mcp_seconds=elapsed)


def compare(original, replay, split=None):
    end = max(replay) if split is None else split
    prefix = {f:v for f,v in original.items() if f<=end}
    require(end in prefix and prefix=={f:v for f,v in replay.items() if f<=end},
            'prefix mismatch at or before frame '+str(end))
    if split is not None:
        require(replay.keys()==original.keys() and
                any(replay[f]['image']!=original[f]['image'] for f in original if f>split),
                'missing raster divergence')


def branch_point(original, candidate):
    """Derive the split from inputs, even when guest images later converge."""
    frame = BASE
    require(len(candidate)==len(original)+1, 'expected a single branch')
    for offset, (old, new) in enumerate(zip(original,candidate)):
        frame += new[0]
        if old != new:
            break
    else:
        raise ValueError('missing branch')
    require(candidate==fork(original, frame, candidate[offset+1][1]), 'invalid branch')
    return frame


def verify(roots):
    rows = [inspect(path) for path in roots]
    require(len({r['launch'] for r in rows})==len(rows), 'cold boots must be independent')
    first = rows[0]
    checks = []
    for candidate in rows[1:]:
        base, plan = first['plan'], candidate['plan']
        if base['script']==plan['script']:
            compare(first['samples'],candidate['samples'])
            checks.append('replay' if plan['stop']==base['stop'] else 'seek')
        else:
            split = branch_point(base['script'],plan['script'])
            compare(first['samples'],candidate['samples'],split)
            checks.append('branch')
    return dict(qualification=False, checks=checks, boots=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roots',nargs='+',type=Path)
    print(json.dumps(verify(parser.parse_args().roots),indent=2))

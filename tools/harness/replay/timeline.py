"""Controller segments after the deterministic Code menu route. Frames are guest stops."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BASE = 360
ORIGINAL = [[8, ['up']], [3, []], [3, ['right']], [2, []]]
BUTTONS = 'a b x y up down left right start back lb rb ls rs guide'.split()
XEX = 'db67bd1d8ce54c6235f7d36bdc994af8c995c7615b720eae345d064b57841c20'
BINARY = '381576945217442d87bd39d972baca729ac2f8acb29229aed3119a55b29b7a62'
PRESENT = 'b76239e35916f6a5ff43a4e78faf8e373356acb5ee003ee13bfe5cdbe0b75ff4'
ROUTE = [('step', {'count': 60}), ('tap', dict(buttons=['a'], press_frames=12, after_frames=120)),
         ('tap', dict(buttons=['a'], press_frames=12, after_frames=18)), ('step', {'count': 138})]


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def mask(buttons):
    require(type(buttons) is list and all(b in BUTTONS for b in buttons) and
            len(set(buttons)) == len(buttons), 'invalid controller')
    return sum(1 << BUTTONS.index(b) for b in buttons)


def segments(script, stop):
    """Truncate exactly at a frame boundary without releasing the active buttons."""
    require(type(script) is list and script and type(stop) is int, 'invalid script or stop')
    frame, out = BASE, []
    for row in script:
        require(type(row) is list and len(row) == 2, 'expected [duration,buttons]')
        count, buttons = row
        require(type(count) is int and 1 <= count <= 5000, 'invalid duration')
        mask(buttons)
        if frame < stop:
            out.append((min(frame + count, stop), buttons))
        frame += count
    require(BASE <= stop <= frame <= BASE + 5000, 'stop out of bounds')
    return out


def fork(script, frame, buttons):
    """Replace the unplayed tail of one held input, leaving the source immutable."""
    segments(script, frame)
    mask(buttons)
    start = BASE
    for index, (count, held) in enumerate(script):
        end = start + count
        if start < frame < end:
            require(held and mask(held) != mask(buttons), 'expected different held input')
            return script[:index] + [[frame-start, held], [end-frame, buttons]] + script[index+1:]
        start = end
    raise ValueError('fork must split a held input')


def actions(script, stop, checks):
    require(type(checks) is list and all(type(x) is int and BASE <= x <= stop for x in checks)
            and checks == sorted(set(checks)), 'invalid checkpoints')
    frame = BASE
    yield from ROUTE
    yield 'sample', frame
    for end, buttons in segments(script, stop):
        yield 'set_input', dict(port=0, buttons=buttons)
        for point in [x for x in checks if frame < x < end] + [end]:
            yield 'step', dict(count=point-frame)
            yield 'sample', point
            frame = point


def load_plan(path):
    plan = json.loads(path.read_bytes())
    require(set(plan) == {'xex','binary','script','stop','checks','route'} and
            plan['xex'] == XEX and plan['binary'] == BINARY and
            plan['route'] == [[name, args] for name,args in ROUTE], 'wrong title or route')
    list(actions(plan['script'],plan['stop'],plan['checks']))
    return plan


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--seek', type=int)
    parser.add_argument('--fork', type=int)
    parser.add_argument('--buttons', nargs='*', choices=BUTTONS)
    args = parser.parse_args()
    if (args.fork is None) != (args.buttons is None):
        parser.error('use --fork and --buttons together')
    plan = load_plan(args.source) if args.source else dict(xex=XEX, binary=BINARY, route=ROUTE,
                                                           script=ORIGINAL, stop=376, checks=[364])
    if args.seek is not None:
        plan['stop'] = args.seek
        plan['checks'] = [x for x in plan['checks'] if x <= args.seek]
    if args.fork is not None:
        if args.fork >= plan['stop']:
            parser.error('branch must start before stop')
        plan['script'] = fork(plan['script'], args.fork, args.buttons)
        plan['checks'] = sorted(set(plan['checks'] + [args.fork]))
    list(actions(plan['script'], plan['stop'], plan['checks']))
    print(json.dumps(plan, sort_keys=True))

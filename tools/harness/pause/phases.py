"""Verify all game markers, CPU fields, clocks, stopped RAM and title bytes at each check."""
from hashlib import sha256
import json
import os
import time

import private
from observer import admission, controls
from probe import CHUNK, RAM, decode, require
from full_disc import full_reference

DRAW = {"valid", "pc", "word", "next", "successor", "frame", "hits", "thread", "result"}
F600_RAM = "0b91d445624e3c9a9b1bc73eb9860cf3ab6d4e425875fe3adb84ff8465df6d29"
# Physical RAM and all 56 register fields in verify-f466bbf3, same XEX and input route.
CONTROLS = {
    2: ("3549231aa0bd67147f1770b8dfad0e175708bb185755889f889fccb8ec09a5c7",
        "d6dd0b348aeb17b9652b8e82bc82fe88aac39923a016cc25faaecf9525f46857"),
    60: ("8a5eab8bf6a763d1333864635ebae2182a160813622e0f5e35c7086844294f7f",
         "7642a77df815dc64d2bbcd82970979710a503e2bc91996f52b101b7dba0222ce"),
    600: (F600_RAM, "e984485ec6eba925f383ece142fcbca041ad102b65903184cb9fffcb622e9a9b"),
}


def fields(bank, frame, scene):
    draw = {k.removeprefix("cpu.draw."): v for k, v in bank.items() if k.startswith("cpu.draw.")}
    primary = {k: v for k, v in bank.items() if not k.startswith("cpu.draw.")}
    cube = controls.fields(primary)
    require(set(draw) == DRAW and all(type(v) is int for v in draw.values()), "draw schema")
    if frame == 0:
        controls.empty(primary)
        require(draw == {k: int(k == "valid") for k in DRAW}, "stale draw")
    else:
        expected = dict(valid=1, pc=0x8201b2fc, word=0x3fe0842a, next=0x8201b300, successor=0x3bff33c4,
                        result=0xffffffff842a0000, frame=frame - 1, thread=bank["thread.id"], hits=frame)
        require(draw == expected, f"draw witness at {frame}: {draw}")
        require(cube["ticks"] > 0 and bank["thread.id"] > 0, "clock/thread")
        if not scene:
            controls.empty(primary)
    return primary


def flush_export(stream):
    """Persist this validated sample and release its cached pages before the next export."""
    os.fdatasync(stream.fileno())
    os.posix_fadvise(stream.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def validate_export(path, meta, frame, serial, chunks):
    require(meta.keys() == {"frame", "serial", "bytes", "digest"} and
            all(type(x) is int for x in meta.values()) and meta["bytes"] == RAM and
            meta["frame"] == frame and meta["serial"] == serial and 0 <= meta["digest"] < 2**64,
            "export identity")
    require(path.stat().st_size == RAM and not path.is_symlink(), "RAM size")
    whole = sha256()
    blocks = []
    flush = os.environ.get("X360_FLUSH_RAM") == "1"
    with path.open("r+b" if flush else "rb") as stream:
        for offset in range(0, RAM, CHUNK):
            raw = stream.read(CHUNK)
            require(len(raw) == CHUNK and raw == chunks.get(offset, raw), "RAM content")
            whole.update(raw)
            blocks.append(sha256(raw).hexdigest())
        require(not stream.read(1), "trailing RAM")
        if flush:
            flush_export(stream)
    return whole.hexdigest(), blocks


def export(call, launch, frame, serial, root, bank):
    """Require a register call at a single stop plus three independent Emucap physical reads."""
    (root / f"{serial}.request").touch(exist_ok=False)
    result = admission.read_registers(call, frame)
    require({k: v for k, v in result.items() if not k.startswith("cpu.export.")} == bank, "CPU changed")
    meta = {k.removeprefix("cpu.export."): v for k, v in result.items() if k.startswith("cpu.export.")}
    epoch = None
    chunks = {}
    for offset in (0, RAM // 2, RAM - CHUNK):
        spec = dict(memory_type="main", address=offset, length=CHUNK)
        response = call("read_memory_batch", {"ranges": [spec]})
        boundary = response["boundary"]
        epoch = epoch or boundary["stop_epoch"]
        require(response["state"] == "frozen" and response["consistency"] == "frozen_boundary"
                and response["total_bytes"] == CHUNK and boundary["runtime_generation"] == launch
                and boundary["kind"] == "frame_boundary"
                and boundary["clocks"] == [dict(domain="frame", value=frame)]
                and epoch and epoch == boundary["stop_epoch"] == boundary["memory_mapping_epoch"], "RAM epoch")
        block, = response["reads"]
        require(block["index"] == 0, "RAM index")
        chunks[offset] = decode(block, spec)
    digest, hashes = validate_export(root / f"{serial}.bin", meta, frame, serial, chunks)
    with (root / f"{serial}.sha256").open("x") as stream:
        stream.writelines(h + "\n" for h in hashes)
    admission.check_status(call("status", {}), launch, frame)
    require(admission.read_registers(call, frame) == bank, "post-export drift")
    return dict(epoch=epoch, main=digest, physicalBytes=RAM, export=meta)


def run(guard, launch, ref, scene, baseline, report, full=False, recorder=None, frames=False):
    """Preserve a deterministic control route as well as a separate scored route."""
    call = guard.call
    root = private.WORK / "samples"
    root.mkdir()
    initial = call("status", {})
    admission.check_status(initial, launch, 0)
    require(initial["launch_start"]["controlled"] is True, "uncontrolled start")
    fields(admission.read_registers(call, 0), 0, False)
    _, _, menu = full_reference(private.TITLE)
    samples = report["samples"] = []
    policy = os.environ.get("X360_POLICY_SHA256")
    if policy:
        from pathlib import Path
        raw = Path("/harness/policy-v1.json").read_bytes()
        pins = json.loads(raw)["pins"]
        require(full and sha256(raw).hexdigest() == policy and
                report["result"] == pins["buildSha256"] and report["binary"] == pins["emulatorSha256"]
                and report["pins"]["xex"] == pins["contentSha256"], "qualification pins")
        report["policySha256"] = policy
    if os.environ.get("X360_FLUSH_RAM") == "1":
        report["ramPolicy"] = "fdatasync+POSIX_FADV_DONTNEED"

    def observe(phase, frame):
        admission.check_status(call("status", {}), launch, frame)
        obs = private.d.sample(call, launch, ref, scene if phase == "scene" else menu)
        obs["phase"] = phase
        require(obs["frame"] == obs["game"] == frame and obs["launch"] == launch, "game/frame drift")
        primary = fields(obs["registers"], frame, phase == "scene")
        if phase == "scene":
            controls.cube(call, dict(obs, registers=primary), ref)
        obs.update(export(call, launch, frame, len(samples)+1, root, obs["registers"]))
        samples.append(obs)
        return obs

    def advance(count, frame):
        result = call("step", {"count": count})
        require(result["status"] == "completed" and result["state"] == "frozen" and
                result["frame_before"] == frame-count and result["unit"] == "frames" and
                result["requested"] == result["completed"] == count and result["frame"] == frame, "step")

    def step_series(phase, previous, targets):
        prior = None
        for target in targets:
            advance(target - previous, target)
            first = observe(phase, target)
            time.sleep(1.01)
            consistent(first, observe(phase, target))
            if target in CONTROLS:
                cpu = sha256(json.dumps(first["registers"], sort_keys=True).encode()).hexdigest()
                require((first["main"], cpu) == CONTROLS[target], f"control drift F{target}")
            if prior:
                require(first["epoch"] != prior["epoch"] and first["main"] != prior["main"] and
                        first["registers"]["cpu.observed.ticks"] > prior["registers"]["cpu.observed.ticks"]
                        and first["registers"]["thread.id"] == prior["registers"]["thread.id"], "step progress")
            previous, prior = target, first
        return prior

    def cycle(phase, frame):
        def surface_read(kind):
            import surface
            start = recorder.mark()
            owners = surface.windows(recorder.display)
            end = recorder.mark()
            require(owners == [recorder.owner], "Xenia surface changed")
            report.setdefault("surfaces", []).append(dict(phase=phase, kind=kind,
                                                          start=start, end=end, owner=owners[0]))

        def resume(inspect=False):
            reply = guard("resume", {})
            resumed = time.monotonic()
            require(reply["state"] == "running" and reply["status"] == "completed", "resume")
            if inspect:
                time.sleep(0.5)
                surface_read("running")
            running = guard("status", {})["frame"]
            # Fifteen guest frames can finish in less than the two seconds
            # required for 90 real grabs and two quarter-second edge trims.
            # Keep running after the original progress check. Record every grab.
            if inspect:
                remaining = 2.5 - (time.monotonic() - resumed)
                if remaining > 0:
                    time.sleep(remaining)
                    state = guard("status", {})
                    require(state["state"] == "running" and state["frame"] >= running, "short resume")
                    running = state["frame"]
            return running

        def freeze(minimum):
            ack = call("pause", {})
            require(ack["state"] == "frozen" and ack["status"] == "completed"
                    and ack["frame"] >= minimum, "pause")
            admission.check_status(call("status", {}), launch, ack["frame"])
            return ack["frame"]

        before = observe(phase, frame)
        position = resume()
        require(position >= frame + 15, "first advance")
        check_rejection(call, launch)
        stop = freeze(position)
        frozen = time.monotonic_ns()
        first = observe(phase, stop)
        for index in range(4):
            time.sleep(1.01)
            repeated = observe(phase, stop)
            consistent(first, repeated)
            if index == 1:
                surface_read("paused")
        require(freeze(stop) == stop, "second pause")
        again = observe(phase, stop)
        consistent(first, again, same_epoch=False)
        thaw = time.monotonic_ns()
        running = resume(inspect=True)
        second = time.monotonic_ns()
        further = resume()
        require(further >= running + 15, "redundant resume")
        last = freeze(further)
        after = observe(phase, last)
        for a, b in ((before, first), (first, after)):
            require(a["frame"] < b["frame"] and a["main"] != b["main"] and
                    a["registers"]["cpu.observed.ticks"] < b["registers"]["cpu.observed.ticks"]
                    and a["registers"]["thread.id"] == b["registers"]["thread.id"], "advance")
            if phase == "scene":
                controls.progress(*(dict(o, registers=fields(o["registers"], o["frame"], True))
                                    for o in (a,b)))
        report.setdefault("phases", []).append(dict(phase=phase, start=frame, frozen=stop, end=last,
                                                    stopped_ns=frozen, resume_ns=thaw, second_ns=second))
        return last

    if not frames:
        advance(2, 2)
    if full:
        frame = cycle("boot", 2)
        if frame < 60:
            advance(60-frame, 60)
            frame = 60
        frame = cycle("menu", frame)
    elif frames:
        step_series("boot", 0, (2, 3, 6))
        step_series("menu", 6, (56, 57, 60))
        frame = 60
    else:
        observe("boot", 2)
        advance(58, 60)
        observe("menu", 60)
        frame = 60
    for button, after in [("down", 12), ("up", 12), ("a", 120), ("a", 18)]:
        if policy:
            for held, count in (([button], 12), ([], after)):
                state = call("status", {})
                admission.check_status(state, launch, frame)
                response = call("debug", dict(operation="set_input", arguments=dict(port=0, buttons=held),
                                                known_capability_revision=state["capability_revision"]))
                expected = {"a": 1, "up": 16, "down": 32}[button] if held else 0
                require(response["applied_buttons"] == held and int(response["applied_mask"], 16) == expected,
                        "input acknowledgement")
                for delta in (0, count):
                    if delta:
                        frame += delta
                        advance(delta, frame)
                    observed = call("status", {})
                    admission.check_status(observed, launch, frame)
                    require(observed["input_override"]["pressed_mask"] == expected, "button drift")
            continue
        response = call("tap", dict(buttons=[button], press_frames=12, after_frames=after))
        require(response["tapped"] == [button] and response["press_frames"] == 12 and
                response["after_frames"] == after and response["state"] == "frozen", "input")
        frame += 12 + after
        admission.check_status(call("status", {}), launch, frame)
    if full:
        advance(330, frame + 330)
        cycle("scene", frame + 330)
        require(len(samples) == 24 and len(guard.windows) == 9, "incomplete cycles")
        report.update(diagnostic="stable", qualification=False, physicalScan=True)
        return
    if frames:
        last = step_series("scene", frame, (596, 597, 600))
        primary = fields(last["registers"], 600, True)
        controls.compare_reference(dict(last, registers=primary), baseline)
        require(len(samples) == 18 and not guard.windows, "step coverage")
        report.update(diagnostic="stable", qualification=False, physicalScan=True, frameSteps=True)
        return
    advance(330, 600)
    first = observe("scene", 600)
    primary = fields(first["registers"], 600, True)
    controls.compare_reference(dict(first, registers=primary), baseline)
    require(first["main"] == F600_RAM, "F600 differs from full-OOoa5GON")
    repeat = observe("scene", 600)
    require(dict(first, export=repeat["export"]) == repeat and
            first["export"]["digest"] == repeat["export"]["digest"], "repeated sample")
    report.update(diagnostic="stable", qualification=False, physicalScan=True)


def consistent(original, repeat, same_epoch=True):
    expected = dict(original, export=dict(original["export"], serial=repeat["export"]["serial"]))
    if not same_epoch:
        expected["epoch"] = repeat["epoch"]
    require(expected == repeat, "state drift in pause")


def check_rejection(call, launch):
    """The old transport raises on errors. Check the raw last record as well."""
    try:
        call("step", {"count": 1})
    except ValueError as exc:
        require(str(exc) == "step", "unexpected error")
    else:
        raise ValueError("step accepted while running")
    with (private.WORK / "calls.jsonl").open("rb") as stream:
        stream.seek(max(0, stream.seek(0, 2) - (1 << 20)))
        row = json.loads(stream.read().splitlines()[-1])
    reason = json.dumps(row["result"])
    require(row["failed"] is True and row["name"] == "step" and
            ("not_frozen" in reason or "step requires a frozen emulator" in reason), "wrong rejection")
    state = call("status", {})
    require(state["state"] == "running" and state["runtime_instance"]["launch_id"] == launch,
            "running interrupted")

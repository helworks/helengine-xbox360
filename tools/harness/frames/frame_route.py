"""Frame-step protocol replayed unchanged against the live transport and the sealed journal."""
from surface import check

BRANCHES = ("A1", "B1", "B2", "A2")
PIN = "7e60356e86454e8d0a61cd6c5188868599f5af62ba5feb7be0f437c5c19ae916"
INVALID = {0: "step count must be at least 1", -1: "invalid value: integer `-1`, expected u64",
           10**9: "count 1000000000 exceeds the synchronous limit 5000"}


def rejection(count, reply):
    detail = reply.get("error", reply) if isinstance(reply, dict) else reply
    if count == 0:
        check(isinstance(detail, dict) and detail.get("code") == "bad_params", "zero step error")
    if count == 1:
        check(isinstance(detail, dict) and detail.get("code") == "not_frozen", "running step error")
        return
    text = detail.get("message") if isinstance(detail, dict) else detail
    check(isinstance(text, str) and INVALID[count] in text, f"wrong error for {count}")


def route(branch, call, sample, hold, owner):
    """Advance only through explicit controller changes, frozen steps and three free runs."""
    frame = 0
    held = []

    def status(running=False):
        s = call("status", {})
        mask = {"down":32,"up":16,"a":1}[held[0]] if held else 0
        check(s["runtime_instance"]["launch_id"] == s["emulator_identity"]["launch_id"] == owner["launch"]
              and s["runtime_instance"]["emulator_pid"] == owner["pid"] and s["connected"] is True
              and s["state"] == ("running" if running else "frozen") and s["adapter"] == "xenia"
              and type(s["frame"]) is int and (s["frame"] >= frame if running else s["frame"] == frame)
              and s["input_override"]["pressed_mask"] == mask, "status drift")
        return s

    def step(count):
        nonlocal frame
        status()
        r = call("step", {"count":count}, count in INVALID)
        if count in INVALID:
            rejection(count,r)
        else:
            expected = dict(status="completed", state="frozen", unit="frames", requested=count,
                            completed=count, count=count, frame_before=frame, frame=frame+count,
                            was_running=False)
            check(count>0 and all(type(r[k]) is type(v) and r[k] == v for k,v in expected.items()), "step drift")
            frame += count
        status()

    def observe(phase, count):
        for i in range(count):
            if i:
                hold(1.01)
            sample(phase,frame)

    def running(phase):
        nonlocal frame
        r = call("resume", {})
        check(r["state"]=="running" and r["status"]=="completed" and r["frame"]>=frame,"resume")
        frame = r["frame"]
        first = status(True)["frame"]
        frame = first
        advances = 0
        while frame < first+15 or advances < 3:
            hold(0.08)
            following = status(True)["frame"]
            advances += following > frame
            frame = following
        rejection(1,call("step",{"count":1},True))
        frame = status(True)["frame"]
        r = call("pause", {})
        check(r["status"]=="completed" and r["state"]=="frozen" and r["frame"]>=frame,"pause")
        frame = r["frame"]
        status()
        observe(phase,2)

    step(1)
    observe("boot",1)
    for n in ([1]*10 if branch.startswith("A") else [10]):
        step(n)
    observe("boot",1)
    if branch != "A2":
        return
    for phase,target in zip(("boot","menu","scene"),(11,125,600)):
        if phase == "scene":
            for button, delay in (("down",12),("up",12),("a",120),("a",18)):
                for buttons,n in (([button],12),([],delay)):
                    revision = status()["capability_revision"]
                    r = call("debug",dict(operation="set_input",arguments=dict(port=0,buttons=buttons),
                                           known_capability_revision=revision))
                    held = buttons
                    check(r["applied_buttons"]==held and int(r["applied_mask"],16) ==
                          ({"a":1,"up":16,"down":32}[button] if held else 0), "controller ack")
                    step(n)
        if phase != "boot":
            check(frame<target,"phase overshoot")
            step(target-frame)
            observe(phase,1)
        for n in (1,2,10,60):
            step(n)
            observe(phase,3 if n==1 else 2)
        if phase == "scene":
            step(600)
            observe(phase,2)
            for n in INVALID:
                hold(1.01)
                step(n)
                observe(phase,1)
        running(phase)
    hold(1.10)
    for _ in range(12):
        step(1)
        hold(0.55)
    step(30)
    hold(1.10)
    observe("scene",1)
    hold(1)

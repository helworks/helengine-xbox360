"""Recompute capture cadence and picture stability without connecting to an X server."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import continuous
from surface import check


def cadence(grabs, packets, bound):
    """Apply the half-slot rule including grab zero and every grab after PID admission."""
    check(len(grabs) == len(packets) > 60 and 0 < bound < 10**10, "launch interval")
    check(grabs[0] == 0 and all(x < y for x, y in zip(grabs, grabs[1:])), "grab order")
    check(all(abs(a - b) <= 1_000_000 for a, b in zip(grabs, packets)), "mux drift")
    deficit = [t - i * 16_667_000 for i, t in enumerate(grabs)]
    floor = min(deficit)
    judged = [i for i, t in enumerate(grabs) if not i or t >= bound]
    over = [deficit[i] - floor for i in judged]
    faults = [i for i, ns in zip(judged, over) if ns >= 8_333_000]
    slots = (grabs[-1] - floor) // 16_667_000 + 1
    ordered = all(x <= y and (t < bound or x < y)
                  for x, y, t in zip(packets, packets[1:], grabs[1:]))
    return dict(grabs=len(grabs), slots=slots, measured=len(judged),
                maxDelayNs=max(over), late=len(faults), firstLate=faults[0] if faults else None,
                ordered=ordered, passed=len(judged) > 60 and slots == len(grabs) and ordered and not faults)


def pictures(master, start, end):
    """Compare every RGB image inside a fixed quarter-second margin at either boundary."""
    begin = start - master["origin"] + 250_000_000
    finish = end - master["origin"] - 250_000_000
    indices = [i for i, t in enumerate(master["grabs"]) if begin <= t <= finish]
    check(indices and 0 < begin < finish < master["grabs"][-1], "picture interval")
    return [master["rgb"][i] for i in indices]


def first_change(master, start, end, frozen):
    """Report the first different capture after Resume, including the unscored edges."""
    return next((t + master["origin"] - start
                 for t, image in zip(master["grabs"], master["rgb"])
                 if start <= t + master["origin"] < end and image not in frozen), None)


def step_windows(master, samples, commands):
    """Check each step response and its plateau up to the next mutating request."""
    targets = (2, 3, 6, 56, 57, 60, 596, 597, 600)
    steps = [(row, after) for row, after in zip(commands, commands[1:]) if row["name"] == "step"]
    check(len(samples) == 2*len(targets) and len(steps) == len(targets), "step coverage")
    windows = []
    previous = 0
    for i, (frame, (row, after)) in enumerate(zip(targets, steps)):
        if frame == 596:
            previous += 210  # four taps after F60, same timing as the control
        count = frame - previous
        result = row["result"]
        check(row["failed"] is False and row["args"] == {"count": count} and
              result["frame"] == frame and result["frame_before"] == previous and
              result["unit"] == "frames" and result["requested"] == result["completed"] == count and
              result["status"] == "completed" and result["state"] == "frozen", "step reply")
        check(all(s["frame"] == s["game"] == frame for s in samples[i*2:i*2+2]), "step sample")
        still = pictures(master, row["end_ns"], after["start_ns"])
        windows.append(dict(frame=frame, count=count, grabs=len(still), images=len(set(still)),
                            passed=len(still) >= 60 and len(set(still)) == 1))
        previous = frame
    return windows


def binding(root, report, master):
    launch = report["launch"]
    calls = root / "calls.jsonl"
    check(continuous.digest(calls) == report["callsSha256"], "journal checksum")
    previous = launch_count = stop_count = 0
    events, commands, counts = [], [], Counter()
    with calls.open("rb") as stream:
        for i, line in enumerate(stream, 1):
            row = json.loads(line)
            name, result, failed = row["name"], row["result"], row["failed"]
            check(row["i"] == i and previous <= row["start_ns"] <= row["end_ns"], "call order")
            previous = row["end_ns"]
            counts[name] += 1
            if name in ("step", "tap", "pause", "resume", "stop"):
                commands.append(row)
            if failed:
                check(name == "step" and row["args"] == {"count": 1}
                      and "not_frozen" in json.dumps(result), "unplanned rejection")
                counts["rejected"] += 1
            if name == "launch":
                launch_count += 1
                check(result["pid"] == master["pid"] and result["launch_id"] == launch
                      and result["launch_start"]["controlled"] is True
                      and row["args"]["start_frozen"] is True
                      and master["origin"] <= row["start_ns"] < master["bound"], "launch binding")
            elif name == "status":
                owner = result["runtime_instance"]
                check(owner["launch_id"] == launch and owner["emulator_pid"] == master["pid"]
                      and result["connected"] is True and result["adapter"] == "xenia", "owner")
            elif name == "stop":
                stop_count += 1
                check(result["stopped"] and row["args"] == {"launch_id": launch}
                      and result["processes"]["completed"] and previous < master["origin"] + master["grabs"][-1],
                      "stop binding")
            elif name in ("pause", "resume"):
                check(result["status"] == "completed" and result["state"] ==
                      ("running" if name == "resume" else "frozen"), "nonterminal response")
                events.append(row)
    check(launch_count == stop_count == 1 and name == "stop", "lifetime")
    return events, counts, commands


def review(root, pin, capture_pin):
    return review_master(root, pin, capture_pin, continuous.inspect_master(root))


def review_master(root, pin, capture_pin, master):
    check(continuous.digest(root / "diagnostic.json") == pin and
          continuous.digest(root / "capture.json") == capture_pin, "receipt pin")
    report = json.loads((root / "diagnostic.json").read_bytes())
    check(report["stopped"] is True and report["diagnostic"] == "stable", "unfinished diagnostic")
    timing = cadence(master["grabs"], master["packets"], master["bound"] - master["origin"])
    events, counts, commands = binding(root, report, master)
    windows = []
    if "frameSteps" in report:
        check(not events and counts["rejected"] == 0 and counts["tap"] == 4 and
              [r["name"] for r in commands] == ["step"]*6 + ["tap"]*4 + ["step"]*3 + ["stop"],
              "step commands")
        windows = step_windows(master, report["samples"], commands)
    if "phases" in report:
        check([p["phase"] for p in report["phases"]] == ["boot", "menu", "scene"]
              and counts["rejected"] == 3 and len(events) == 18, "phase count")
        for i, phase in enumerate(report["phases"]):
            rows = events[i*6:i*6+6]
            check([r["name"] for r in rows] == ["resume", "pause", "pause", "resume", "resume", "pause"],
                  "phase event order")
            _, pause, again, resume, second, last = rows
            check(pause["result"]["frame"] == again["result"]["frame"] == phase["frozen"]
                  and last["result"]["frame"] == phase["end"], "phase frame")
            paused = pictures(master, pause["end_ns"], resume["start_ns"])
            running = pictures(master, resume["end_ns"], second["start_ns"])
            if "surfaces" in report:
                for j, (kind, opened, closed) in enumerate((("paused", pause, resume), ("running", resume, second))):
                    witness = report["surfaces"][i*2+j]
                    check(witness["owner"] == master["owner"] and witness["phase"] == phase["phase"]
                          and witness["kind"] == kind and opened["end_ns"] + 250_000_000 <= witness["start"]
                          <= witness["end"] <= closed["start_ns"] - 250_000_000, "window owner")
            changes = sum(a != b for a, b in zip(running, running[1:]))
            shared = set(paused).intersection(running)
            lead = next((j for j, image in enumerate(running) if image not in shared), len(running))
            windows.append(dict(phase=phase["phase"], frozen=len(paused), running=len(running),
                                firstChangeNs=first_change(master, resume["end_ns"], second["start_ns"],
                                                           set(paused)),
                                staticImages=len(set(paused)), motionImages=len(set(running)), changes=changes,
                                sameAsPausedAtStart=lead, returnedToPaused=any(pic in shared for pic in running[lead:]),
                                passed=(len(paused) >= 240 and len(set(paused)) == 1 and len(running) >= 90
                                        and changes >= 10 and len(set(running)) >= 10
                                        and not shared)))
    return dict(qualification=False, launch=report["launch"], calls=sum(counts.values())-counts["rejected"],
                cadence=timing, distinct=len(set(master["rgb"])), windows=windows,
                pixels=hashlib.sha256("".join(master["rgb"]).encode()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("pin")
    parser.add_argument("capture_pin")
    print(json.dumps(review(**vars(parser.parse_args())), indent=2))

"""Pair the real Code exercise with a bounded PM4 trace and reference rasters."""
import json
import os
from pathlib import Path
import sys

from build import CODE_SHA, digest, require, verify

REFERENCE = {
    "A": ["48ccca13af2a8c3c55aff1b2b653e0ee4306d0d6953881427266907d9e402adc",
          "afadd55e10164ecf90ccec9e21df051f917b0edb4e5cc0c095e8cfff13cac6a3"],
    "B": ["50deee9209263fb70e1a99edc0798a7527ef1e37654537722a3292b028e89c6e",
          "95a54739ef9ba09be952ed376ed0a812b0bcdeb3ba101815055ca0d91a657dad"],
}
MENU = "cccbb31b6ac1229d0b9a0feb0db8dac462f8f3abbde5ef1990d30c3c6e3003da"


def exercise():
    sys.path.insert(0, "/harness")
    import code_run
    plan = code_run.private.JIT/"result.json"
    verify(plan, os.environ["BUILD_SHA"])
    info = json.loads(plan.read_text())
    require(info["code_plan"] == CODE_SHA, "observer")
    verify(Path(__file__).with_name("pm4.inc"), info["pm4"])
    work = code_run.WORK
    original = code_run.exercise

    def count_swaps():
        with (work/"pm4.tsv").open("rb") as f:
            return sum(line.startswith(b"S\t") for line in f)

    def with_drain(call, title, binary, report):
        boundaries = report["swaps_at_capture"] = []

        def monitored(method, args):
            if method == "stop" and report["diagnostic"] == "stable":
                try:
                    step = call("step", {"count": 1})
                    require(step["frame_before"] == 361 and step["frame"] == 362 and
                            step["completed"] == 1 and step["state"] == "frozen", "drain")
                    code_run.private.a.check_status(call("status", {}), report["launch"], 362)
                    report["drained"] = count_swaps()
                finally:
                    stopped = call(method, args)
                return stopped
            reply = call(method, args)
            if method == "screenshot":
                boundaries.append(count_swaps())
            return reply
        original(monitored, title, binary, report)

    code_run.exercise = with_drain
    code_run.main()
    report = json.loads((work/"diagnostic.json").read_text())
    require(report["diagnostic"] == "stable" and report["stopped"] and
            report["menu"]["image"] == MENU and [s["frame"] for s in report["samples"]] == [360,361] and
            [s["image"] for s in report["samples"]] == REFERENCE[report["variant"]], "reference")
    trace = work/"pm4.tsv"
    require(trace.is_file() and 0 < trace.stat().st_size <= 67108864, "missing or oversized PM4")
    print("PM4 trace", trace.stat().st_size, digest(trace))


if __name__ == "__main__":
    exercise()

"""Four cold Xenia generations in one continuous recording, with no guest screenshots."""
from functools import partial
import json
import os
from pathlib import Path
import time

import continuous
import phases
import private
import surface
from frame_route import BRANCHES, PIN, route
from surface import check


def exercise(guard, launch, ref, scene, baseline, report, full, *, branch, recorder, root, owner):
    call = guard.call
    check(full and launch == owner["launch"], "wrong branch")
    output = root/"samples"
    output.mkdir()
    samples = report["samples"] = []
    marks = report["marks"] = []
    _,_,menu = phases.full_reference(private.TITLE)
    phases.fields(phases.admission.read_registers(call,0),0,False)

    def take(phase, frame):
        start = recorder.mark()
        check(surface.windows(recorder.display) == [owner["window"]], "surface")
        phases.admission.check_status(call("status",{}),launch,frame)
        s = private.d.sample(call,launch,ref,scene if phase=="scene" else menu)
        s["phase"] = phase
        check(s["frame"] == s["game"] == frame and s["launch"] == launch,"counter")
        bank = phases.fields(s["registers"],frame,phase=="scene")
        if phase=="scene":
            phases.controls.cube(call, dict(s,registers=bank), ref)
        s.update(phases.export(call,launch,frame,len(samples)+1,output,s["registers"]))
        if samples and frame == samples[-1]["frame"]:
            phases.consistent(samples[-1],s)
        samples.append(s)
        marks.append(dict(start=start,end=recorder.mark(),frame=frame))

    def transport(name, args, reject=False):
        if reject:
            try:
                call(name,args)
            except ValueError as exc:
                check(str(exc)=="step","unexpected failure")
            else:
                raise ValueError("invalid step reported success")
            with (private.WORK/"calls.jsonl").open("rb") as stream:
                stream.seek(max(0,stream.seek(0,2)-(1<<20)))
                last = json.loads(stream.read().splitlines()[-1])
            check(last["failed"] is True and last["args"]==args and last["name"]=="step","failure identity")
            return last["result"]
        return call(name,args)

    route(branch,transport,take,time.sleep,owner)
    check(len(samples)==(43 if branch=="A2" else 2),"sample count")
    report.update(diagnostic="stable",policySha256=PIN,branch=branch,physicalScan=True,owner=owner)


def collect(recorder, started, control, server):
    policy = Path("/harness/policy-frames.json")
    check(continuous.digest(policy) == os.environ["X360_POLICY_SHA256"] == PIN, "policy pin")
    pins = json.loads(policy.read_bytes())["pins"]
    check(pins["serverSha256"] == server and pins["buildSha256"] == os.environ["BUILD_SHA"]
          and os.environ["X360_FLUSH_RAM"] == "1", "MCP and build")
    root = private.WORK
    proof = dict(policy=PIN,server=server,branches={})
    def bind(status,*args):
        launch = started(status,*args)
        pid = status["runtime_instance"]["emulator_pid"]
        if recorder.owner is None:
            recorder.bind(pid)
            window = recorder.owner
        else:
            window = surface.bind(recorder.display,pid)
        owner.update(launch=launch,pid=pid,window=window,bound=recorder.mark())
        return launch
    private.a.started = bind
    try:
        for branch in BRANCHES:
            check(surface.windows(recorder.display)==[], "stale owner")
            owner = {}
            folder = root/branch
            folder.mkdir()
            private.WORK = folder
            private.a.exercise = partial(exercise,branch=branch,recorder=recorder,root=root,owner=owner)
            private.diagnostic("full",pins["buildSha256"],control)
            # The pinned native writer only opens /trial/samples. Archive it after stop.
            check(not (folder/"samples").exists(),"existing archive")
            (root/"samples").rename(folder/"samples")
            proof["branches"][branch] = continuous.digest(folder/"diagnostic.json")
    finally:
        private.WORK = root
    with (root/"proof.json").open("x") as stream:
        json.dump(proof,stream,indent=2)

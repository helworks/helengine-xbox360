"""Re-evaluate the exact FrameStep requests and inspect one unbroken capture."""
from bisect import bisect_left
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"pause"))

from frame_route import BRANCHES, PIN, route
import check_ram
import continuous
from qualify import vm
from surface import check


def timing(video, launches):
    """Use precisely the same startup windows and rule B1 as the PS3 audit."""
    import capture_rule as rule
    entries = []
    for b,rows in launches.items():
        for row in rows:
            begin, end = [(row[k]-video["origin"])/1e9 for k in ("start_ns","end_ns")]
            if row["i"] == 4:
                entries.append(dict(event=dict(id=b+"-steady",type="note",t=begin,
                                               whatEn=rule.STEADY_NOTE_PREFIX_EN+b)))
            entries.append(dict(event=dict(id=b+str(row["i"]),type="note",t=begin,tEnd=end),
                                raw=dict(tool=row["name"],acknowledged=not row["failed"])))
    check(0 <= entries[0]["event"]["t"] and all(a["event"].get("tEnd",a["event"]["t"]) <= b["event"]["t"]
          for a,b in zip(entries,entries[1:])), "generation order")
    passed, result = rule.capture_timing([t/1e9 for t in video["grabs"]],[t/1e9 for t in video["packets"]],
                                        video["progress"],0.,entries,True,True,launches=4)
    print("cadence",result["grabbedFrames"],result["judgedGrabs"],result["judgedMaxOverFloorUs"],
          result["allowanceStretchLengthsS"],flush=True)
    check(passed,"capture failure "+str([k for k,v in result["terms"].items() if not v]))
    # The shared rule uses negative infinity for the unbounded left edge before
    # capture begins. Keep this sentinel as text in the strict JSON receipt.
    stretches = result["allowanceStretchesS"]
    check(stretches[0][0]==float("-inf"),"unexpected warm-up boundary")
    stretches[0] = ("-Infinity", stretches[0][1])
    return result


def pictures(video, rows, marks):
    def interval(start,stop):
        a,b = [bisect_left(video["grabs"],t-video["origin"]) for t in (start,stop)]
        return video["rgb"][a:b]
    commands = [r for r in rows if r["name"]=="step" and not r["failed"]]
    long, = [r for r in commands if r["args"]["count"]==600]
    motion = interval(long["start_ns"],long["end_ns"])
    check(len(motion)>=90 and len(set(motion))>=10, "no motion during 600 frames")
    final = commands[-13:]
    check([r["args"]["count"] for r in final] == [1]*12+[30], "visible sequence")
    begin = final[0]["start_ns"]-900_000_000
    end = final[-1]["end_ns"]+900_000_000
    check(marks[-2]["end"] <= begin and end <= marks[-1]["start"], "clip margins")
    holds = [interval(begin,final[0]["start_ns"])]
    for i,row in enumerate(final):
        holds.append(interval(row["end_ns"]+200_000_000, final[i+1]["start_ns"] if i<12 else end))
    check(all(len(g)>=16 and len(set(g))==1 for g in holds), "unstable hold")
    changes = []
    for i,r in enumerate(final):
        images = [holds[i][0],*interval(r["start_ns"],r["end_ns"]+200_000_000),holds[i+1][0]]
        n = sum(a!=b for a,b in zip(images,images[1:]))
        check(images[0]!=images[-1] and (i==12 or n==1), f"visible step {i}: {n}")
        changes.append(n)
    return dict(distinct=len(set(motion)),grabs=len(motion),holds=list(map(len,holds)),changes=changes,
                identicalBetweenSteps=True,begin=begin,end=end)

def state(sample):
    return {k:sample[k] for k in ("main","registers","frame","code","game","scene","physicalBytes")}


def replay(doc, rows, policy):
    branch = doc["branch"]
    owner = doc["owner"]
    samples = doc["samples"]
    marks = doc["marks"]
    count = policy["sampleCounts"][BRANCHES.index(branch)]
    check(len(marks)==len(samples)==count and
          [r["name"] for r in rows[:5]] == ["bootstrap","launch_plan","launch","status","get_state"],
          "branch transcript")
    launch = rows[2]
    initial = rows[3]["result"]
    check(doc["launch"] == owner["launch"] == launch["result"]["launch_id"] and
          launch["args"]["start_frozen"] is True and launch["args"]["system"]=="x360"
          and launch["result"]["pid"] == owner["pid"] == owner["window"]["pid"]
          and owner["window"]["geometry"] == [0,0,1280,745,0,24] and owner["window"]["window"]>0
          and rows[3]["end_ns"] <= owner["bound"] <= rows[4]["start_ns"]
          and initial["frame"]==0 and initial["launch_start"]["controlled"] is True
          and initial["state"]=="frozen" and rows[4]["result"]["frame"]==0, "process owner")
    for row in rows:
        if row["name"]=="status":
            s = row["result"]
            check(s["runtime_instance"]["emulator_pid"]==owner["pid"] and
                  s["runtime_instance"]["launch_id"]==s["emulator_identity"]["launch_id"]==doc["launch"]
                  and s["emulator_identity"]["content"]==launch["args"]["content_path"]
                  and [c["id"] for c in s["cpu_targets"]]==["main_thread"] and
                  s["memory_batch_capability"]["windows"]==[dict(memory_type="main",address=0,length=512<<20)],
                  "changed capability or guest")
    check(rows[-1]["name"]=="stop" and rows[-1]["args"]==dict(launch_id=doc["launch"])
          and rows[-1]["result"]["stopped"] and rows[-1]["result"]["processes"]["completed"],"stop")
    check(all(not r["failed"] or r["name"]=="step" for r in rows),"transport failure")
    references = vm(rows,samples,policy,expected=count)
    i = 5
    n = 0
    last = rows[i-1]["end_ns"]
    def call(name,args,reject=False):
        nonlocal i,last
        row = rows[i]
        check(row["name"]==name and row["args"]==args and row["failed"] is reject, "request mismatch")
        i += 1
        last = row["end_ns"]
        return row["result"]
    def wait(duration):
        if duration >= .55:
            check(rows[i]["start_ns"]-last>=int(duration*1e9), "short hold")
    def take(phase, frame):
        nonlocal i,n,last
        mark, s = marks[n], samples[n]
        check(last <= mark["start"] <= rows[i]["start_ns"] and
              mark["frame"] == s["frame"] == s["game"] == frame and s["phase"] == phase, "stop mark")
        begin = i
        while i<len(rows) and rows[i]["start_ns"] < mark["end"]:
            r = rows[i]
            check(r["name"] in ("status","get_state","read_memory","read_memory_batch") and
                  r["end_ns"]<=mark["end"],"intervening command")
            reply = r["result"]
            if r["name"] in ("status","get_state"):
                check(reply["frame"]==frame and (reply["state"]=="frozen" if r["name"]=="status" else
                      reply["execution_state"]=="frozen" and reply["cpu"]=="main_thread" and
                      {k:v for k,v in reply["state"].items() if not k.startswith("cpu.export.")}==s["registers"]),
                      "register drift")
            i += 1
        check(begin < references[n][0]["i"] <= references[n][1]["i"] <= i and
              rows[i-1]["name"]=="get_state" and rows[begin]["name"]=="status" and
              sum(r["name"]=="get_state" for r in rows[begin:i])==4,"scan bounds")
        if n:
            prior = samples[n-1]
            if prior["frame"] == frame:
                check(state(prior)==state(s) and prior["epoch"]==s["epoch"] and
                      prior["export"]["digest"]==s["export"]["digest"] and
                      mark["start"]-marks[n-1]["end"]>=10**9,"stop drift")
            else:
                check(frame>prior["frame"] and s["main"]!=prior["main"] and
                      s["registers"]["cpu.observed.ticks"] > prior["registers"]["cpu.observed.ticks"]
                      and s["registers"]["thread.id"] == prior["registers"]["thread.id"]>0, "guest progress")
                if phase==prior["phase"]=="scene":
                    check(s["registers"]["cpu.observed.hits"]>prior["registers"]["cpu.observed.hits"],
                          "no Cube Test update")
        last = mark["end"]
        n += 1
    route(branch,call,take,wait,owner)
    check(n==len(samples) and i==len(rows)-1, "trailing calls")
    return references


def load(root, receipt, policy):
    reports, calls, marks = {},{},{}
    for branch in BRANCHES:
        folder = root/branch
        raw = folder/"diagnostic.json"
        check(continuous.digest(raw)==receipt["branches"][branch],"branch hash")
        d = reports[branch] = json.loads(raw.read_bytes())
        check(d["branch"]==branch and d["policySha256"]==PIN and d["diagnostic"]=="stable" and
              d["physicalScan"] is d["stopped"] is True and d["pins"]["xex"]==policy["pins"]["contentSha256"]
              and d["result"]==policy["pins"]["buildSha256"] and d["binary"]==policy["pins"]["emulatorSha256"]
              and continuous.digest(folder/"calls.jsonl")==d["callsSha256"], "run pins")
        with (folder/"calls.jsonl").open("rb") as stream:
            calls[branch] = [json.loads(line) for line in stream]
        marks[branch] = replay(d,calls[branch],policy)
    check(len({d["launch"] for d in reports.values()})==len({d["owner"]["pid"] for d in reports.values()})==4,
          "cold launches")
    for index in (0,1):
        check(all(state(d["samples"][index])==state(reports["A1"]["samples"][index]) for d in reports.values()),
              f"branch mismatch at sample {index}")
    return reports,calls,marks


def verify_memory(root, reports):
    for name, report in reports.items():
        folder = root/name
        for serial,sample,anchors in check_ram.journal(folder,report):
            check_ram.verify_sample(folder/"samples", serial, sample, anchors)
        print("memory",name,len(report["samples"]),flush=True)

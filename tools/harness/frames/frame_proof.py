"""Bind the complete four-generation master to the FrameStep receipt and redacted player."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

import frame_checks as checks
from frame_route import BRANCHES, PIN
from frame_timeline import events
import clips
import continuous
from qualify import data, preserve
from surface import check


def excerpt(video, visual):
    def select(root, pts):
        start, end = [next(v for v in pts if (v-pts[0])*10**6 >= visual[k]-video["origin"])
                      for k in ("begin","end")]
        check(8_000<end-start<60_000, "excerpt duration")
        return start,end,video["origin"]
    return select


def projection(run, manifest, policy, bundle):
    tools = Path(clips.__file__).resolve().parent
    result = subprocess.check_output(["node",tools/"project.mjs",tools,bundle,"frameStep"],
                                     input=data(dict(run=run,manifest=manifest,policy=policy)))
    return json.loads(result)


def sanitized(manifest, projection, visual):
    names = ("platform","feature","subject","recordedUtc","clips","video","videoFallback",
             "bytes","fallbackBytes","sha256","fallbackSha256","timelineSource")
    page = {k:manifest[k] for k in names}
    receipt = dict(platform="x360",feature="frameStep",runId=manifest["runId"],singleRun=True,
                   fullReceiptSha256=manifest["receipt"]["sha256"],passed=41,total=41)
    retained = "The continuous master, complete timeline, raw journals and all memory snapshots remain private."
    page["qualification"] = dict(receipt,clipWindow=manifest["clipWindow"],policySha256=PIN,
        policyId=manifest["criteria"]["id"],runTimelineSha256=manifest["runTimeline"]["sha256"],
        masterSha256=manifest["master"]["sha256"],logsSha256=[x["sha256"] for x in manifest["logs"]],
        preservation=retained)
    timeline = projection["timeline"]["events"]
    steps = [e for e in timeline if e["type"]=="step"]
    check([r["frames"] for r in steps]==[1]*12+[30], "excerpt coverage")
    page.update(sourceEvents=[e["sourceEventId"] for e in timeline],
                inWindowChecks=[e["checkId"] for e in timeline if e["type"]=="check"],
                steps=[dict(t=r["t"],ack=r["tEnd"],frames=r["frames"],guestFrameBefore=r["frame"],
                            guestFrameAfter=r["frameAfter"]) for r in steps],
                videoStepCheck=dict(identicalBetweenSteps=True,changes=visual["changes"]))
    receipt.update(date=manifest["recordedUtc"][:10],evidencePreservation=retained)
    for suffix, text in zip(("","En","Es"),(
        "Doze avanços de um quadro e um de trinta no Cube Test. As pausas entre comandos são intencionais. Em quatro partidas frias na mesma gravação, dez passos de um quadro e um de dez produziram os mesmos 512 MiB de RAM e o mesmo estado de CPU exposto. O Xenia instrumentado observou instruções PowerPC antes da troca de imagem.",
        "Twelve single steps and one 30-frame step in Cube Test. The pauses between steps are intentional. Across four cold starts in one recording, ten single steps and one ten-frame step produced identical 512 MiB RAM and exposed CPU state. Instrumented Xenia observed PowerPC instructions before the swap.",
        "Doce avances de un cuadro y uno de treinta en Cube Test. Las pausas entre pasos son intencionadas. En cuatro arranques en frío de una grabación, diez pasos de un cuadro y uno de diez produjeron los mismos 512 MiB de RAM y el mismo estado de CPU expuesto. Xenia instrumentado observó instrucciones PowerPC antes del cambio de imagen.")):
        receipt["summary"+suffix] = page["caption"+suffix] = text
    return {"receipt.json":receipt,"manifest.json":page,"timeline.json":projection["player"]}


def publish(root,out,pin,proof,capture,review):
    check(root.resolve().parent==out.resolve().parent and not root.is_symlink() and
          not out.is_symlink() and out!=root,"separate sibling output")
    policy_path = checks.HERE/"policy-frames.json"
    check(continuous.digest(policy_path)==pin==PIN,"policy pin")
    policy = json.loads(policy_path.read_bytes())
    check(continuous.digest(checks.HERE/"capture_rule.py")==policy["pins"]["captureRuleSha256"],
          "timing validator")
    check(continuous.digest(root/"proof.json")==proof and continuous.digest(root/"capture.json")==capture,
          "capture pins")
    q = clips.read(root,"proof.json")
    check(q["policy"]==PIN and q["server"]==policy["pins"]["serverSha256"] and
          list(q["branches"])==list(BRANCHES),"launch sequence")
    reports,calls,marks = checks.load(root,q,policy)
    print("journals",{b:len(rows) for b,rows in calls.items()},flush=True)
    video = continuous.inspect_master(root)
    check(reports["A1"]["owner"]["window"]==video["owner"],"initial owner")
    cadence = checks.timing(video,calls)
    visual = checks.pictures(video,calls["A2"],reports["A2"]["marks"])
    print("pictures",visual,flush=True)
    history = events(reports,calls,marks,policy,video["origin"],visual)
    checks.verify_memory(root,reports)
    print("memory coverage verified",flush=True)
    bundle, player = out/"bundle", out/"player"
    out.mkdir(exist_ok=review)
    # Both transcodes are durable private evidence. Rebuild them independently for review.
    encoding = out/"reencode" if review else bundle
    if review and encoding.exists():
        encoding = out/("reencode-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f"))
    summary = clips.produce(root,encoding,excerpt(video,visual))
    if review:
        check(all(continuous.digest(encoding/n)==continuous.digest(bundle/n)
                  for n in ("clip.mp4","clip-h264.mp4","clips.json")), "re-encoding differed")
    hevc,avc = summary["clips"]
    check(hevc["changes"]==avc["changes"]==sum(visual["changes"]), "lost visual changes")
    identity = root.name
    records = b"".join(data(dict(runId=identity,event=e)) for e in history)
    log = preserve(bundle/"events.jsonl",records,review)
    duration = (video["packets"][-1]-video["packets"][0])/1e9+1/60
    master = dict(path="../../"+root.name+"/master.mkv",fps=60,durationS=duration,
                  sha256=continuous.digest(root/"master.mkv"))
    subject = dict(policy["pins"],adapter="xenia",renderer="Vulkan lavapipe on private Xvfb",
                   contentName="Xbox 360 Demo Disc")
    when = datetime.fromtimestamp(video["wall"]/1e9,timezone.utc).isoformat().replace("+00:00","Z")
    common = dict(platform="x360",feature="frameStep",runId=identity,subject=subject,criteria=policy,
                  master=master,logs=[log])
    run = dict(common,format="helworks-proof-run/1",timeBase="run",durationS=duration,fps=60,
               recordedUtc=when,start=dict(frame=None,state=None),events=history)
    common.update(singleRun=True,runTimeline=preserve(bundle/"run-timeline.json",run,review))
    results = [dict(id=e["checkId"],eventId=e["id"],runId=identity,ok=e["ok"],evidence=e["evidence"])
               for e in history if e["type"]=="check"]
    check(len(results)==41,"coverage")
    receipt = dict(common,format="helworks-proof-receipt/1",checks=results,captureVerified=True,
                   totals=dict(passed=41,total=41),policySha256=pin,visual=visual,captureTiming=cadence,
                   proofSha256=proof,captureSha256=capture,branches=q["branches"],
                   journalRows={k:len(v) for k,v in calls.items()},
                   callsSha256={k:d["callsSha256"] for k,d in reports.items()})
    manifest = dict(common,receipt=preserve(bundle/"receipt-full.json",receipt,review),recordedUtc=when,
                    timelineSource="recording",clips=summary["clips"],clipWindow=summary["clipWindow"],
                    video=hevc["path"],videoFallback=avc["path"],sha256=hevc["sha256"],fallbackSha256=avc["sha256"],
                    bytes=hevc["bytes"],fallbackBytes=avc["bytes"])
    preserve(bundle/"manifest.json",manifest,review)
    projected = projection(run,manifest,policy,bundle)
    preserve(bundle/"timeline.json",projected["timeline"],review)
    documents = sanitized(manifest,projected,visual)
    player.mkdir(exist_ok=review)
    for c in summary["clips"]:
        documents[c["path"]] = (bundle/c["path"]).read_bytes()
    hashes = {name:preserve(player/name,value,review)["sha256"] for name,value in documents.items()}
    check({p.name for p in player.iterdir()} == set(documents), "unexpected export")
    return dict(checks=len(results),runId=identity,approval=projected["verdict"],hashes=hashes,
                receipt=manifest["receipt"],clip=summary)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("pin")
    parser.add_argument("proof")
    parser.add_argument("capture")
    parser.add_argument("--review",action="store_true")
    print(json.dumps(publish(**vars(parser.parse_args())),indent=2))

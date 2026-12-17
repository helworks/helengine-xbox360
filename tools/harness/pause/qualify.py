"""Verify a single recorded session on the private host. Export only a sanitized player."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import audit
import check_ram
import clips
import continuous
from surface import check

HERE = Path(__file__).resolve().parent
PIN = "b586650e3e0e92f323e13dc096d9d63b005e00b334c36e54d906cf8a60590cc7"
PHASES = ("boot", "menu", "scene")
BASE = 0x820010A0
COUNTER = 0x842A33DC


def data(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n").encode()


def preserve(path, value, review):
    raw = value if isinstance(value, bytes) else data(value)
    if review:
        check(not path.is_symlink() and path.read_bytes() == raw, "changed " + path.name)
    else:
        with path.open("xb") as stream:
            stream.write(raw)
    return dict(path=path.name, sha256=sha256(raw).hexdigest())


def stamp(t, origin):
    return (t - origin)/1e9


def navigation(rows, phases):
    commands = [r for r in rows if r["name"] in ("debug","tap","step") and not r["failed"]]
    current = 0
    def consume(method):
        row = commands.pop(0)
        check(row["name"] == method, "command order")
        return row
    def advance(count):
        nonlocal current
        r = consume("step")
        reply = r["result"]
        check(r["args"] == {"count":count} and reply["frame_before"] == current and
              reply["frame"] == current + count and reply["completed"] == reply["requested"] == count
              and reply["state"] == "frozen" and reply["status"] == "completed", "step")
        current += count

    advance(2)
    check(current == phases[0]["start"], "boot frame")
    current = phases[0]["end"]
    if current < 60:
        advance(60-current)
    check(current == phases[1]["start"], "menu frame")
    current = phases[1]["end"]
    for button, delay in (("down",12),("up",12),("a",120),("a",18)):
        for held, count in (([button],12),([],delay)):
            row = consume("debug")
            i = row["i"] - 1
            prior = rows[i-1]["result"]
            reply = row["result"]
            mask = {"a":1, "up":16, "down":32}[button] if held else 0
            check(row["args"] == dict(operation="set_input", arguments=dict(port=0,buttons=held),
                                     known_capability_revision=prior["capability_revision"]) and
                  reply["applied_buttons"] == held and int(reply["applied_mask"],16) == mask, "input")
            for idx, position in ((i+1,current),(i+3,current+count)):
                result = rows[idx]["result"]
                check(rows[idx]["name"] == "status" and result["frame"] == position and
                      result["state"] == "frozen" and result["input_override"]["pressed_mask"] == mask,
                      "button readback")
            advance(count)
    advance(330)
    check(not commands and current == phases[2]["start"], "scene frame")


def vm(rows, samples, policy, expected=24):
    marks, chunk, raw = [], bytearray(), None
    n = policy["limits"]["codeBytes"]
    for r in rows:
        reply = r["result"]
        if r["name"] == "read_memory":
            a = r["args"]
            address = a["address"]
            value = bytes.fromhex(reply["hex"])
            check(a["memory_type"] == "vm" and len(value) == a["length"] and
                  reply["execution_state"] == "frozen", "VM coverage")
            s = samples[len(marks)]
            check(reply["frame"] == s["frame"], "VM frame")
            if BASE <= address < BASE+n and raw is not None:
                # In the Cube Test the observer re-reads the two instructions after the counter.
                witness = {check_ram.CUBE["pc"]:check_ram.CUBE["word"],
                           check_ram.CUBE["next"]:check_ram.CUBE["successor"]}
                check(s["phase"] == "scene" and address in witness and
                      value == witness[address].to_bytes(4,"big"), "Cube Test instruction")
            elif BASE <= address < BASE+n:
                check(address == BASE+len(chunk), "VM gap")
                chunk.extend(value)
            elif address == COUNTER:
                check(len(value) == 4 and int.from_bytes(value,"big") == reply["frame"] == s["game"]
                      and len(chunk) == n and sha256(chunk).hexdigest() == s["code"] ==
                      policy["pins"]["codeSha256"], "code and game clock")
                raw = r
                chunk.clear()
        if r["name"] == "get_state" and "cpu.export.serial" in reply["state"]:
            s = samples[len(marks)]
            check(raw and reply["frame"] == raw["result"]["frame"] and
                  len(s["registers"]) == policy["limits"]["registers"], "CPU and VM stops")
            marks.append((raw, r))
            raw = None
    check(len(marks) == len(samples) == expected and not chunk and raw is None, "physical sample count")
    return marks


def build_events(doc, rows, policy, video, windows):
    origin = video["origin"]
    output = []
    def add(t, kind, **extra):
        identity = f"e{len(output)+1:06}"
        output.append(dict(id=identity,t=stamp(t,origin),type=kind,**extra))
        return identity
    def title(pt,en,es):
        return dict(what=pt,whatEn=en,whatEs=es)
    def score(name, row, labels, **evidence):
        return add(row["end_ns"],"check",checkId=name,ok=True,
                   evidence=dict(call=row["i"],**evidence),**title(*labels))
    def state(a,b,label,frame):
        check(a < b, "state duration")
        add(a,"state",tEnd=stamp(b,origin),state=label,frame=frame)

    navigation(rows,doc["phases"])
    marks = vm(rows,doc["samples"],policy)
    check(rows[2]["name"] == "launch" and rows[-1]["name"] == "stop", "lifetime")
    opened = rows[2]
    score("launch.pinned_process",opened,("Processo confirmado","Verified process","Proceso confirmado"),
          emulator=doc["binary"],server=policy["pins"]["serverSha256"])
    active = opened["end_ns"]
    current, label, held = 0, "frozen", []
    for row in rows:
        k, reply = row["name"], row["result"]
        if k in ("pause","resume","debug","step","stop"):
            a, b = row["start_ns"], row["end_ns"]
            span = dict(tEnd=stamp(b,origin),waitedS=(b-a)/1e9)
            if k == "debug":
                buttons = row["args"]["arguments"]["buttons"]
                add(a,"input",action="press" if buttons else "release",buttons=buttons or held,
                    frame=current, **span)
                held = buttons
            elif k == "step" and row["failed"]:
                add(a,"note", **span, **title("Passo recusado durante execução","Step rejected while running",
                                             "Paso rechazado en ejecución"))
            else:
                state(active,a,label,current)
                active = b
                if k == "stop":
                    break
                extra = dict(buttons=held,frames=reply["completed"]) if k == "step" else {}
                add(a,k,frame=current,frameAfter=reply["frame"],**extra,**span)
                label = reply["state"]
                current = reply["frame"] if label == "frozen" else None
        else:
            check(k in ("bootstrap","launch_plan","launch","status","read_memory","read_memory_batch","get_state"),
                  "unplanned method")
    score("navigation.explicit_inputs", [r for r in rows if r["name"]=="debug"][-1],
          ("Quatro comandos do controle","Four controller presses","Cuatro pulsaciones"), transitions=8)

    boundaries = [r for r in rows if r["name"] in ("resume","pause")]
    rejected = [r for r in rows if r["failed"]]
    frozen_images = []
    for i, key in enumerate(PHASES):
        def record(suffix, row, labels, **facts):
            return score(key+"."+suffix, row, labels, phase=key, **facts)

        start, pause, repeated, resume, again, last = boundaries[6*i:6*i+6]
        group = doc["samples"][8*i:8*i+8]
        evidence = marks[8*i:8*i+8]
        before, first, end = group[0], group[1], group[-1]
        phase = doc["phases"][i]
        check([before["frame"], first["frame"], end["frame"]] ==
              [phase["start"], phase["frozen"], phase["end"]], "sample phase")
        check(start["end_ns"] < rejected[i]["start_ns"] < pause["start_ns"], "rejection phase")
        check(evidence[0][1]["end_ns"] < start["start_ns"] and pause["end_ns"] < evidence[1][0]["start_ns"]
              and evidence[5][1]["end_ns"] < repeated["start_ns"] < evidence[6][0]["start_ns"] and
              evidence[6][1]["end_ns"] < resume["start_ns"] and last["end_ns"] < evidence[-1][0]["start_ns"],
              "observation order")
        for j in range(1,5):
            check(evidence[j+1][0]["start_ns"] - rows[evidence[j][1]["i"]+2]["end_ns"] >= 10**9,
                  "sampling interval")
        for j,(left,right,name,text) in enumerate((
                (start,pause,"running_before_pause",("Avanço antes da pausa","Progress before pause","Avance antes de la pausa")),
                (resume,again,"resume_progress",("Jogo avançou","Game advanced","El juego avanzó")),
                (again,last,"resume_running_progress",("Avanço após nova retomada","Progress after another resume","Avance tras otra reanudación")))):
            series = [r for r in rows[left["i"]:right["i"]-1] if r["name"] == "status"]
            values = [r["result"]["frame"] for r in series]
            w = doc["resumeWindows"][i*3+j]
            check(values and values == sorted(values) and values[0] == w["start"] and w["end"] in values and
                  w["end"] - w["start"] >= policy["limits"]["advance"] and
                  left["result"]["frame"] <= values[0] and values[-1] <= right["result"]["frame"] and
                  all(r["result"]["state"]=="running" for r in series), "resume progress")
            record(name,series[-1],text,first=values[0],last=values[-1])
        record("rejected_running_step",rejected[i],("Passo recusado","Step rejected","Paso rechazado"),
               reason="not_frozen")
        record("pause_ack",pause,("Pausa confirmada","Pause confirmed","Pausa confirmada"),frame=first["frame"])
        record("pause_while_paused",evidence[6][1],("Pausa repetida","Repeated pause","Pausa repetida"),
               frame=first["frame"])
        record("frozen_observations",evidence[6][1],("Estado preservado","State held","Estado preservado"),
               samples=6,frame=first["frame"],registers=len(first["registers"]))
        record("coverage_complete",evidence[-1][1],("RAM verificada","RAM verified","RAM verificada"),
               bytesPerSample=first["physicalBytes"],samples=len(group))
        record("resume_ack",resume,("Retomada confirmada","Resume confirmed","Reanudación confirmada"),
               frame=resume["result"]["frame"])
        record("resume_while_running",again,("Retomada repetida","Repeated resume","Reanudación repetida"),
               frame=again["result"]["frame"])
        record("ram_changed",evidence[-1][1],("Memória mudou","Memory changed","La memoria cambió"),
               before=first["main"],after=end["main"])

        w = windows[i]
        still = audit.pictures(video,pause["end_ns"],resume["start_ns"])
        check(w["phase"] == key and w["passed"] and len(set(still)) == 1, "window")
        frozen_images.append(still[0])
        record("visual_frozen",resume,("Imagem estável","Steady picture","Imagen estable"),
               images=w["frozen"],pixels=still[0])
        record("visual_running_after_resume",again,("Movimento confirmado","Motion confirmed","Movimiento confirmado"),
               changes=w["changes"],grabs=w["running"],latencyNs=w["firstChangeNs"])
        record("identity.code",evidence[-1][0],("Código do jogo conferido","Game code verified","Código del juego verificado"),
               kind="code",expectedSha256=policy["pins"]["codeSha256"],actualSha256=end["code"],
               bytesCompared=policy["limits"]["codeBytes"])
        prefix = "cpu.observed." if key == "scene" else "cpu.draw."
        reg = first["registers"]
        check(before["registers"][prefix+"hits"] < reg[prefix+"hits"] < end["registers"][prefix+"hits"] and
              len({s["registers"]["thread.id"] for s in group}) == 1 and reg["thread.id"] > 0,
              "PowerPC observation")
        record("identity.pc",evidence[1][1],("Instrução PowerPC executada","PowerPC instruction executed",
                                            "Instrucción PowerPC ejecutada"),kind="pc",value=reg[prefix+"pc"],
               codeStart=BASE,codeEnd=BASE+policy["limits"]["codeBytes"],observedFrame=reg[prefix+"frame"],
               successor=reg[prefix+"next"],hits=reg[prefix+"hits"])
        ids = []
        for s,(r,_) in zip(group,evidence):
            ids.append(add(r["end_ns"], "note", frame=s["game"],
                           **title("Contador do jogo","Game counter","Contador del juego")))
        record("identity.counter",evidence[-1][0],("Contador avançou","Counter advanced","Contador avanzó"),
               kind="counter",before=first["game"],after=end["game"],beforeEventId=ids[1],afterEventId=ids[-1])
    check(len(set(frozen_images)) == 3, "phases have identical pictures")
    score("scene.paused_picture_differs_between_phases",boundaries[-2],
          ("Imagens distintas nas fases","Distinct phase images","Imágenes distintas en las fases"),
          digests=frozen_images)
    score("cleanup.stop",rows[-1],("Processo encerrado","Process stopped","Proceso cerrado"))
    ids = [e["checkId"] for e in output if e["type"] == "check"]
    check(sorted(ids) == sorted(policy["requiredChecks"]), "check coverage")
    return sorted(output, key=lambda e:e["t"])

def public_files(manifest, projection, pin):
    fields = ("platform","feature","subject","recordedUtc","clips","video","videoFallback","bytes",
              "fallbackBytes","sha256","fallbackSha256","timelineSource")
    page = {k:manifest[k] for k in fields}
    receipt = dict(platform="x360",feature="pause",runId=manifest["runId"],singleRun=True,
                   fullReceiptSha256=manifest["receipt"]["sha256"],passed=52,total=52)
    retention = "Master, complete timeline, journal and memory snapshots preserved privately."
    page["qualification"] = dict(receipt,clipWindow=manifest["clipWindow"],policySha256=pin,
        policyId=manifest["criteria"]["id"],runTimelineSha256=manifest["runTimeline"]["sha256"],
        masterSha256=manifest["master"]["sha256"],logsSha256=[x["sha256"] for x in manifest["logs"]],
        preservation=retention)
    events = projection["timeline"]["events"]
    check(any(e["type"]=="resume" for e in events), "resume outside excerpt")
    page.update(sourceEvents=[e["sourceEventId"] for e in events],
                inWindowChecks=[e["checkId"] for e in events if e["type"]=="check"],
                captions=[dict(t=e["t"],pt=e["what"],en=e["whatEn"],es=e["whatEs"]) for e in events
                          if e.get("checkId","").endswith(("resume_ack","visual_running_after_resume"))])
    receipt.update(date=manifest["recordedUtc"][:10],evidencePreservation=retention)
    for suffix, text in zip(("","En","Es"),(
        "Pausa e retomada no Cube Test. No início do jogo, no menu e na cena, a imagem, os registros expostos e os 512 MiB de RAM ficaram estáveis nas pausas. O Xenia instrumentado registrou a instrução PowerPC executada antes da última troca de imagem. A emulação roda abaixo da velocidade do console.",
        "Pause and resume in Cube Test. The picture, exposed registers and 512 MiB of RAM held steady at game startup, in the menu and in the scene while paused. Instrumented Xenia recorded the PowerPC instruction executed before the last swap. Emulation runs slower than the console.",
        "Pausa y reanudación en Cube Test. La imagen, los registros expuestos y los 512 MiB de RAM permanecieron estables durante las pausas al inicio del juego, en el menú y en la escena. Xenia instrumentado registró la instrucción PowerPC ejecutada antes del último cambio de imagen. La emulación es más lenta que la consola.")):
        receipt["summary"+suffix] = page["caption"+suffix] = text
    return {"receipt.json":receipt,"manifest.json":page,"timeline.json":projection["player"]}


def publish(root, out, pin, diagnostic, capture, review):
    policy_path = Path(audit.__file__).with_name("policy-v1.json")
    check(continuous.digest(policy_path) == pin == PIN, "external policy")
    policy = json.loads(policy_path.read_bytes())
    check(continuous.digest(root/"diagnostic.json") == diagnostic and
          continuous.digest(root/"capture.json") == capture, "source pins")
    doc = clips.read(root,"diagnostic.json")
    pins = policy["pins"]
    check(doc["policySha256"] == PIN and doc["binary"] == pins["emulatorSha256"] and
          doc["pins"]["xex"] == pins["contentSha256"] and doc["result"] == pins["buildSha256"] and
          doc["ramPolicy"] == "fdatasync+POSIX_FADV_DONTNEED", "run identity")
    rows = [json.loads(line) for line in (root/"calls.jsonl").open("rb")]
    check(continuous.digest(root/"calls.jsonl") == doc["callsSha256"], "raw journal")
    memory = check_ram.verify(root, diagnostic)
    print("memory", memory, flush=True)
    video = continuous.inspect_master(root)
    picture = audit.review_master(root, diagnostic, capture, video)
    print("video", picture, flush=True)
    check(memory["samples"] == 24 and picture["cadence"]["passed"] and
          all(w["passed"] for w in picture["windows"]) and len(doc["surfaces"]) == 6, "media")
    events = build_events(doc,rows,policy,video,picture["windows"])
    print("events",len(events),flush=True)
    bundle = out/"bundle"
    public = out/"player"
    if not review:
        out.mkdir()
        summary = clips.produce(root,bundle)
    else:
        summary = clips.read(bundle,"clips.json")
    run_id = doc["launch"]
    entries = b"".join(data(dict(runId=run_id,event=e)) for e in events)
    log = preserve(bundle/"events.jsonl",entries,review)
    duration = (video["packets"][-1]-video["packets"][0])/1e9+1/60
    master = dict(path="../../"+root.name+"/master.mkv",fps=60,durationS=duration,
                  sha256=continuous.digest(root/"master.mkv"))
    subject = dict(pins,adapter="xenia",renderer="Vulkan lavapipe on private Xvfb",
                   contentName="Xbox 360 Demo Disc")
    when = datetime.fromtimestamp(video["wall"]/1e9,timezone.utc).isoformat().replace("+00:00","Z")
    common = dict(platform="x360",feature="pause",runId=run_id,subject=subject,criteria=policy,
                  master=master,logs=[log])
    run = dict(common,format="helworks-proof-run/1",timeBase="run",durationS=duration,fps=60,
               recordedUtc=when,start=dict(frame=None,state=None),events=events)
    common.update(singleRun=True, runTimeline=preserve(bundle/"run-timeline.json",run,review))
    checks = [dict(id=e["checkId"],eventId=e["id"],runId=run_id,ok=True,evidence=e["evidence"])
              for e in events if e["type"] == "check"]
    check(len(checks)==52, "policy checks")
    receipt = dict(common,format="helworks-proof-receipt/1",checks=checks,captureVerified=True,
                   totals=dict(passed=len(checks),total=len(checks)),policySha256=pin,video=picture,
                   memory=memory,diagnosticSha256=diagnostic,captureSha256=capture,
                   callsSha256=doc["callsSha256"],journalRows=len(rows),phases=doc["phases"])
    hevc, avc = summary["clips"]
    manifest = dict(common, receipt=preserve(bundle/"receipt-full.json",receipt,review),recordedUtc=when,
                    timelineSource="recording",clips=summary["clips"],clipWindow=summary["clipWindow"],
                    video=hevc["path"],videoFallback=avc["path"],sha256=hevc["sha256"],fallbackSha256=avc["sha256"],
                    bytes=hevc["bytes"],fallbackBytes=avc["bytes"])
    preserve(bundle/"manifest.json",manifest,review)
    projection = json.loads(subprocess.check_output(["node",HERE/"project.mjs",HERE,bundle],
                            input=data(dict(run=run,manifest=manifest,policy=policy))))
    preserve(bundle/"timeline.json",projection["timeline"],review)
    sanitized = public_files(manifest,projection,pin)
    if not review:
        public.mkdir()
    for c in summary["clips"]:
        sanitized[c["path"]] = (bundle/c["path"]).read_bytes()
    hashes = {name:preserve(public/name,value,review)["sha256"] for name,value in sanitized.items()}
    check({p.name for p in public.iterdir()} == set(sanitized), "unexpected export")
    return dict(checks=len(checks),runId=run_id,approval=projection["verdict"],hashes=hashes,
                receipt=manifest["receipt"],clip=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("pin")
    parser.add_argument("diagnostic")
    parser.add_argument("capture")
    parser.add_argument("--review", action="store_true")
    print(json.dumps(publish(**vars(parser.parse_args())),indent=2))

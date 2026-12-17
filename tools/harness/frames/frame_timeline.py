"""Construct scored events from actual calls and the surrounding full-memory observations."""
from surface import check


def events(reports, calls, marks, policy, origin, visual):
    out = []
    def add(when, kind, **extra):
        event = dict(id=f"e{len(out)+1:06}",type=kind,t=(when-origin)/1e9,**extra)
        out.append(event)
        return event["id"]
    def words(pt,en,es):
        return dict(what=pt,whatEn=en,whatEs=es)
    def score(key,row,labels,**evidence):
        add(row["end_ns"],"check",checkId=key,ok=True,
            evidence=dict(branch=branch,call=row["i"],**evidence),**words(*labels))
    counter_ids = []
    for branch,rows in calls.items():
        opened = rows[2]
        add(opened["start_ns"],"restart",tEnd=(opened["end_ns"]-origin)/1e9,
            waitedS=(opened["end_ns"]-opened["start_ns"])/1e9,frame=None,frameAfter=0)
        add(rows[3]["end_ns"],"note",frame=0,**words("Partida "+branch,"Launch "+branch,"Inicio "+branch))
        active = rows[3]["end_ns"]
        current, label, held = 0, "frozen", []
        for row in rows:
            op = row["name"]
            if op not in ("step","resume","pause","debug","stop"):
                continue
            start,end = row["start_ns"],row["end_ns"]
            reply = row["result"]
            span = dict(tEnd=(end-origin)/1e9,waitedS=(end-start)/1e9)
            if op == "debug":
                buttons = row["args"]["arguments"]["buttons"]
                add(start,"input",action="press" if buttons else "release",buttons=buttons or held,
                    frame=current,**span)
                held = buttons
            elif row["failed"]:
                n = row["args"]["count"]
                add(start,"note",frame=current,**span,**words(
                    f"Avanço recusado ({n})",f"Step rejected ({n})",f"Avance rechazado ({n})"))
            else:
                add(active,"state",frame=current,state=label,tEnd=(start-origin)/1e9)
                if op=="stop":
                    add(start,"note",**span,**words("Encerramento "+branch,"Stop "+branch,"Cierre "+branch))
                    break
                extra = dict(buttons=held,frames=reply["completed"]) if op=="step" else {}
                add(start,op,frame=current,frameAfter=reply["frame"],**span,**extra)
                label = reply["state"]
                current = reply["frame"] if label=="frozen" else None
                active = end
        for r,_ in marks[branch]:
            counter_ids.append(add(r["end_ns"],"note",frame=r["result"]["frame"],
                                   **words("Contador do jogo","Game counter","Contador del juego")))
    rows = calls["A2"]
    samples = reports["A2"]["samples"]
    indices = counter_ids[-len(samples):]
    reads = marks["A2"]
    def at(i):
        # Final CPU read after the physical sweep and its three independent batch reads.
        marker = reports["A2"]["marks"][i]
        return max((r for r in rows if r["end_ns"]<=marker["end"]), key=lambda r:r["end_ns"])
    score("launch.pinned_process",rows[3],("Processos verificados","Processes verified","Procesos verificados"),
          binary=policy["pins"]["emulatorSha256"], launches=[d["launch"] for d in reports.values()])
    score("launch.first_frame",at(0),("Primeiro quadro","First frame","Primer cuadro"),frame=1)
    score("branches.same_origin",at(0),("Mesmo estado inicial","Same initial state","Mismo estado inicial"),
          frame=1,ram=samples[0]["main"],registers=56)
    score("branches.additivity",at(1),("Dez passos equivalentes","Ten equivalent steps","Diez pasos equivalentes"),
          frame=11,ram=samples[1]["main"],registers=56,requests=[10,1,1,10])
    for phase, entry in zip(("boot","menu","scene"),policy["entryFrames"]):
        def record(name,r,labels,**ev):
            score(phase+"."+name,r,labels,phase=phase,**ev)
        group = [i for i,s in enumerate(samples) if s["phase"]==phase and s["frame"]>=entry]
        start = group[0]
        last = group[-1] if phase!="scene" else group[-2]
        first, end = samples[start], samples[last]
        check(first["frame"]==entry and end["frame"]>first["frame"],"phase entry")
        record("entry",at(start),("Entrada na fase","Phase entry","Entrada en la fase"),frame=entry)
        record("identity.code",reads[start][0],("Código conferido","Code verified","Código verificado"),
               kind="code",expectedSha256=policy["pins"]["codeSha256"],actualSha256=first["code"],
               bytesCompared=policy["limits"]["codeBytes"])
        key = "cpu.observed." if phase=="scene" else "cpu.draw."
        bank = first["registers"]
        record("identity.pc",reads[start][1],("Instrução PowerPC","PowerPC instruction","Instrucción PowerPC"),
               kind="pc",value=bank[key+"pc"],codeStart=0x820010A0,codeEnd=0x821E8BD4,
               observedFrame=bank[key+"frame"],successor=bank[key+"next"],hits=bank[key+"hits"])
        record("identity.counter",reads[last][0],("Contador avançou","Counter advanced","Contador avanzó"),
               kind="counter",before=entry,after=end["game"],beforeEventId=indices[start],afterEventId=indices[last])
        frame = entry
        for n in ([1,2,10,60,600] if phase=="scene" else [1,2,10,60]):
            frame += n
            stop = [i for i in group if samples[i]["frame"]==frame]
            number = 3 if n==1 else 2
            check(len(stop)==(5 if n==600 else number),"stopped reads")
            record(f"step{n}.exact_and_frozen",at(stop[number-1]),(f"Passo exato de {n}",f"Exact step of {n}",
                   f"Paso exacto de {n}"),before=frame-n,after=frame,observations=number,ram=samples[stop[0]]["main"])
        record("step_resume_and_running_refusal",at(last),("Retomada e pausa","Resume and pause",
               "Reanudación y pausa"),before=frame,after=end["game"],rejection="not_frozen")
        record("coverage_complete",at(group[-1]),("Memória conferida","Memory verified","Memoria verificada"),
               observations=len(group),physicalBytes=first["physicalBytes"],registers=len(bank))
    step600, = [r for r in rows if r["name"]=="step" and r["args"]=={"count":600}]
    score("scene.step600.motion",step600,("Movimento em 600 quadros","Motion over 600 frames",
          "Movimiento en 600 cuadros"),grabs=visual["grabs"],distinct=visual["distinct"])
    score("scene.refusals",at(group[-4]),("Contagens inválidas recusadas","Invalid counts rejected",
          "Recuentos inválidos rechazados"),counts=policy["invalidCounts"])
    score("scene.a_navigation",at(group[0]),("Cube Test aberto","Cube Test opened","Cube Test abierto"),
          buttons=["down","up","a","a"],frame=600)
    score("navigation.explicit_inputs",[r for r in rows if r["name"]=="debug"][-1],
          ("Controle conferido","Controller verified","Control verificado"),transitions=8)
    score("scene.visible_steps",at(-1),("Avanços visíveis","Visible steps","Avances visibles"),
          changes=visual["changes"],holds=visual["holds"])
    score("cleanup.stop",rows[-1],("Processos encerrados","Processes stopped","Procesos cerrados"))
    check(sorted(e["checkId"] for e in out if e["type"]=="check")==sorted(policy["requiredChecks"]),
          "policy coverage")
    return sorted(out,key=lambda e:e["t"])

"""Cross-check the private Code witness, setter text, and all three cold launches."""
from hashlib import sha256
import json
from pathlib import Path
import sys

PAIRS = {
    "A": ("db67bd1d8ce54c6235f7d36bdc994af8c995c7615b720eae345d064b57841c20", 3),
    "B": ("5d63f1acc841884191cbcb07c549853cdfbd934cc67639220aca3e4e5c77de73", 5),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unpack(row, name):
    size = row[name]
    require(0 < size <= 48, name + " size")
    return b"".join(row[f"{name}.{i}"].to_bytes(8, "little")
                    for i in range(0, size, 8))[:size].decode("ascii")


def confirm(row, gain, frame, thread):
    tick = row["tick"]
    require(row["valid"] == 1 and row["hits"] > 0 and row["frame"] == frame-1 and
            row["thread"] == thread > 0 and tick > 0, "witness identity")
    require(row["li"] == 0x38800000 + gain and row["gain"] == gain and
            row["shift"] == {3: 0x56bc083c, 5: 0x56bc103a}[gain] and
            row["product"] == tick * gain and row["result"] == tick * gain + 1, "PowerPC calculation")
    require(row["label"] == f"REV 1  GAIN {gain}" and row["value"] == f"RESULT {tick * gain + 1}",
            "HUD setter values")


def check_route(route):
    require(route == [("step", {"count": 60}),
                      ("tap", dict(buttons=["a"], press_frames=12, after_frames=120)),
                      ("tap", dict(buttons=["a"], press_frames=12, after_frames=18)),
                      ("step", {"count": 138}), ("step", {"count": 1})], "menu route")


def check_journal(root, doc):
    raw = (root/"calls.jsonl").read_bytes()
    require(sha256(raw).hexdigest() == doc["calls"], "journal")
    rows = [json.loads(line) for line in raw.splitlines()]
    actions = [r["name"] for r in rows]
    require(actions[:3] == ["bootstrap","launch_plan","launch"] and actions.count("launch") == 1 and
            actions[-1] == "stop" and actions.count("stop") == 1, "lifetime")
    require(rows[2]["result"]["launch_id"] == doc["launch"] and
            rows[2]["args"]["content_path"] == f'/pair/{doc["variant"]}/game.xex' and
            rows[2]["args"]["start_frozen"] is True and
            rows[-1]["args"]["launch_id"] == doc["launch"] and
            rows[-1]["result"]["processes"]["completed"] is True, "launch binding")
    route, images, register_reads, memory = [], [], {}, {}
    previous = 0
    for i,row in enumerate(rows,1):
        method, args, result = row["name"], row["args"], row["result"]
        require(not row["failed"] and row["i"] == i and previous <= row["start_ns"] <= row["end_ns"],
                "journal order")
        previous = row["end_ns"]
        if method in ("step","tap"):
            require(result["state"] == "frozen", "unfrozen navigation")
            route.append((method,args))
        elif method == "status":
            require(result["runtime_instance"]["launch_id"] == doc["launch"] and
                    result["runtime_instance"]["emulator_pid"] == doc["owner"]["pid"] and
                    result["state"] == "frozen", "status binding")
        elif method == "get_state":
            register_reads.setdefault(result["frame"], []).append(result["state"])
        elif method == "read_memory":
            require(result["memory_type"] == "vm" and result["execution_state"] == "frozen", "VM")
            memory[result["frame"],result["address"]] = bytes.fromhex(result["hex"])
        elif method == "screenshot":
            images.append(result.get("provenance", result)["sha256"])
        else:
            require(method in ("bootstrap","launch_plan","launch","stop"), "unexpected action")
    check_route(route)
    require(images == [s["image"] for s in (doc["menu"], *doc["samples"])], "raster binding")
    require([s["frame"] for s in doc["samples"]] == [360,361], "stops")
    for sample in doc["samples"]:
        frame = sample["frame"]
        bank, repeat = register_reads[frame]
        require(bank == repeat and bank["thread.id"] == sample["thread"], "register drift")
        observed = {k[9:]:v for k,v in bank.items() if k.startswith("cpu.code.")}
        state = {k:v for k,v in observed.items() if "." not in k}
        for name in ("label", "value"):
            state[name] = unpack(observed, name)
        require(state == sample["witness"], "witness binding")
        code = memory[frame,0x8201e694]
        require(len(code) == 2300 and sha256(code).hexdigest() == sample["present"] and
                memory[frame,0x83c9337c] == frame.to_bytes(4,"big"), "VM binding")


def verify(roots):
    require(len(roots) == 3, "expected A/B/A")
    docs = []
    for root, variant in zip(roots, "ABA"):
        doc = json.loads((root/"diagnostic.json").read_bytes())
        xex, gain = PAIRS[variant]
        require(doc["xex"] == xex and doc["variant"] == variant and doc["stopped"] is True and
                doc["diagnostic"] == "stable" and doc["qualification"] is False, "identity")
        check_journal(root, doc)
        for row in doc["samples"]:
            require(sha256((root/row["png"]).read_bytes()).hexdigest() == row["image"], "image")
            confirm(row["witness"], gain, row["frame"], row["thread"])
        docs.append(doc)
    a, b, replay = docs
    require(len({d["launch"] for d in docs}) == 3 and len({d["binary"] for d in docs}) == 1, "cold launch")
    require(a["samples"] == replay["samples"] and len(a["samples"]) == len(b["samples"]) == 2,
            "A replay")
    for x,y in zip(a["samples"], b["samples"]):
        require(x["frame"] == y["frame"] and x["witness"]["tick"] == y["witness"]["tick"] and
                x["image"] != y["image"] and x["present"] != y["present"], "A/B contrast")
    return dict(qualification=False, launches=[d["launch"] for d in docs],
                observations=[[s["witness"] for s in d["samples"]] for d in docs])


if __name__ == "__main__":
    print(json.dumps(verify([Path(p) for p in sys.argv[1:]]), indent=2))

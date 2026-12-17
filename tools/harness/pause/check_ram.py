"""Re-read every raw 512 MiB capture and bind its block checksums to the Xenia CPU journal."""
import argparse
import hashlib
import json
from pathlib import Path

CHUNK = 65536
RAM = 512 << 20
XEX = "e63b390111bd44cbecf702938ffb3cedcfd9611fdb0fc5b824114d7695e302a4"
BINARY = "51a482dbc841753012386c9bc769e5bd8659ce8e3e3255c7c902026fa9d7d6f5"
BUILDS = {
    BINARY: "89e0b016418776dddac5bf539a862dde85e8c671159c884e6a6cbda5af487f49",
    "14f4f424ace3304c046bb2b1bcea1f0a2cf6d2f0cd5458ac4c3240ea078c9a1a":
        "bb8b3cc7151ace0882e83a27573eb2ab46c486bc282ea071dd45bea70eebac36",
    "45cd5a9515924c7481ccb2fdd4cda754fffbcd689804abca165af77931d428b5":
        "0c090723c78274b87c4d8ca5f307b9cc8a0baa6640adfd08e3f5fed097fc34d0",
}
DRAW = dict(pc=0x8201B2FC, word=0x3FE0842A, next=0x8201B300, successor=0x3BFF33C4,
            result=0xFFFFFFFF842A0000, valid=1)
CUBE = dict(pc=0x82032858, word=0x3D20842A, next=0x8203285C, successor=0xC1630028,
            result=0xFFFFFFFF842A0000, valid=1)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def journal(root, report):
    serial = 0
    pending = None
    previous = 0
    digest = hashlib.sha256()
    with (root / "calls.jsonl").open("rb") as stream:
        for i, line in enumerate(stream, 1):
            digest.update(line)
            row = json.loads(line)
            check(row["i"] == i and previous <= row["start_ns"] <= row["end_ns"], "call order")
            previous = row["end_ns"]
            action, result = row["name"], row["result"]
            if action == "status":
                check(result["runtime_instance"]["launch_id"] == report["launch"], "generation")
            if action == "get_state" and "cpu.export.serial" in result["state"]:
                check(pending is None, "missing physical reads")
                sample = report["samples"][serial]
                serial += 1
                check(sample["launch"] == report["launch"] and sample["export"]["serial"] == serial
                      and sample["frame"] == sample["game"] == sample["export"]["frame"] == result["frame"]
                      and sample["physicalBytes"] == sample["export"]["bytes"] == RAM
                      and result["execution_state"] == "frozen", "export binding")
                bank = sample["registers"]
                expected = {**bank, **{"cpu.export."+k: v for k,v in sample["export"].items()}}
                check(expected == result["state"] and all(type(v) is int for v in expected.values()), "CPU")
                draw = dict(DRAW, hits=sample["frame"], frame=sample["frame"]-1, thread=bank["thread.id"])
                check(all(bank["cpu.draw."+k] == v for k,v in draw.items()), "draw")
                if sample["phase"] == "scene":
                    cube = dict(CUBE, frame=sample["frame"]-1, thread=bank["thread.id"])
                    check(all(bank["cpu.observed."+k] == v for k,v in cube.items()), "cube")
                pending = {}
            elif pending is not None:
                check(action == "read_memory_batch", "intervening command")
                boundary = result["boundary"]
                check(boundary["runtime_generation"] == sample["launch"] and
                      boundary["stop_epoch"] == boundary["memory_mapping_epoch"] == sample["epoch"] and
                      boundary["clocks"] == [{"domain":"frame","value":sample["frame"]}]
                      and result["state"] == "frozen", "batch identity")
                read, = result["reads"]
                offset = read["address"]
                check(read["length"] == CHUNK and read["memory_type"] == "main" and
                      offset == (0,RAM//2,RAM-CHUNK)[len(pending)], "batch range")
                pending[offset] = bytes.fromhex(read["hex"])
                if len(pending) == 3:
                    yield serial, sample, pending
                    pending = None
    check(pending is None and serial == len(report["samples"])
          and digest.hexdigest() == report["callsSha256"], "journal checksum")


def verify_sample(root, serial, sample, anchors):
    hashes = (root / f"{serial}.sha256").read_text().splitlines()
    check(len(hashes) == RAM//CHUNK and (root / f"{serial}.request").stat().st_size == 0, "index")
    aggregate = hashlib.sha256()
    with (root / f"{serial}.bin").open("rb") as stream:
        for i, block_digest in enumerate(hashes):
            data = stream.read(CHUNK)
            check(len(data) == CHUNK and data == anchors.get(i*CHUNK, data)
                  and hashlib.sha256(data).hexdigest() == block_digest, f"sample {serial} block {i}")
            aggregate.update(data)
        check(not stream.read(1) and aggregate.hexdigest() == sample["main"], "aggregate")


def verify_steps(samples):
    prior = None
    for i, target in enumerate((2, 3, 6, 56, 57, 60, 596, 597, 600)):
        first, repeated = samples[2*i:2*i+2]
        check(first["frame"] == target and first["phase"] == ("boot", "menu", "scene")[i//3],
              "step position")
        check(dict(first, export=dict(first["export"], serial=repeated["export"]["serial"])) == repeated,
              "step drift")
        if prior:
            check(first["main"] != prior["main"] and first["epoch"] != prior["epoch"] and
                  first["registers"]["cpu.observed.ticks"] > prior["registers"]["cpu.observed.ticks"] and
                  first["registers"]["thread.id"] == prior["registers"]["thread.id"], "step progress")
        prior = first


def verify(root, pin):
    raw = (root / "diagnostic.json").read_bytes()
    check(hashlib.sha256(raw).hexdigest() == pin, "receipt checksum")
    report = json.loads(raw)
    check(report["binary"] in BUILDS and BUILDS[report["binary"]] == report["result"] and
          report["pins"]["xex"] == XEX and
          report["diagnostic"] == "stable" and report["stopped"] is report["physicalScan"] is True,
          "receipt identity")
    expected = 24 if "phases" in report else 18 if report.get("frameSteps") is True else 4
    check(len(report["samples"]) == expected, "coverage")
    for serial, sample, anchors in journal(root, report):
        verify_sample(root / "samples", serial, sample, anchors)
    if expected == 18:
        verify_steps(report["samples"])
    if expected == 24:
        for i, phase in enumerate(("boot", "menu", "scene")):
            before, *frozen, last = report["samples"][i*8:i*8+8]
            first = frozen[0]
            check(all(s["phase"] == phase for s in (before,*frozen,last)), "phase")
            for j, sample in enumerate(frozen):
                check(all(sample[k] == first[k] for k in ("frame","game","code","main","registers","scene"))
                      and sample["export"]["digest"] == first["export"]["digest"] and
                      (j == 5 or sample["epoch"] == first["epoch"]), "unstable stop")
            for a,b in ((before, first),(first,last)):
                check(a["frame"] < b["frame"] and a["main"] != b["main"] and
                      a["registers"]["cpu.observed.ticks"] < b["registers"]["cpu.observed.ticks"], "progress")
    return dict(qualification=False, launch=report["launch"], samples=expected, bytes=RAM*expected,
                blocks=RAM//CHUNK*expected, independentBatchReads=3*expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("pin")
    print(json.dumps(verify(**vars(parser.parse_args()))))

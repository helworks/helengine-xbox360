"""Validate PM4 records in place. Only emit counts and integrity receipts."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from build import digest, require
from observe import MENU, REFERENCE


def frames(stream):
    total = frame = draws = count = indexed = 0
    primitives = Counter()
    ordered = sha256()
    for row in stream:
        total += len(row)
        require(total <= 64*1024*1024 and len(row) < 4096 and row.endswith(b"\n"), "record size")
        tag, number, *data = row.rstrip(b"\n").split(b"\t")
        require(int(number) == frame+1 and frame < 361, "sequence")
        if tag == b"D":
            ordinal, primitive, n, index, accepted = map(int, data)
            draws += 1
            require(ordinal == draws and 0 <= primitive < 64 and 0 <= n <= 65535 and
                    index in (0, 1) and accepted == 1, "draw")
            count += n
            indexed += index
            primitives[primitive] += 1
            ordered.update(b"\t".join(data) + b"\n")
            continue
        require(tag == b"S", "invalid tag")
        packets, words, submitted, indices, errors = map(int, data[:5])
        hist = {}
        for field in data[5:]:
            opcode, qty = map(int, field.split(b"="))
            require(0 <= opcode < 128 and opcode not in hist and qty > 0, "PM4 opcode")
            hist[opcode] = qty
        require(hist.get(0x64) == 1 and sum(hist.values()) == packets and
                packets*2 <= words <= packets*16385 and
                hist.get(0x22, 0)+hist.get(0x36, 0) >= draws and
                (draws, count, 0) == (submitted, indices, errors), "PM4 totals")
        frame += 1
        yield dict(swap=frame, packets=packets, words=words, draws=draws, indices=count,
                   indexed=indexed, primitives=dict(primitives), opcodes=hist,
                   draw_sequence=ordered.hexdigest())
        draws = count = indexed = 0
        primitives.clear()
        ordered = sha256()
    require(draws == 0, "pending draw")


def review(root):
    diag = root/"diagnostic.json"
    trace = root/"pm4.tsv"
    report = json.loads(diag.read_bytes())
    samples = report["samples"]
    require(report["diagnostic"] == "stable" and report["stopped"] is True and
            report["menu"]["image"] == MENU and [s["frame"] for s in samples] == [360,361] and
            [s["image"] for s in samples] == REFERENCE[report["variant"]], "reference")
    require(0 < trace.stat().st_size <= 67108864, "trace size")
    with trace.open("rb") as stream:
        items = list(frames(stream))
    require(report["swaps_at_capture"] == [59,359,360] and report["drained"] == 361, "boundaries")
    require(len(items) == 361 and all(items[i-1]["draws"] for i in (60,360,361)), "incomplete")
    return dict(qualification=False, variant=report["variant"], xex=report["xex"],
                binary=report["binary"], diagnostic=digest(diag), trace=digest(trace),
                calls=report["calls"], images=[MENU]+REFERENCE[report["variant"]],
                swaps=len(items), packets=sum(i["packets"] for i in items),
                words=sum(i["words"] for i in items), draws=sum(i["draws"] for i in items),
                indices=sum(i["indices"] for i in items), samples=[items[i-1] for i in (60,360,361)])


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2))

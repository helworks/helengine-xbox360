"""Relink only the private observation points for the menu-routed Code XEX pair."""
import json
import os
from pathlib import Path
import subprocess

import admit
import budget
import private
from observer import instrument

BASE_RESULT = "0c090723c78274b87c4d8ca5f307b9cc8a0baa6640adfd08e3f5fed097fc34d0"
BASE_BINARY = "45cd5a9515924c7481ccb2fdd4cda754fffbcd689804abca165af77931d428b5"
SITES = (0x8201e758, 0x8201e78c, 0x8201e950, 0x8201e9d4, 0x8201e9e8, 0x8201ea38, 0x8201ea58)
OUT = private.WORK / "jit-private"
digest = private.b.digest
check = private.check


def patch():
    root = private.JIT / "src/xenia"
    seq = (root / instrument.SEQ).read_text()
    app = (root / instrument.APP).read_text()
    swap = instrument.replace
    original = "pc == 0x82032858 || pc == 0x8203285c || pc == 0x8201b2fc || pc == 0x8201b300"
    seq = swap(seq, original, " || ".join(f"pc == {s:#x}" for s in SITES))
    app = swap(app, "DrawObserver draw_observer;", (Path(__file__).with_name("code.inc")).read_text())
    app = swap(app, "draw_observer.publish(s);", "code_observer.publish(s);")
    app = swap(app, original.replace("==", "!=").replace("||", "&&"),
               " && ".join(f"pc != {s:#x}" for s in SITES))
    app = swap(app, "    cube_observer.invalid.store(true);", "    code_observer.invalid.store(true);")
    start = app.index("  if (pc == 0x8201b2fc || pc == 0x8201b300) {")
    end = app.index("  return 0;", app.index("  cube_observer.record(ctx,", start))
    app = app[:start] + """  code_observer.observe(ctx, ctx->virtual_membase, pc, word, current_frame(),
                        thread->thread_id(), ctx->r[4], ctx->r[21], ctx->r[28]);
""" + app[end:]
    return {instrument.SEQ: seq, instrument.APP: app, budget.HEADER: budget.scheduler()}


def build():
    check(os.environ["BUILD_SHA"] == BASE_RESULT and budget.FAST, "base selection")
    budget.install()
    budget.verify_header(private.JIT)
    private.a.BASELINE = admit.CONTROL
    binary, _ = private.a.verify_inputs(private.JIT, BASE_RESULT, private.CONTROL)
    check(binary == BASE_BINARY, "base identity")
    plan = json.loads((private.JIT / "plan.json").read_bytes())
    OUT.mkdir()
    outputs = {}
    for file, text in patch().items():
        path = OUT / "src/xenia" / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        outputs[file] = digest(path)

    # Rebuild both source files and replace the private x64 archive member.
    # Only link against inputs from the pinned build. Never modify it in place.
    commands = []
    for cmd in plan["commands"][:2]:
        argv = list(cmd)
        for i, part in enumerate(argv):
            if part.removeprefix("-I").startswith(str(private.JIT)+"/"):
                argv[i] = part.replace(str(private.JIT), str(OUT))
        commands.append(argv)
    lib = "libxenia-cpu-backend-x64.a"
    commands += [["/usr/bin/cp", "--no-clobber", str(private.JIT/lib), str(OUT/lib)],
                 ["/usr/bin/llvm-ar", "rDs", str(OUT/lib), str(OUT/"x64_sequences.cc.o")]]
    link = plan["commands"][-1]
    outputs_to_replace = ("link.d", "lto", "xenia_canary", lib, "emucap_xenia.cpp.o")
    commands.append([part.replace(str(private.JIT), str(OUT))
                     if any(part.endswith("/"+name) for name in outputs_to_replace) else part
                     for part in link])
    for cmd in commands:
        print(json.dumps(cmd))
        subprocess.run(cmd, cwd=OUT, check=True)
    for name in ("emucap_xenia.cpp.o.d", "x64_sequences.cc.o.d"):
        paths = [p for p in (OUT/name).read_text().split() if p.endswith(budget.HEADER)]
        check(len(paths) == 1 and digest(Path(paths[0])) == outputs[budget.HEADER], "scheduler linkage")
    result = dict(commands=commands, outputs=outputs, base=BASE_RESULT, sites=SITES,
                  binary=digest(OUT / "xenia_canary"))
    check(result["binary"] != BASE_BINARY, "unchanged binary")
    (OUT/"result.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    build()

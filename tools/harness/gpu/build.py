"""Rebuild PM4 dispatch only, preserving the two verified inputs as read-only."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

BASE = Path("/buildroot/jit-private")
CODE = Path("/codebase/jit-private")
OUT = Path("/trial/jit-private")
GPU = Path("/home/helena/dev/helworks-emu/emucap/adapters/xenia/work/xenia-canary/src/xenia/gpu")
CODE_SHA = "3eae7ea9c8e66f07d76395d2b272ec79e820f61190e07b896eb0256a552e39c0"
FILES = [
    ("command_processor.cc", "libxenia-gpu.a",
     "15a1f35e8fac59edb485aaeb9b6cdc840e0ddbebae05bd11a3a54d66d6e6fd8a",
     "83b39a12f7586a2b13d1e0c10151c01da76bc7d71200d7efa723d37f950c45e7"),
    ("vulkan/vulkan_command_processor.cc", "libxenia-gpu-vulkan.a",
     "03f22d5997795f1f954b3ba1c9db0e00b16c91097a01c9de29ee4946297a9c47",
     "4e36ed6fa18e2b10f49bb3db805f1f34c8dde5c475685110be822f67c032e63c"),
]


def require(condition, item):
    if not condition:
        raise ValueError(item)


def digest(path):
    with path.open("rb") as f:
        h = sha256()
        while data := f.read(1048576):
            h.update(data)
        return h.hexdigest()


def verify(path, pin):
    require(digest(path) == pin, path)


def once(text, needle, replacement):
    require(text.count(needle) == 1, needle)
    return text.replace(needle, replacement)


def patch(header, observer):
    header = once(header, "#pragma once", "#pragma once\n" + observer)
    header = once(header, "      viz_draw_predicate_ = {};", """
      helworks_pm4().draw(unsigned(vgt_draw_initiator.prim_type),
                           unsigned(vgt_draw_initiator.num_indices),
                           is_indexed, draw_succeeded);
      viz_draw_predicate_ = {};""")
    anchor = "    trace_writer_.WritePacketEnd();\n#if XE_ENABLE_TRACE_WRITER_INSTRUMENTATION == 1"
    return once(header, anchor, "    helworks_pm4().packet(opcode, count, result);\n" + anchor)


def build():
    import shutil
    verify(BASE/"plan.json", "c5ea92baced73700b057ad8a146f3a8dc33182843e57c418c4c2eced7a7573b3")
    verify(CODE/"result.json", CODE_SHA)
    verify(CODE/"emucap_xenia.cpp.o", "50011031fb2f677e7b068ebbeff3148e6d6f6f7b3cd8861d630a7c9abdc8074a")
    cpu = "libxenia-cpu-backend-x64.a"
    verify(CODE/cpu, "55d04589ec7e447eb96488099d70309eda0fe417ff5083fd95c71d5f2b55d87f")
    result = json.loads((CODE/"result.json").read_text())
    plan = json.loads((BASE/"plan.json").read_text())
    header = GPU/"pm4_command_processor_implement.h"
    verify(header, "da4d1834ffc76eb15db2bab58dade30b5d0e72e4f1f009741c40dc82d44ebf0b")
    hook = Path(__file__).with_name("pm4.inc")
    OUT.mkdir()
    root = OUT/"src/xenia"
    for name, pin in result["outputs"].items():
        original = CODE/"src/xenia"/name
        verify(original, pin)
        (root/name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(original, root/name)
    overlay = root/header.name
    overlay.write_text(patch(header.read_text(), hook.read_text()))
    result["outputs"][overlay.name] = digest(overlay)
    link = [arg.replace(str(OUT), str(CODE)) if arg in (str(OUT/cpu), str(OUT/"emucap_xenia.cpp.o"))
            else arg for arg in result["commands"][-1]]
    jobs = []
    for path, lib, src_sha, lib_sha in FILES:
        src = GPU/path
        verify(src, src_sha)
        verify(BASE/lib, lib_sha)
        [args] = [c for c in plan["commands"] if c[-1] == str(src)]
        copy = root/src.name
        include = "../" if "/" in path else ""
        copy.write_text("#include <cstdio>\n" + once(src.read_text(), f'#include "{include}{header.name}"',
                                                    f'#include "{overlay}"'))
        result["outputs"][copy.name] = digest(copy)
        obj = OUT/(src.name + ".o")
        compile_cmd = [*args[:-9], "-iquote", str(src.parent), "-MD", "-MF", str(obj)+".d",
                       "-o", str(obj), "-c", str(copy)]
        shutil.copyfile(BASE/lib, OUT/lib)
        for cmd in [compile_cmd, ["/usr/bin/llvm-ar", "rDs", str(OUT/lib), str(obj)]]:
            subprocess.run(cmd, cwd=OUT, check=True)
            jobs.append(cmd)
        require(str(overlay) in Path(str(obj)+".d").read_text().split(), "overlay")
        require(str(BASE/lib) in link, "link")
        link = [str(OUT/lib) if a == str(BASE/lib) else a for a in link]
    subprocess.run(link, cwd=OUT, check=True)
    result.update(binary=digest(OUT/"xenia_canary"), commands=jobs+[link], pm4=digest(hook),
                  code_plan=CODE_SHA)
    (OUT/"result.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    build()

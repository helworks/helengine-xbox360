"""Build every consumer of the modified header, using the sealed Ninja graph."""
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

from observer import build_plan as b, instrument

HERE = Path(__file__).resolve().parent
HEADER = "app/emucap/emucap_xenia_scheduler.h"
BACKEND = "cpu/backend/x64/x64_backend.cc"
FAST = os.environ.get("X360_POLL_BUDGET") == "2"
BASE = b.commands
PREPARE = b.prepare
EXTRA = {HEADER: "fc019d8c0f678ab53eee9feb28bcf5221d7feb5672811034e0d0277f6d24d4e5"}
DEPS = "a0efffde0be1f7df0881bd128f8e281353fd70c714dc0780fb440e97e5efb323"
CONSUMERS = "4b29e8d161ab4c96db61d1cba78ae1f13d622e0a79fd8d6190e266c0e3b6fce1"


def scheduler():
    source = b.SOURCE / "src/xenia" / HEADER
    b.check(b.digest(source) == EXTRA[HEADER], "scheduler revision")
    text = source.read_text()
    swap = instrument.replace
    text = swap(text, "#pragma once", "#pragma once\n#include <atomic>")
    text = swap(text, "class Scheduler {", "class Scheduler {\n  struct SchedulerMutex;")
    text = swap(text, "mutable std::mutex mu_;std::condition_variable cv_;",
                (HERE / "budget.inc").read_text())
    text = text.replace("lock_guard<std::mutex>", "lock_guard<SchedulerMutex>")
    text = text.replace("unique_lock<std::mutex>", "unique_lock<SchedulerMutex>")
    text = swap(text, "std::map<uint32_t,Actor> actors_", "mutable std::map<uint32_t,Actor> actors_")
    text = swap(text, "uint64_t quantum_,now_=0,", "mutable uint64_t now_=0;uint64_t quantum_,")
    text = swap(text, "  void Poll(uint64_t units=1) {", """
#ifdef CHECK_CREDITS
  uint32_t PendingBudgetForTest() const { return uint32_t(budget_.load()); }
#endif
  void Poll(uint64_t units=1) {
    if (units == 1 && !host_depth_ && current_) {
      uint64_t budget = budget_.load();
      if (uint32_t(budget) && uint32_t(budget >> 32) == current_ &&
          budget_.compare_exchange_strong(budget, budget - 1)) return;
    }
    PollLocked(units);
  }
 private:
  void PollLocked(uint64_t units) {""")
    text = swap(text, "  void Yield() {", " public:\n  void Yield() {")
    if FAST:
        text = swap(text, """  void Poll(uint64_t units=1) {
    if (units == 1 && !host_depth_ && current_) {
      uint64_t budget = budget_.load();
      if (uint32_t(budget) && uint32_t(budget >> 32) == current_ &&
          budget_.compare_exchange_strong(budget, budget - 1)) return;
    }""", """  bool TryInstruction() noexcept {
    if (host_depth_ || !current_) return false;
    uint64_t budget = budget_.load();
    return uint32_t(budget) && uint32_t(budget >> 32) == current_ &&
           budget_.compare_exchange_strong(budget, budget - 1);
  }
  void Poll(uint64_t units=1) {
    if (units == 1 && TryInstruction()) return;""")
    return swap(text, "if(a.remaining && !Due() && !a.suspended && !units)return;", """
      if(a.remaining && !Due() && !a.suspended && !units) {
        GrantBudget(a, deadline);
        return;
      }""")


def backend():
    source = b.SOURCE / "src/xenia" / BACKEND
    b.check(b.digest(source) == "b1f45f4ef3b6e5cf0491354162816dcbee6b628cf91c025925d5615269389e75",
            "backend revision")
    swap = instrument.replace
    original = "static uint64_t EmucapSchedulerPoll(void*) {"
    text = swap(source.read_text(), original, (HERE / "probe_budget.inc").read_text()+"\n"+original)
    anchor = "  vmovups(ptr[rsp], xmm0); vstmxcsr(dword[rsp + 16]);"
    text = swap(text, anchor, """
  // Keep the existing 216-byte unwind frame. These two words fit the gaps
  // before and after the slow path's SIMD spills, with RSP aligned for SysV.
  Xbyak::Label charged;
  mov(ptr[rsp + 24], rdi);
  mov(ptr[rsp + 192], r11);
  mov(rdi, reinterpret_cast<uint64_t>(&emucap_xenia::Scheduler::Global()));
  mov(rax, reinterpret_cast<uint64_t>(&TryInstructionBudget));
  call(rax);
  mov(r11, ptr[rsp + 192]);
  mov(rdi, ptr[rsp + 24]);
  test(al, al);
  jnz(charged, Xbyak::CodeGenerator::T_NEAR);
""" + anchor)
    anchor = "  vldmxcsr(dword[rsp + 16]); vmovups(xmm0, ptr[rsp]);"
    return swap(text, anchor, anchor+"\n  L(charged);")


@lru_cache(maxsize=1)
def consumers():
    root = b.SOURCE / "build"
    b.check(b.digest(root / ".ninja_deps") == DEPS, "Ninja deps")
    deps = subprocess.check_output(["ninja", "-f", "build-Release.ninja", "-t", "deps"],
                                   cwd=root, text=True)
    objects = []
    for line in deps.splitlines():
        if line and not line.startswith(" "):
            obj = line.split()[0]
        elif line.strip() == str(b.SOURCE / "src/xenia" / HEADER):
            objects.append(obj)
    raw = "".join(o+"\n" for o in sorted(objects))
    b.check(sha256(raw.encode()).hexdigest() == CONSUMERS, "scheduler dependency inventory")
    return [o.removesuffix(":") for o in objects]


def commands(text, source, out):
    """Preserve all upstream flags and substitute only private objects and archives."""
    steps = BASE(text, source, out)
    inc = ["-I"+str(out / "src"), "-I"+str(out / "src/xenia/app/emucap")]
    for compiler in steps[:2]:
        compiler[1:1] = inc
    link = steps.pop()
    steps = steps[:2]
    libs = {}
    for obj in consumers():
        name = Path(obj).name
        project = re.search(r"/CMakeFiles/([\w-]+)\.dir/", obj).group(1)
        original = source / "build" / obj
        dest = str(out / name)
        if obj not in (b.CPU, b.APP):
            deps, p = b.edge(text, obj, "CXX_COMPILER__"+project+"_unscanned_Release")
            src, = deps
            b.check(src.startswith(str(source / "src/xenia")+"/") and
                    "-flto=thin" in p["FLAGS"], "unexpected TU")
            if FAST and src == str(source / "src/xenia" / BACKEND):
                p["INCLUDES"][:0] = ["-iquote", str(Path(src).parent)]
                src = str(out / "src/xenia" / BACKEND)
            steps.append(["/usr/bin/clang++", *inc, *p["DEFINES"], *p["INCLUDES"], *p["FLAGS"],
                          "-MD", "-MT", dest, "-MF", dest+".d", "-o", dest, "-c", src])
        if project == "xenia-app":
            if obj != b.APP:
                b.check(link.count(str(original)) == 1, "app link")
                link[link.index(str(original))] = dest
        else:
            libs.setdefault(project, []).append(dest)
    for project, objects in libs.items():
        archive = "obj/Linux/Release/lib"+project+".a"
        old = str(source / "build" / archive)
        new = str(out / Path(archive).name)
        steps.append(["/usr/bin/cp", "--no-clobber", old, new])
        steps.append(["/usr/bin/llvm-ar", "rDs", new, *objects])
        if archive != b.LIB:
            b.check(old in link, "archive link")
            link = [new if arg == old else arg for arg in link]
    return steps + [link]


def prepare(out, expected):
    pin = PREPARE(out, expected)
    path = out / "plan.json"
    b.check(b.digest(path) == pin, "preliminary plan")
    plan = json.loads(path.read_bytes())
    header = out / "src/xenia" / HEADER
    with header.open("x") as stream:
        stream.write(scheduler())
    plan["inputs"][str(header)] = b.digest(header)
    if FAST:
        target = out / "src/xenia" / BACKEND
        with target.open("x") as stream:
            stream.write(backend())
        plan["inputs"][str(target)] = b.digest(target)
    path.write_text(json.dumps(plan, sort_keys=True, indent=2))
    return b.digest(path)


def install():
    b.commands = commands
    b.prepare = prepare
    b.EXTRA.update(EXTRA)
    # A replaced library is no longer in the final link command. Keep its
    # original bytes and every newly compiled source in the input inventory.
    ninja = (b.SOURCE / "build" / b.NINJA).read_text()
    for obj in consumers():
        project = re.search(r"/CMakeFiles/([\w-]+)\.dir/", obj).group(1)
        if project != "xenia-app":
            path = "obj/Linux/Release/lib"+project+".a"
            if path not in b.BUILD:
                b.BUILD[path] = b.digest(b.SOURCE / "build" / path)
        if obj not in (b.APP, b.CPU):
            src, = b.edge(ninja, obj,
                          "CXX_COMPILER__"+project+"_unscanned_Release")[0]
            b.EXTRA[str(Path(src).relative_to(b.SOURCE / "src/xenia"))] = b.digest(Path(src))
    b.BUILD[".ninja_deps"] = DEPS


def verify_header(directory):
    header = directory / "src/xenia" / HEADER
    b.check(header.read_text() == scheduler(), "scheduler differs from the harness")
    if FAST:
        b.check((directory / "src/xenia" / BACKEND).read_text() == backend(), "JIT thunk drift")
    for obj in consumers():
        depfile = directory / (Path(obj).name+".d")
        matches = [p for p in depfile.read_text().split() if p.endswith(HEADER)]
        b.check(matches == [str(header)], "wrong scheduler header for "+obj)


def test():
    """Compare complete scheduler snapshots and callback order in both builds."""
    Path("emucap_xenia_scheduler.h").write_text(scheduler())
    outputs = []
    for name, flags in (("base", ["-I"+str((b.SOURCE / "src/xenia" / HEADER).parent)]),
                        ("optimized", ["-I.", "-DCHECK_CREDITS"])):
        if name == "optimized" and FAST:
            flags.append("-DCHECK_THUNK")
        subprocess.run(["/usr/bin/clang++", "-std=c++20", "-O3", "-mavx", "-pthread", "-x", "c++",
                        *flags, str(HERE / "test_scheduler.inc"), "-o", name], check=True)
        outputs.append(subprocess.check_output(["./"+name], timeout=10))
    b.check(outputs[0] == outputs[1] and outputs[0], "scheduler divergence")
    print("scheduler snapshots", sha256(outputs[0]).hexdigest())


def build(private):
    """Run two independent compiler jobs on the two reserved cores, then archive and link."""
    out = private.JIT
    b.ROOT = out.parent
    for tool in ("clang++", "ld.lld", "llvm-ar"):
        version = subprocess.check_output(["/usr/bin/"+tool, "--version"], text=True)
        b.check(re.search(r"\b21\.1\.8\b", version), tool)
    pin = prepare(out, json.loads(private.PINS.read_bytes()))
    plan = private.a.checked_json(out / "plan.json", pin)
    b.validate_plan(out, plan)

    def run(command):
        print(json.dumps(command), flush=True)
        subprocess.run(command, cwd=out, check=True)

    commands = plan["commands"]
    split = len(consumers())
    b.check(all("-c" in argv for argv in commands[:split]), "compiler order")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run, commands[:split]))
    verify_header(out)
    for command in commands[split:]:
        run(command)
    print("result", b.seal(out, pin, b.IMAGE, "21.1.8"))


if __name__ == "__main__":
    test()

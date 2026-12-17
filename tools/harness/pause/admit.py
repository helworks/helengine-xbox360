"""Observe one cold Demo Disc launch. The short admission never qualifies a proof."""
import os
from functools import partial
from pathlib import Path
import shutil
import private
from continuous import FILES, Recorder, digest as file_digest

RESULT = "810c57714302bf8ed7d149e6afea0f8326870bc5de32dfaec8d409dcafd3afc6"
CONTROL = "7bf28bf708e7a539b15286617248dc70228a83c83f7601c952244921c6bf8760"
SERVER = private.d.EMU.parent / "evidence/sprint-20261209/emucap-mcp-ps1-r3"
SERVER_SHA = "bb48f9356051053ed62dfbd3e130f15ef10da59c7774f4b97d544cfbcb9d6465"


def main():
    if os.environ.get("X360_POLL_BUDGET") in ("1", "2"):
        import budget
        budget.install()
        budget.verify_header(private.JIT)
    cpu = int(os.environ["CAPTURE_CPU"])
    private.check(cpu in (2, 6) and os.sched_getaffinity(0) == {2, 3, cpu}, "limits")
    # Keep the original verified launcher and journal. Add only the recorder
    # binding after verification of the executable and title inside /proc.
    started = private.a.started
    original_client = private.Mcp

    def guarded_client(original, env, work):
        # The original shared MCP can dispatch Step while running. Use the
        # separately sealed Rust server with the pre-dispatch frozen check.
        private.check(Path(original) == private.d.EMU / "target/release/emucap-mcp", "server selection")
        private.check(file_digest(SERVER) == SERVER_SHA, "candidate MCP")
        client = original_client(str(SERVER), env, work)
        exe = Path("/proc") / str(client.proc.pid) / "exe"
        private.check(exe.resolve(strict=True) == SERVER and file_digest(exe) == SERVER_SHA, "active MCP")
        return client

    os.sched_setaffinity(0, {cpu})
    with Recorder(Path("/capture")) as recorder:
        # Keep the X server and recorder at normal priority on the same
        # reserved cores. Lower the entire emulator process tree.
        private.check(os.nice(19) == 19, "emulator priority")
        os.sched_setaffinity(0, {2, 3} - {cpu})
        def observe(status, *args):
            launch = started(status, *args)
            recorder.bind(status["runtime_instance"]["emulator_pid"])
            return launch

        private.a.started = observe
        try:
            if os.environ["MODE"] == "framesproof":
                import capture_frames
                private.Mcp = guarded_client
                capture_frames.collect(recorder, started, CONTROL, SERVER_SHA)
                return
            digest = RESULT
            if os.environ["MODE"] in ("verify", "frames", "measure"):
                import phases
                digest = os.environ["BUILD_SHA"]
                private.a.exercise = partial(phases.run, recorder=recorder, frames=os.environ["MODE"] == "frames")
            if os.environ["MODE"] in ("frames", "measure"):
                private.Mcp = guarded_client
            private.diagnostic("full" if os.environ["MODE"] == "measure" else "short", digest, CONTROL)
            recorder.mark()
        finally:
            private.a.started = started
            private.Mcp = original_client


if __name__ == "__main__":
    try:
        main()
    finally:
        # Flush the complete recording to the durable HDD, even after a
        # failed observation. No subsequent run reuses this directory.
        for name in (*FILES, "capture.json"):
            source = Path("/capture") / name
            if source.exists():
                target = private.WORK / name
                with source.open("rb") as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
                private.check(file_digest(source) == file_digest(target), "recording transfer")

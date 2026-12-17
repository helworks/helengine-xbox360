"""Use the audited code-4 container policy and tools without changing them."""
import os
from pathlib import Path
import subprocess
import sys

from build import once, require, verify

BASE = Path("/mnt/media_8tb_2/helworks-runs/x360-harness")
LAUNCHER = BASE/"tools-20261216-code-4"
CODE = BASE/"codebuild-e55ec6a0-35dd-4ae6-9d6e-9b7dc36c151b"
BUILD = "build-4d29fb2c-ab8e-4646-a131-e9092f9b36f4"
BASE_PIN = "0c090723c78274b87c4d8ca5f307b9cc8a0baa6640adfd08e3f5fed097fc34d0"


def launcher(source, tracer):
    # Exclusive CPUs 0 and 1. Never uses the recorder or its lock.
    source = once(source, "slots/1.lock", "slots/0.lock")
    source = once(source, 'exec 8<"$root/build/.emucap-linux-slots/rec-1.lock"\n', "")
    source = once(source, "flock -n 9 && flock -n 8", "flock -n 9")
    source = once(source, "cores=2,3\n", "cores=0,1\n")
    source = once(source, "capture=2", "capture=0")
    source = once(source, '    -e X360_POLL_BUDGET=', f'''    --mount "type=bind,src={tracer},dst=/tracer,readonly" \\
    --mount "type=bind,src={CODE},dst=/codebase,readonly" \\
    -e X360_POLL_BUDGET=''')
    source = once(source, "/harness/code_build.py", "/tracer/build.py")
    return once(source, "/harness/code_run.py", "/tracer/observe.py")


def main():
    here = Path(__file__).resolve().parent
    require(here.parent == BASE and here.name.startswith("tools-xenos-"), "tracer root")
    require(CODE.resolve(strict=True) == CODE and LAUNCHER.resolve(strict=True) == LAUNCHER, "roots")
    verify(LAUNCHER/"manifest.sha256", "bd3e27d68a957283e258cced59f6649ec03cfb30d39fdf49959f5aea530cbd16")
    for folder in (here, LAUNCHER):
        subprocess.run(["sha256sum", "-c", "--strict", "--quiet", "manifest.sha256"],
                       cwd=folder, check=True)
    if sys.argv[1:] == ["build"]:
        args = ["codebuild", BUILD, BASE_PIN]
    else:
        _, folder, pin, variant = sys.argv
        args = ["code", folder, pin, variant]
    path = LAUNCHER/"run.sh"
    script = launcher(path.read_text(), here)
    os.environ["X360_POLL_BUDGET"] = "2"
    os.execv("/bin/bash", ["bash", "-c", script, str(path), *args])


if __name__ == "__main__":
    main()

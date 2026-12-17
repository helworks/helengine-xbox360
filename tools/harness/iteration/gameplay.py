"""Convert the two shared Harness C# units with a resident Xbox 360 Roslyn worker."""
from contextlib import contextmanager
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading

REPO = Path(__file__).resolve().parents[3]
ROOT = REPO.parent
BUILD = ROOT / "builds"
INPUTS = BUILD / "helengine-xbox/xbox/harness"
PROJECT = INPUTS / "managed"
TOOL = BUILD / "helengine-ps1/code-loop/managed/bin/helengine.buildcli/debug/codegen/codegen.exe"
CATALOG = ROOT / "helengine/engine/helengine.editor/codegen/features/helengine-feature-catalog.json"
SHARED = ROOT / "helengine-ps1/tools/harness/ps1-code/iteration/hot_codegen/client.py"
MODULE = Path("assets/codebase/Harness")
CS = ("HarnessSceneComponent.cs", "HarnessState.cs")
UNITS = tuple(name[:-3] + ext for name in CS for ext in (".cpp", ".hpp"))

spec = spec_from_file_location("shared_worker", SHARED)
shared = module_from_spec(spec)
spec.loader.exec_module(shared)


def options():
    """Read the native platform's C++ settings. Never reuse the fixture's Xbox options."""
    source = (REPO / "builder/Xbox360PlatformDefinitionFactory.cs").read_text()
    profile = source.split("PlatformSerializationEndianness.BigEndian,", 1)[1].split("]);", 1)[0]
    values = dict(re.findall(r'new\("([^"]+)", "[^"]+", PlatformSettingKind\.\w+, "([^"]+)"', profile))
    if (values["pointer-size-bytes"], values["codegen-runtime-provider-header"],
            values["codegen-use-exceptions"]) != ("4", "X360RuntimeProvider.hpp", "false"):
        raise ValueError("Xbox 360 ABI changed")
    values.update({"runtime-specialization": "x360-embedded-archive", "codegen-enabled-features": "shaders",
                   "codegen-forced-disabled-features": "debug_overlay", "real-arithmetic-bits": "32",
                   "real-storage-bits": "32"})
    remap, = [s for s in (PROJECT / "options.txt").read_text().splitlines() if s.startswith("type-remaps=")]
    return [f"{k}={v}" for k, v in values.items()] + [remap]


class Converter(shared.HotConverter):
    def _start(self):
        args = ["dotnet", self.dll, self.tool, "--gameplay-runtime", self.templates,
                "--cpp", "--project", self.project, "--feature-catalog", self.catalog,
                "--platform", "x360", "--language", "cpp", "--endianness", "big"]
        for item in self.options:
            args.extend(["--set", item])
        with self.log.open("wb") as log:
            self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=log, env=self.env, cwd=self.project.parent)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()


@contextmanager
def session():
    """Hold reference assemblies, source snapshots and output directories inside one verified lease."""
    base = shared.sweet_root()
    packages = str(Path.home() / ".nuget/packages")
    env = dict(os.environ, NUGET_PACKAGES=packages, NuGetAudit="false", RestoreSources=packages,
               DOTNET_PROCESSOR_COUNT="2", UseSharedCompilation="false")
    with tempfile.TemporaryDirectory(dir=base, prefix="x360-managed-") as work:
        root = Path(work)
        shutil.copytree(PROJECT / "references", root / "references")
        shutil.copyfile(PROJECT / "Harness.csproj", root / "Harness.csproj")
        src = root / "sources"
        src.mkdir()
        shutil.copyfile(PROJECT / "GlobalUsings.g.cs", src / "GlobalUsings.g.cs")
        with Converter(root/"Harness.csproj", TOOL, CATALOG, env, options(), gameplay_only=True) as worker:
            contract = None
            index = 0

            def build(directory):
                nonlocal contract, index
                directory = Path(directory)
                if {p.name for p in directory.glob("*.cs")} != set(CS):
                    raise ValueError("two Harness sources required")
                for name in CS:
                    shutil.copyfile(directory / name, src / name)
                index += 1
                out = root / f"edit-{index}"
                result = worker.convert(out)
                report = result["report"]
                spec = {k: report[k] for k in ("assemblyName", "emittedTypeCount", "activeProfiles",
                                               "buildFeatures", "registeredRuntimeRequirements")}
                if contract is not None and spec != contract:
                    raise ValueError("changed runtime requirements require a full build")
                contract = spec
                if any((src/name).read_bytes() != (directory/name).read_bytes() for name in CS):
                    raise RuntimeError("sources changed during conversion")
                return out, result["conversionMs"]

            yield build


if __name__ == "__main__":
    hashes = []
    with session() as build:
        for variant in "ABA":
            output, elapsed = build(INPUTS / "pair" / variant / MODULE)
            code = b"".join((output/name).read_bytes() for name in UNITS)
            hashes.append(sha256(code).hexdigest())
            print(json.dumps(dict(variant=variant, ms=elapsed, digest=hashes[-1])))
    if hashes[0] == hashes[1] or hashes[2] != hashes[0]:
        raise ValueError("A/B/A did not reproduce")

"""Build an Xbox 360 baseline from the private, routed Demo Disc Harness project."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from gameplay import BUILD, REPO, ROOT, TOOL, options, shared

SCENES = 'DemoDiscMainMenu;harness-code'


def baseline(project):
    base = shared.sweet_root()
    if project.resolve(strict=True).parent != base or json.loads(
            (project / 'prepared.json').read_bytes())['scenes'] != SCENES:
        raise ValueError('Expected a prepared project inside the Sweet Storage lease')
    work = project / 'A'
    game = work / 'game'
    settings = game / 'settings/platform.x360.json'
    data = json.loads(settings.read_bytes())
    symbols = 'additional-preprocessor-symbols'
    defaults = dict(option.split('=', 1) for option in options())
    data['codegen']['selectedOptionValues'][symbols] = defaults[symbols] + ';HELENGINE_RUNTIME_NO_PAINTING'
    settings.write_text(json.dumps(data, indent=2), encoding='utf-8')

    registry = base / 'registry'
    registry.mkdir(exist_ok=True)
    (base / 'gen').mkdir(exist_ok=True)
    builder = base / 'm/bin/helengine.x360.builder/debug/helengine.x360.builder.dll'
    version = json.loads((game / 'project.heproj').read_bytes())['requiredEngineVersion']
    platform = dict(engineVersion=version, platformId='x360', displayName='Xbox 360',
                    builderAssemblyPath=str(builder.resolve(strict=True)), playerSourceRootPath=str(REPO),
                    generatedCoreCppRootPath=str(base / 'gen'), pluginManifestPath='')
    (registry / 'platforms.json').write_text(json.dumps(dict(platforms=[platform])), encoding='utf-8')
    cli = base / 'cli'
    if not cli.exists():
        shutil.copytree(BUILD / 'helengine-ps1/ps1/cd/managed/bin/helengine.buildcli/debug', cli,
                        ignore=shutil.ignore_patterns('codegen'))
        shutil.copytree(TOOL.parent, cli / 'codegen')
    packages = str(Path.home() / '.nuget/packages')
    env = dict(shared.leased_environment(os.environ), HELENGINE_ENGINE_USER_SETTINGS_ROOT=str(registry),
               CustomAfterMicrosoftCommonTargets=str(Path(__file__).resolve().with_name('Xbox360Harness.targets')),
               HELENGINE_SOURCE_ROOT=str(ROOT / 'helengine'), HELENGINE_X360_REPOSITORY_ROOT=str(REPO),
               HEL_X360_SHADERC=str(BUILD / 'helengine-xbox/editor/runtimes/win-x64/native/shaderc_shared.dll'),
               HelEngineOmitPainting='true', HELENGINE_BUILD_WORKSPACE_ROOT=str(base / 'w'),
               HELENGINE_BUILD_CACHE_ROOT=str(base / 'c'), HELENGINE_BUILD_CONFIGURATION='Debug',
               HELENGINE_BUILD_PROFILE='debug', DOTNET_PROCESSOR_COUNT='2', UseArtifactsOutput='true',
               UseSharedCompilation='false', ArtifactsPath=str(base / 'a'), NuGetAudit='false',
               RestoreSources=packages, NUGET_PACKAGES=packages, PYTHONDONTWRITEBYTECODE='1',
               PATH=str(BUILD / 'helengine-xbox/tools/powershell') + os.pathsep + os.environ['PATH'])
    command = ['dotnet', cli / 'helengine.buildcli.dll', '--default-font-source', 'C:/Windows/Fonts/arial.ttf',
               '--project', game / 'project.heproj', '--scenes=' + SCENES, '--build', 'x360',
               '--build-profile', 'debug', '--output', base / 'output']
    with (base / 'build.log').open('wb') as log:
        # Roslyn's MSBuildWorkspace needs the restored graph to bind NativeOwnership
        # transitively in helengine.shader and helengine.input in a fresh artifacts root.
        for project_name in ('helengine.shader', 'helengine.input'):
            source = ROOT / 'helengine/engine' / project_name / (project_name + '.csproj')
            subprocess.run(['dotnet', 'restore', source, '--artifacts-path', base / 'a',
                            '-m:2', '--source', packages, '-p:HelEngineNativeRuntime=true'],
                           env=env, cwd=REPO, stdout=log, stderr=subprocess.STDOUT, check=True)
        subprocess.run(command, env=env, cwd=REPO, stdout=log, stderr=subprocess.STDOUT, check=True)


if __name__ == '__main__':
    baseline(Path(sys.argv[1]))

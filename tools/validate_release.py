"""Validate and optionally package an unpublished Workshop-layout candidate."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_languages
from release_manifest import checksums, compatibility_id, archive, validate_layout, validate_localizations, source_hashes

GAME_LANGUAGES = make_languages.LANGUAGES

ROOT = Path(__file__).resolve().parents[1]
WARBAND = ROOT.parent
MODULE = ROOT / "module_system"
MODULE_STEPS = (
    "process_init.py", "process_global_variables.py", "process_strings.py",
    "process_skills.py", "process_music.py", "process_animations.py",
    "process_meshes.py", "process_sounds.py", "process_skins.py",
    "process_map_icons.py", "process_factions.py", "process_items.py",
    "process_scenes.py", "process_troops.py", "process_particle_sys.py",
    "process_scene_props.py", "process_tableau_materials.py",
    "process_presentations.py", "process_party_tmps.py", "process_parties.py",
    "process_quests.py", "process_info_pages.py", "process_scripts.py",
    "process_mission_tmps.py", "process_game_menus.py",
    "process_simple_triggers.py", "process_dialogs.py",
    "process_global_variables_unused.py", "process_postfx.py",
)


def run_module_compiler(scratch, compiler, log_path):
    """Run all Warband Module System compiler steps cross-platform (no cmd.exe required)."""
    env = dict(os.environ, PYTHON27=compiler, PYTHONDONTWRITEBYTECODE="1")
    with log_path.open("wb") as log:
        for step in MODULE_STEPS:
            result = subprocess.run([compiler, step], cwd=scratch, env=env,
                                    stdout=log, stderr=subprocess.STDOUT)
            if result.returncode != 0:
                log.write(f"[COOP] HATA: {step} exited with {result.returncode}\n".encode("utf-8"))
                break
        else:
            log.write(b"\n[COOP] Full module build succeeded.\n")
    for pyc in scratch.glob("*.pyc"):
        pyc.unlink()


def python27():
    options = [os.environ.get("PYTHON27"),
               str(Path.home() / "AppData/Local/Programs/Python/Python27/python.exe"),
               shutil.which("python2")]
    for candidate in filter(None, options):
        if Path(candidate).is_file():
            result = subprocess.run([candidate, "--version"], capture_output=True, text=True)
            if (result.stdout + result.stderr).startswith("Python 2.7."):
                return candidate
    raise RuntimeError("Set PYTHON27 to the installed Python 2.7 executable.")


def run(args, **kwargs):
    print("+", subprocess.list2cmdline([str(arg) for arg in args]), flush=True)
    subprocess.run(args, check=True, **kwargs)


def python_test(name, *args):
    run([sys.executable, "-B", ROOT / "tools" / name, *args], cwd=ROOT)


def go_validation(stage=None):
    source = ROOT / "golauncher"
    env = dict(os.environ, GOTOOLCHAIN="local", GOPROXY="off", GOSUMDB="off")
    run(["go", "test", "-vet=off", "./..."], env=env, cwd=source)
    run(["go", "vet", "-unsafeptr=false", "./..."], env=env, cwd=source)
    if stage:
        run(["go", "build", "-trimpath", "-ldflags=-H=windowsgui",
             "-o", stage / "CoopCampaignLauncher.exe", "."], env=env, cwd=source)




def build(stage, compiler, prepare=None, variable_seed=None):
    scratch = stage / "module_system"
    output = stage / "module"
    scratch.mkdir()
    output.mkdir()
    for file in MODULE.iterdir():
        if file.is_file() and file.suffix in (".bat", ".py", ".txt"):
            shutil.copyfile(file, scratch / file.name)
    # Maintain the global-variable indexes of the actual upgrade target.
    seed = variable_seed or (WARBAND / "Modules/CoopCampaign/variables.txt")
    if not seed.is_file():
        seed = MODULE / "variables.txt"
    if seed.is_file():
        shutil.copyfile(seed, scratch / "variables.txt")
    seed_contents = (scratch / "variables.txt").read_bytes()
    (scratch / "module_info.py").write_text(
        'export_dir = "%s/"\n' % output.as_posix(), encoding="ascii")
    if prepare:
        prepare(scratch)
    log = stage / "module-build.log"
    run_module_compiler(scratch, compiler, log)
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    errors = [line for line in lines if re.match(r"^(?:error|traceback)", line, re.I)]
    if errors or "[COOP] Full module build succeeded." not in lines:
        raise RuntimeError(f"Module build errors in {log}: {errors[:10]}")
    warnings = Counter(line for line in lines if line.startswith("WARNING:"))
    print(f"Module build complete: {sum(warnings.values())} warnings. See {log}")
    old_vars = seed_contents.splitlines()
    new_vars = (output / "variables.txt").read_bytes().splitlines()
    if new_vars[:len(old_vars)] != old_vars:
        raise RuntimeError("Existing variable indexes changed.")
    for name in ("ID_parties.py", "ID_troops.py", "ID_factions.py"):
        before = (MODULE / name).read_text(encoding="utf-8").splitlines()
        after = (scratch / name).read_text(encoding="utf-8").splitlines()
        if before != after:
            raise RuntimeError(f"Check changed entity IDs in {scratch / name}")
    shutil.copytree(ROOT / "module_files", output, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("*.yedek_*", "*.bak", "__pycache__"))
    native = WARBAND / "Modules/Native"
    if not (native / "map.txt").is_file():
        native = next((d / "Modules/Native" for d in Path(__file__).resolve().parents if (d / "Modules/Native/map.txt").is_file()), native)
    if (native / "map.txt").is_file():
        shutil.copyfile(native / "map.txt", output / "map.txt")
    elif os.environ.get("ALLOW_MISSING_NATIVE_MAP") != "1":
        raise RuntimeError("Modules/Native/map.txt not found (set ALLOW_MISSING_NATIVE_MAP=1 for clean CI builds).")
    return output, hashlib.sha256(seed_contents).hexdigest()




def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fast", "lua", "go", "network", "performance", "compile",
                                         "runtime", "recovery", "all"), nargs="?", default="fast")
    parser.add_argument("--module-dir", type=Path, help="existing manifested build input for runtime or performance")
    parser.add_argument("--rounds", type=int, choices=range(1, 21), default=3)
    parser.add_argument("--with-runtime", action="store_true", help="run the isolated WSE2 smoke after packaging with all")
    args = parser.parse_args()
    if args.mode == "lua":
        python_test("test_coop_ipc_features.py")
        python_test("test_coop_ipc_slots.py")
        return
    if args.mode == "go":
        go_validation()
        return
    if args.mode == "network":
        env = dict(os.environ, GOTOOLCHAIN="local", GOPROXY="off", GOSUMDB="off")
        run(["go", "test", "-count=1", "-vet=off", "-v", "-run", "TestTunnelSyntheticNetwork$"],
            env=env, cwd=ROOT / "golauncher")
        return
    if args.mode == "recovery":
        python_test("test_coop_native_recovery.py")
        return
    if args.mode in ("runtime", "performance"):
        if not args.module_dir:
            parser.error(f"{args.mode} requires --module-dir pointing to a manifested module")
        if args.mode == "runtime":
            python_test("run_coop_runtime.py", str(args.module_dir), "--rounds", str(args.rounds))
        else:
            python_test("measure_wse_workers.py", str(args.module_dir))
        return
    compiler = python27()
    run([compiler, "-B", ROOT / "tools/test_coop_phase_ab.py"], cwd=ROOT)
    python_test("test_coop_ipc_features.py")
    python_test("test_coop_ipc_slots.py")
    if args.mode == "fast":
        go_validation()
        return
    stage = ROOT / "build" / ("release-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    stage.mkdir(parents=True)
    print(f"Staging at {stage}", flush=True)
    inputs = source_hashes()
    output, seed_hash = build(stage, compiler)
    python_test("run_coop_tests.py", "--module-dir", str(output))
    go_validation(output)
    if inputs != source_hashes():
        raise RuntimeError("Source changed during validation; build another candidate.")
    if args.mode == "all":
        archive(output, stage, inputs, seed_hash)
        if args.with_runtime:
            python_test("run_coop_runtime.py", str(output), "--rounds", str(args.rounds))
    print("Live multiplayer and legacy save acceptance are separate release gates.")


if __name__ == "__main__":
    main()

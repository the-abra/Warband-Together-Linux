"""Build and package a manual test without bundling installed game assets."""
import argparse
import hashlib
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path

from test_coop_native_economy import verify_indexes
from validate_release import ROOT, MODULE, build, go_validation, python27, python_test, run, source_hashes, validate_layout, compatibility_id


COMPILED = """
actions conversation dialog_states factions game_variables info_pages item_kinds1
map_icons menus meshes mission_templates music particle_systems parties party_templates
postfx presentations quests quick_strings scene_props scenes scripts simple_triggers
skills skins sounds strings tableau_materials triggers troops variables
""".split()
PROJECT = """
CoopCampaignLauncher.exe module.ini module_config.ini client/rgl_config.ini
languages/tr/game_menus.csv languages/tr/quick_strings.csv languages/tr/strings.csv
languages/cns/z_coop.csv languages/ru/z_coop.csv languages/de/z_coop.csv languages/pl/z_coop.csv languages/fr/z_coop.csv languages/es/z_coop.csv lua/main.lua lua/coop/config_generated.lua lua/coop/battle_ipc.lua lua/coop/ipc_db.lua lua/coop/ipc_campaign.lua lua/coop/ipc_battle.lua lua/coop/ipc_social.lua lua/coop/ipc_control.lua lua/coop/bridge.lua lua/coop/chess.lua lua/coop/text.lua lua/coop/text_parse.lua
server/campaign.txt server/server_config.ini server/battle_0.txt server/battle_1.txt
server/battle_config_0.ini server/battle_config_1.ini server/migrations/001_v17_fsm_txlog.sql
""".split()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path,
                        default=ROOT / "build/release-20261216-190310-659124/module",
                        help="Use this staged module for the save variable seed and ID checks.")
    parser.add_argument("--package-name", help="Optional Yayin-style folder and ZIP name, without .zip")
    parser.add_argument("--readme", type=Path, help="Guide for a Yayin-style private ZIP")
    args = parser.parse_args()
    if args.package_name and (not re.fullmatch(r"[A-Za-z0-9_-]+", args.package_name) or not args.readme or not args.readme.is_file()):
        parser.error("A safe name and existing --readme are required.")
    stage = ROOT / "build" / ("private-test-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    stage.mkdir(parents=True)
    print(f"Private test staging: {stage}", flush=True)
    compiler = python27()
    run([compiler, "-B", ROOT / "tools/test_coop_phase_ab.py"], cwd=ROOT)
    python_test("test_coop_ipc_features.py")
    python_test("test_coop_ipc_slots.py")
    if args.package_name:
        python_test("test_connection_metrics.py")
    inputs = source_hashes()
    output, seed = build(stage, compiler, variable_seed=args.baseline / "variables.txt")
    verify_indexes(output, args.baseline)
    for old_id in sorted((args.baseline.parent / "module_system").glob("ID_*.py")):
        old = [line for line in old_id.read_bytes().splitlines() if line.strip()]
        new = [line for line in (stage / "module_system" / old_id.name).read_bytes().splitlines() if line.strip()]
        if new[:len(old)] != old:
            raise RuntimeError(f"Existing indexes changed in {old_id.name}.")
    python_test("run_coop_tests.py", "--module-dir", output)
    go_validation(output)
    protocol = re.search(r"(?m)^coop_protocol_version\s*=\s*(\d+)",
                         (MODULE / "module_coop_constants.py").read_text(encoding="utf-8"))[1]
    for filename, label in (("steam.go", "versionTag"), ("main.go", "appVersion")):
        if not re.search(rf'{label}\s*=\s*"v{protocol}"',
                         (ROOT / "golauncher" / filename).read_text(encoding="utf-8")):
            raise RuntimeError(f"Protocol mismatch in {filename}")
    names = PROJECT + [name + ".txt" for name in COMPILED]
    files = {name: digest(output / name) for name in [*names, "map.txt"]}
    validate_layout(output, files)
    manifest = {"protocol": int(protocol), "source_sha256": inputs,
                "variable_seed_sha256": seed, "files": files, "compatibility_id": compatibility_id(files),
                "local_game_files": {"map.txt": "Modules/Native/map.txt"}}
    (output / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    python_test("run_coop_runtime.py", output, "--rounds", "1")
    if args.package_name == "WarbandTogether-Yayin4b-Test":
        worker_logs = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                                for p in stage.glob("runtime-*/WSE/*/coop_metrics_worker_*.log"))
        for marker in ("[COOP-LINK] stage=133", "[COOP-PERF] stage=6", "[COOP-PERF] stage=19"):
            if marker not in worker_logs:
                raise RuntimeError(f"Isolated WSE2 worker did not emit {marker}")
    if inputs != source_hashes():
        raise RuntimeError("Source changed during validation.")

    target = stage / (args.package_name + ".zip" if args.package_name else f"WarbandTogether-Private-Test-v{protocol}.zip")
    if args.package_name:
        contents = {f"{args.package_name}/{name}": output / name for name in [*names, "build-manifest.json"]}
        contents[f"{args.package_name}/BENI-OKU.txt"] = args.readme
    else:
        contents = {f"Modules/CoopCampaign/{name}": output / name for name in [*names, "build-manifest.json"]}
        guide = ROOT / f"docs/PRIVATE_TEST_V{protocol}.md"
        contents["START-HERE.md"] = guide if guide.is_file() else ROOT / "docs/PRIVATE_MULTIPLAYER_TEST.md"
        contents["Install-Private-Test.ps1"] = ROOT / "tools/install_private_test.ps1"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
        for name, path in sorted(contents.items()):
            package.write(path, name)
    with zipfile.ZipFile(target) as package:
        if sorted(package.namelist()) != sorted(contents) or package.testzip():
            raise RuntimeError("Invalid private ZIP.")
        for name, path in contents.items():
            if hashlib.sha256(package.read(name)).hexdigest() != digest(path):
                raise RuntimeError(f"ZIP entry differs from staged file: {name}")
        prefix = args.package_name or "Modules/CoopCampaign"
        zipped_manifest = json.loads(package.read(f"{prefix}/build-manifest.json"))
        if zipped_manifest != manifest:
            raise RuntimeError("ZIP manifest differs from validated manifest.")
        for name, expected in manifest["files"].items():
            if name == "map.txt":
                if digest(output / name) != expected or f"{prefix}/{name}" in package.namelist():
                    raise RuntimeError("Incorrect local Native map entry.")
            elif hashlib.sha256(package.read(f"{prefix}/{name}")).hexdigest() != expected:
                raise RuntimeError(f"ZIP manifest mismatch: {name}")
    (stage / "SHA256SUMS.txt").write_text(f"{digest(target)}  {target.name}\n", encoding="ascii")
    print(f"Verified private test ZIP: {target}", flush=True)


if __name__ == "__main__":
    main()

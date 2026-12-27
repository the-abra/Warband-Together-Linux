"""Stage an experimental Workshop beta. This command has no publishing step."""
import argparse
import hashlib
import json
import re
import zipfile
from datetime import datetime

from build_private_test import COMPILED, PROJECT, digest
from test_coop_native_economy import verify_indexes
from validate_release import ROOT, MODULE, build, go_validation, python27, python_test, run, source_hashes, validate_layout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", action="store_true", help="build a local multiplayer test ZIP")
    private = parser.parse_args().private
    baseline = ROOT / "build/experimental-workshop-20261217-010839-319785/module"
    prefix = "private-test-" if private else "experimental-workshop-"
    stage = ROOT / "build" / (prefix + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    stage.mkdir(parents=True)
    print(f"Workshop beta staging: {stage}", flush=True)
    compiler = python27()
    run([compiler, "-B", ROOT / "tools/test_coop_phase_ab.py"], cwd=ROOT)
    python_test("test_coop_ipc_features.py")
    python_test("test_coop_ipc_slots.py")
    inputs = source_hashes()
    output, seed = build(stage, compiler, variable_seed=baseline / "variables.txt")
    verify_indexes(output, baseline)
    python_test("run_coop_tests.py", "--module-dir", output)
    go_validation(output)
    protocol = re.search(r"(?m)^coop_protocol_version\s*=\s*(\d+)",
                         (MODULE / "module_coop_constants.py").read_text(encoding="utf-8"))[1]
    for filename, symbol in (("steam.go", "versionTag"), ("main.go", "appVersion")):
        if not re.search(rf'{symbol}\s*=\s*"v{protocol}"',
                         (ROOT / "golauncher" / filename).read_text(encoding="utf-8")):
            raise RuntimeError(f"Protocol mismatch in {filename}")
    names = PROJECT + [name + ".txt" for name in COMPILED]
    files = {name: digest(output / name) for name in [*names, "map.txt"]}
    validate_layout(output, files)
    manifest = {"protocol": int(protocol), "source_sha256": inputs,
                "variable_seed_sha256": seed, "files": files,
                "local_game_files": {"map.txt": "Modules/Native/map.txt"}}
    (output / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    python_test("run_coop_runtime.py", output, "--rounds", "1")
    if source_hashes() != inputs:
        raise RuntimeError("Source changed during validation.")

    entries = {name: output / name for name in [*names, "build-manifest.json"]}
    guide = "PRIVATE_TEST_V23.md" if private else "EXPERIMENTAL_PUBLIC_BETA.md"
    entries["START-HERE.md"] = ROOT / "docs" / guide
    label = "Private-Test" if private else "Experimental-Workshop"
    target = stage / f"WarbandTogether-{label}-v{protocol}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
        for name, path in sorted(entries.items()):
            package.write(path, name)
    with zipfile.ZipFile(target) as package:
        if sorted(package.namelist()) != sorted(entries) or package.testzip():
            raise RuntimeError("Invalid Workshop ZIP entries.")
        for name, path in entries.items():
            if hashlib.sha256(package.read(name)).hexdigest() != digest(path):
                raise RuntimeError(f"ZIP entry differs from staged file: {name}")
    (stage / "SHA256SUMS.txt").write_text(f"{digest(target)}  {target.name}\n", encoding="ascii")
    if not private:
        (stage / "workshop-target.json").write_text(json.dumps({
            "appid": 48700, "publishedfileid": "3856770358", "mode": "content-only-after-approval",
            "archive": target.name, "sha256": digest(target), "live_multiplayer": "pending",
        }, indent=2) + "\n", encoding="utf-8")
    print(f"Verified local ZIP: {target}", flush=True)


if __name__ == "__main__":
    main()

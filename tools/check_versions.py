#!/usr/bin/env python3
"""Verify config/version.json matches all protocol, build, and save version constants."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def extract_single(path: Path, pattern: str, label: str) -> str:
    text = path.read_text(encoding="utf-8")
    matches = re.findall(pattern, text, flags=re.MULTILINE)
    if len(matches) != 1:
        raise ValueError(f"{label} in {path.relative_to(ROOT)}: expected 1 match, got {len(matches)}")
    return matches[0]


def main() -> int:
    version_file = ROOT / "config/version.json"
    if not version_file.is_file():
        print("FAIL: config/version.json is missing", file=sys.stderr)
        return 1

    meta = json.loads(version_file.read_text(encoding="utf-8"))
    protocol = int(meta["protocol"])
    build = str(meta["build"])
    save_version = int(meta["save_version"])

    expected_prefix = f"v{protocol}"
    errors: list[str] = []

    if not re.fullmatch(rf"{re.escape(expected_prefix)}(?:\.\d+)?(?:-(?:rc|beta|alpha)\d+)?", build):
        errors.append(f"config/version.json build '{build}' must start with '{expected_prefix}' (e.g. v62, v62.1, v62-rc1)")

    checks = [
        (
            ROOT / "module_system/module_coop_constants.py",
            r"^coop_protocol_version\s*=\s*(\d+)\s*$",
            str(protocol),
            "coop_protocol_version",
        ),
        (
            ROOT / "golauncher/main.go",
            r'^const appVersion = "([^"]+)"\s*$',
            expected_prefix,
            "appVersion",
        ),
        (
            ROOT / "golauncher/main.go",
            r'^const buildName = "([^"]+)"\s*$',
            build,
            "buildName",
        ),
        (
            ROOT / "golauncher/steam.go",
            r'^\s*versionTag\s*=\s*"([^"]+)"\s*$',
            expected_prefix,
            "versionTag",
        ),
        (
            ROOT / "golauncher/files_core.go",
            r"^const campaignSaveVersion = (\d+)\s*$",
            str(save_version),
            "campaignSaveVersion",
        ),
        (
            ROOT / "module_files/module.ini",
            r"^[ \t]*module_version[ \t]*=[ \t]*(\d+)[ \t]*(?:#[^\n]*)?$",
            str(save_version),
            "module_version",
        ),
        (
            ROOT / "module_files/module.ini",
            r"^[ \t]*compatible_savegame_module_version[ \t]*=[ \t]*(\d+)[ \t]*(?:#[^\n]*)?$",
            str(save_version),
            "compatible_savegame_module_version",
        ),
    ]

    for path, pattern, expected, label in checks:
        try:
            actual = extract_single(path, pattern, label)
            if actual != expected:
                errors.append(f"{label} ({path.relative_to(ROOT)}): got '{actual}', expected '{expected}'")
        except ValueError as exc:
            errors.append(str(exc))

    if errors:
        print("FAIL: Version mismatch detected:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"OK: config/version.json consistent (protocol={protocol}, build={build}, save_version={save_version})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

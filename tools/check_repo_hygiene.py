#!/usr/bin/env python3
"""Repository hygiene, security, Lua sandbox, and localization parity checks."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_SUFFIXES = {
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".sav",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".db-wal",
    ".db-shm",
    ".log",
    ".bak",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}

FORBIDDEN_NAMES = {"map.txt", ".env", "launcher_settings.json"}

FORBIDDEN_LUA_RE = re.compile(
    r"\b(os\.execute|io\.popen|os\.getenv)\b|require\s*\(\s*[\"']ffi[\"']\s*\)"
)

PLACEHOLDER_RE = re.compile(r"\{[^{}]+\}")


def tracked_files(staged_only: bool) -> list[str]:
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged_only else ["git", "ls-files"]
    out = subprocess.check_output(cmd, cwd=ROOT, text=True, encoding="utf-8")
    return [line.strip() for line in out.splitlines() if line.strip()]


def strip_lua_comments(src: str) -> str:
    # Remove block comments --[[ ... ]] then single-line comments -- ...
    src = re.sub(r"--\[\[.*?\]\]", "", src, flags=re.DOTALL)
    src = re.sub(r"--[^\n]*", "", src)
    return src


def check_files(paths: list[str]) -> list[str]:
    errors: list[str] = []
    for rel in paths:
        path = ROOT / rel
        if not path.is_file():
            continue
        p = Path(rel)
        lower_name = p.name.lower()

        if p.suffix.lower() in FORBIDDEN_SUFFIXES:
            errors.append(f"forbidden binary/state/secret file extension: {rel}")
        if lower_name in FORBIDDEN_NAMES or ".yedek_" in lower_name or lower_name.startswith("launcher_settings"):
            errors.append(f"forbidden file name in git: {rel}")

        if rel.startswith("module_files/server/") and p.suffix == ".txt":
            for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                parts = line.split()
                if parts and parts[0] in {"set_pass", "set_pass_admin", "set_server_password"}:
                    if parts[1:] not in ([], ["DEGISTIR"]):
                        errors.append(f"{rel}:{lineno}: non-placeholder credential in server template")

        if rel.startswith("module_files/lua/") and p.suffix == ".lua":
            cleaned = strip_lua_comments(path.read_text(encoding="utf-8", errors="replace"))
            for match in FORBIDDEN_LUA_RE.finditer(cleaned):
                errors.append(f"{rel}: forbidden Lua sandbox call '{match.group(0)}'")

        if rel.startswith("module_system/") and p.suffix == ".py" and "FRAME-PROBE" in path.read_text(encoding="utf-8", errors="replace"):
            errors.append(f"{rel}: test-only FRAME-PROBE instrumentation must not be committed")

        if p.suffix == ".json":
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}: invalid JSON: {exc}")

    return errors


def check_launcher_locales() -> list[str]:
    locales_path = ROOT / "golauncher/ui/strings.json"
    if not locales_path.is_file():
        return ["missing golauncher/ui/strings.json"]
    locales = json.loads(locales_path.read_text(encoding="utf-8"))
    english = locales["en"]
    errors: list[str] = []
    for lang, entries in locales.items():
        if set(entries.keys()) != set(english.keys()):
            missing = sorted(set(english.keys()) - set(entries.keys()))
            extra = sorted(set(entries.keys()) - set(english.keys()))
            errors.append(f"strings.json [{lang}]: keys mismatch (missing={missing[:5]}, extra={extra[:5]})")
            continue
        for key, text in entries.items():
            if sorted(PLACEHOLDER_RE.findall(text)) != sorted(PLACEHOLDER_RE.findall(english[key])):
                errors.append(f"strings.json [{lang}].{key}: placeholder mismatch")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="check only staged files (pre-commit)")
    args = parser.parse_args()

    files = tracked_files(args.staged)
    errors = check_files(files)
    if not args.staged or "golauncher/ui/strings.json" in files:
        errors.extend(check_launcher_locales())

    if errors:
        print("FAIL: Repository hygiene check failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"OK: Repository hygiene check passed ({len(files)} files checked)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

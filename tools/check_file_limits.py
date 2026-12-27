#!/usr/bin/env python3
"""Enforce AIDD file size limits (total raw lines, including blanks/comments/tests).

Limits:
  - Soft limit: 250 lines (WARN)
  - Hard limit: 400 lines (FAIL)

Legacy Phase B files (Python 2.7 Module System + test_coop_phase_ab.py) are tracked
in config/legacy_limits_phase_b.json as a strict ratchet (may shrink, never grow).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOFT_LIMIT = 250
HARD_LIMIT = 400
CODE_SUFFIXES = {".go", ".lua", ".py", ".sh"}
SCAN_PREFIXES = ("golauncher/", "module_files/lua/", "tools/", "deploy/", ".githooks/")
PHASE_B_FILE = ROOT / "config/legacy_limits_phase_b.json"


def list_files(staged_only: bool) -> list[str]:
    if staged_only:
        cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
        return [l.strip() for l in subprocess.check_output(cmd, cwd=ROOT, text=True).splitlines() if l.strip()]
    out = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True)
    others = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, text=True)
    return sorted({l.strip() for l in (out + "\n" + others).splitlines() if l.strip()})


def should_check(rel: str) -> bool:
    p = Path(rel)
    if p.suffix not in CODE_SUFFIXES and not rel.startswith(".githooks/"):
        return False
    if rel.startswith("module_system/module_coop_"):
        return True
    return rel.startswith(SCAN_PREFIXES)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="check only staged files")
    parser.add_argument("--strict-soft", action="store_true", help="fail on soft limit warnings too")
    args = parser.parse_args()

    ratchet: dict[str, int] = {}
    if PHASE_B_FILE.is_file():
        ratchet = json.loads(PHASE_B_FILE.read_text(encoding="utf-8")).get("limits", {})

    hard_errors: list[str] = []
    soft_warnings: list[str] = []
    ratchet_updates: list[str] = []

    for rel in list_files(args.staged):
        if not should_check(rel):
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        lines = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
        if rel in ratchet:
            cap = ratchet[rel]
            if lines > cap:
                hard_errors.append(f"{rel}: {lines} lines exceeds Phase B ratchet cap {cap}")
            elif lines < cap:
                ratchet_updates.append(f"{rel}: shrunk {cap} -> {lines} (lower cap in legacy_limits_phase_b.json)")
            continue
        if lines > HARD_LIMIT:
            hard_errors.append(f"{rel}: {lines} lines > HARD limit {HARD_LIMIT}")
        elif lines > SOFT_LIMIT:
            soft_warnings.append(f"{rel}: {lines} lines > SOFT limit {SOFT_LIMIT}")

    for msg in soft_warnings:
        print(f"WARN: {msg}")
    for msg in ratchet_updates:
        print(f"INFO: {msg}")

    if hard_errors or (args.strict_soft and soft_warnings):
        print("FAIL: File size limit check failed:", file=sys.stderr)
        for msg in hard_errors:
            print(f"  - {msg}", file=sys.stderr)
        return 1

    print(
        f"OK: File size limits passed (hard={HARD_LIMIT}, soft={SOFT_LIMIT}, "
        f"warnings={len(soft_warnings)}, ratchet_tracked={len(ratchet)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

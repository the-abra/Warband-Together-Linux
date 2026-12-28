#!/usr/bin/env python3
"""Validate Diplomacy 4.litdum Reloaded! pack integrity, Py2.7 syntax, and SSOT parity."""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MS_DIR = ROOT / "module_system"
CONFIG_PATH = ROOT / "config/litdum_pack.json"
LITDUM_PY_FILES = (
    MS_DIR / "module_coop_litdum_items.py",
    MS_DIR / "module_coop_litdum_troops.py",
    MS_DIR / "module_coop_litdum_staff.py",
)


def check_py27_syntax(path: Path) -> list[str]:
    """Check Python 3 AST and reject constructs unsupported in Python 2.7."""
    src = path.read_text(encoding="utf-8")
    errors: list[str] = []
    try:
        tree = ast.parse(src, filename=str(path))
    except SyntaxError as exc:
        return [f"{path.relative_to(ROOT)}: syntax error: {exc}"]
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: f-string forbidden in Python 2.7")
        elif isinstance(node, ast.AnnAssign):
            errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: variable type annotation forbidden in Python 2.7")
        elif isinstance(node, ast.FunctionDef) and (node.returns or any(a.annotation for a in node.args.args)):
            errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: function annotation forbidden in Python 2.7")
        elif isinstance(node, (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith, ast.Nonlocal)):
            errors.append(f"{path.relative_to(ROOT)}:{node.lineno}: Python 3-only syntax {type(node).__name__}")
    return errors


def check_variables_append_only() -> list[str]:
    """Ensure module_system/variables.txt only appended entries relative to origin/main."""
    try:
        base = subprocess.check_output(
            ["git", "show", "origin/main:module_system/variables.txt"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).splitlines()
    except subprocess.CalledProcessError:
        return []
    current = (MS_DIR / "variables.txt").read_text(encoding="utf-8").splitlines()
    if len(current) < len(base):
        return [f"variables.txt shrank: {len(base)} -> {len(current)}"]
    for idx, line in enumerate(base):
        if current[idx] != line:
            return [f"variables.txt shifted at line {idx + 1}: {line!r} != {current[idx]!r}"]
    return []


def load_ids(path: Path, prefix: str) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return {m.group(1) for m in re.finditer(rf"^({prefix}[A-Za-z0-9_]+)\s*=", text, re.M)}


def check_items_and_troops() -> list[str]:
    errors: list[str] = []
    native_items = load_ids(MS_DIR / "ID_items.py", "itm_")
    native_troops = load_ids(MS_DIR / "ID_troops.py", "trp_")

    items_src = (MS_DIR / "module_coop_litdum_items.py").read_text(encoding="utf-8")
    ns_items: dict = {}
    exec(compile(items_src, "module_coop_litdum_items.py", "exec"), ns_items)
    litdum_items = ns_items["litdum_items"]
    custom_item_ids: set[str] = set()
    for entry in litdum_items:
        iid = f"itm_{entry[0]}"
        if iid in native_items:
            errors.append(f"item collision with ID_items.py: {iid}")
        if iid in custom_item_ids:
            errors.append(f"duplicate litdum item: {iid}")
        if len(entry) not in (8, 10):
            errors.append(f"invalid item tuple arity ({len(entry)}) for {iid}")
        custom_item_ids.add(iid)

    all_items = native_items | custom_item_ids
    troops_src = (MS_DIR / "module_coop_litdum_troops.py").read_text(encoding="utf-8")
    # Extract troop IDs, equipment refs, and upgrade edges safely without importing ID_items.
    troop_ids = re.findall(r'^\s*\["(litdum_[a-z0-9_]+)",', troops_src, re.M)
    for tid in troop_ids:
        if f"trp_{tid}" in native_troops:
            errors.append(f"troop collision with ID_troops.py: trp_{tid}")
    if len(troop_ids) != len(set(troop_ids)):
        errors.append("duplicate troop ID in module_coop_litdum_troops.py")

    for ref in re.findall(r"\bitm_[A-Za-z0-9_]+\b", troops_src):
        if ref not in all_items:
            errors.append(f"troop references unknown item: {ref}")

    edges: dict[str, list[str]] = {}
    for src, d1, d2 in re.findall(r'upgrade2\(target_troops,\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]+)"\)', troops_src):
        edges.setdefault(src, []).extend([d1, d2])
    for src, dst in re.findall(r'upgrade\(target_troops,\s*"([^"]+)",\s*"([^"]+)"\)', troops_src):
        edges.setdefault(src, []).append(dst)

    # Check reachability from litdum_camp_follower and detect cycles.
    visited: set[str] = set()
    stack: set[str] = set()

    def dfs(node: str) -> None:
        if node in stack:
            errors.append(f"upgrade cycle detected involving {node}")
            return
        if node in visited:
            return
        stack.add(node)
        for nxt in edges.get(node, []):
            if nxt not in troop_ids:
                errors.append(f"upgrade target missing: {node} -> {nxt}")
            dfs(nxt)
        stack.remove(node)
        visited.add(node)

    dfs("litdum_camp_follower")
    for elite in ("litdum_camp_valkyrie", "litdum_camp_shadowkiller", "litdum_camp_warmaiden"):
        if elite not in visited:
            errors.append(f"elite troop unreachable from litdum_camp_follower: {elite}")
    return errors


def check_staff_and_economy() -> list[str]:
    errors: list[str] = []
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["staffEconomy"]
    staff_src = (MS_DIR / "module_coop_litdum_staff.py").read_text(encoding="utf-8")

    mapping = {
        "LITDUM_MAX_TREASURY": cfg["maxTreasuryGold"],
        "LITDUM_MAX_TRANSFER": cfg["maxTransferGold"],
        "LITDUM_APPOINT_COST": cfg["appointCost"],
        "LITDUM_TRAIN_COST": cfg["trainBatchCost"],
        "LITDUM_TRAIN_BATCH": cfg["trainBatchSize"],
        "LITDUM_ELITE_COST": cfg["eliteRecruitCost"],
        "LITDUM_PATROL_COST": cfg["patrolCost"],
        "LITDUM_MAX_PATROLS": cfg["maxActivePatrols"],
        "LITDUM_ENVOY_COST": cfg["envoyGiftCost"],
        "LITDUM_ENVOY_GAIN": cfg["envoyRelationGain"],
        "LITDUM_ENVOY_COOLDOWN": cfg["envoyCooldownHours"],
        "LITDUM_TAX_LOW": cfg["taxRates"]["low"],
        "LITDUM_TAX_NORMAL": cfg["taxRates"]["normal"],
        "LITDUM_TAX_HIGH": cfg["taxRates"]["high"],
    }
    for const_name, expected in mapping.items():
        m = re.search(rf"^{const_name}\s*=\s*(\d+)", staff_src, re.M)
        if not m or int(m.group(1)) != int(expected):
            errors.append(f"economy mismatch {const_name}: expected {expected}")

    strings_block = staff_src.split("coop_litdum_strings = [", 1)[1].split("]", 1)[0]
    defined_strs = {f"str_{s}" for s in re.findall(r'^\s*\("(litdum_[a-z0-9_]+)",', strings_block, re.M)}
    used_strs = set(re.findall(r'"(str_litdum_[a-z0-9_]+)"', staff_src))
    for s in sorted(used_strs - defined_strs):
        errors.append(f"undefined string referenced in staff module: {s}")

    tr_csv = (ROOT / "module_files/languages/tr/strings.csv").read_text(encoding="utf-8")
    tr_defined = {m.group(1) for m in re.finditer(r"^(str_litdum_[a-z0-9_]+)\|", tr_csv, re.M)}
    for s in sorted(defined_strs - tr_defined):
        errors.append(f"missing Turkish translation in strings.csv: {s}")
    return errors


def main() -> int:
    errors: list[str] = []
    for path in LITDUM_PY_FILES:
        if not path.is_file():
            errors.append(f"missing file: {path.relative_to(ROOT)}")
            continue
        errors.extend(check_py27_syntax(path))
    errors.extend(check_variables_append_only())
    errors.extend(check_items_and_troops())
    errors.extend(check_staff_and_economy())
    if errors:
        print("FAIL: Litdum pack check failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("OK: Litdum pack checks passed (Py2.7 AST, append-only vars, IDs, upgrade tree, economy SSOT, TR strings)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

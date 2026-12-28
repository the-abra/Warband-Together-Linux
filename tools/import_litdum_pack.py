#!/usr/bin/env python3
"""Extract selected Diplomacy 4.litdum Reloaded! items, troops, and BRF/DDS closure.

Never commits third-party binaries: copies assets strictly to an ignored local
output folder (default: dist/litdum-pack/) and emits a SHA-256 manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from litdum_parser import (
    LitdumItem,
    LitdumTroop,
    brf_contains_names,
    extract_dds_references,
    parse_item_kinds,
    parse_module_resources,
    parse_troops,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config/litdum_pack.json"
ID_ITEMS_PATH = ROOT / "module_system/ID_items.py"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_native_item_ids() -> set[str]:
    text = ID_ITEMS_PATH.read_text(encoding="utf-8")
    return {m.group(1).lower() for m in re.finditer(r"^(itm_[A-Za-z0-9_]+)\s*=", text, re.M)}


def resolve_pack(source: Path, cfg: dict) -> tuple[list[LitdumTroop], list[LitdumItem], list[Path], list[Path]]:
    items = parse_item_kinds(source / "item_kinds1.txt")
    troops = parse_troops(source / "troops.txt")
    items_by_id = {it.item_id: it for it in items}
    troops_by_id = {tr.troop_id: tr for tr in troops}
    native_ids = load_native_item_ids()

    selected_troops: list[LitdumTroop] = []
    missing_troops: list[str] = []
    for tid in cfg["targetTroops"]:
        tr = troops_by_id.get(tid)
        if tr is None:
            missing_troops.append(tid)
        else:
            selected_troops.append(tr)
    if missing_troops:
        raise ValueError(f"Missing target troops in Litdum source: {missing_troops}")

    needed_item_ids: set[str] = set(cfg.get("extraItems", []))
    for tr in selected_troops:
        for idx in tr.item_indices:
            if 0 <= idx < len(items):
                needed_item_ids.add(items[idx].item_id)

    custom_items: list[LitdumItem] = []
    for iid in sorted(needed_item_ids):
        if iid.lower() in native_ids:
            continue
        it = items_by_id.get(iid)
        if it is not None:
            custom_items.append(it)

    mesh_names = {mesh for it in custom_items for mesh, _ in it.meshes if mesh}
    resources = parse_module_resources(source / "module.ini")
    resource_dir = source / "Resource"
    brf_files: list[Path] = []
    seen_brf: set[str] = set()
    # Always include shared material definition BRFs referenced by Litdum items.
    for res_name in resources:
        brf = resource_dir / f"{res_name}.brf"
        if not brf.is_file():
            continue
        if res_name == "apex_materials" or res_name == "litdum0" or brf_contains_names(brf, mesh_names):
            if brf.name not in seen_brf:
                brf_files.append(brf)
                seen_brf.add(brf.name)

    tex_dir = source / "Textures"
    tex_map = {p.name.lower(): p.name for p in tex_dir.iterdir() if p.is_file() and p.suffix.lower() == ".dds"}
    dds_names: set[str] = set()
    for brf in brf_files:
        dds_names.update(extract_dds_references(brf, tex_map))
    dds_files = [tex_dir / name for name in sorted(dds_names)]
    return selected_troops, custom_items, brf_files, dds_files


def copy_assets(brf_files: list[Path], dds_files: list[Path], out_dir: Path) -> dict[str, str]:
    res_out = out_dir / "Resource"
    tex_out = out_dir / "Textures"
    res_out.mkdir(parents=True, exist_ok=True)
    tex_out.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for src, dst_dir, prefix in (
        *[(p, res_out, "Resource") for p in brf_files],
        *[(p, tex_out, "Textures") for p in dds_files],
    ):
        dst = dst_dir / src.name
        if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dst)
        hashes[f"{prefix}/{src.name}"] = sha256_file(dst)
    return hashes


def write_summary_manifest(
    out_dir: Path,
    cfg: dict,
    troops: list[LitdumTroop],
    items: list[LitdumItem],
    brf_files: list[Path],
    dds_files: list[Path],
    file_hashes: dict[str, str],
) -> Path:
    manifest = {
        "packId": cfg["packId"],
        "sourceHint": cfg["sourceHint"],
        "troopCount": len(troops),
        "customItemCount": len(items),
        "brfCount": len(brf_files),
        "ddsCount": len(dds_files),
        "troops": [tr.troop_id for tr in troops],
        "items": [it.item_id for it in items],
        "loadModResources": [p.stem for p in brf_files],
        "files": file_hashes,
    }
    path = out_dir / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Path to Diplomacy 4.litdum Reloaded! module folder")
    parser.add_argument("--out", type=Path, default=ROOT / "dist/litdum-pack", help="Output directory (gitignored)")
    parser.add_argument("--dry-run", action="store_true", help="Inspect closure without copying binaries")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH, help="Pack definition JSON")
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    if not (source / "item_kinds1.txt").is_file() or not (source / "troops.txt").is_file():
        print(f"FAIL: Not a valid Warband module directory: {source}", file=sys.stderr)
        return 1

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    troops, items, brf_files, dds_files = resolve_pack(source, cfg)
    total_mb = (sum(p.stat().st_size for p in brf_files) + sum(p.stat().st_size for p in dds_files)) / (1024 * 1024)

    file_hashes: dict[str, str] = {}
    if not args.dry_run:
        file_hashes = copy_assets(brf_files, dds_files, args.out)
        manifest_path = write_summary_manifest(args.out, cfg, troops, items, brf_files, dds_files, file_hashes)
        print(f"OK: Wrote manifest to {manifest_path}")

    print(
        f"OK: pack={cfg['packId']} troops={len(troops)} custom_items={len(items)} "
        f"brf={len(brf_files)} dds={len(dds_files)} size={total_mb:.1f} MiB dry_run={args.dry_run}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

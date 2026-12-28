#!/usr/bin/env python3
"""Read-only parsers for Warband item_kinds1.txt, troops.txt, and binary BRF files."""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

SECTION_TAGS = ("texture", "material", "shader", "mesh", "skeleton", "body", "collision")


@dataclass
class LitdumItem:
    index: int
    item_id: str
    name: str
    plural: str
    meshes: list[tuple[str, int]]
    flags: int
    caps: int
    price: int
    modbits: int
    weight: float
    abundance: int
    head_armor: int
    body_armor: int
    leg_armor: int
    difficulty: int
    hit_points: int
    spd_rtng: int
    shoot_speed: int
    weapon_length: int
    max_ammo: int
    thrust_damage: int
    swing_damage: int
    factions: list[int] = field(default_factory=list)


@dataclass
class LitdumTroop:
    index: int
    troop_id: str
    name: str
    plural: str
    scene: int
    flags: int
    reserved: int
    faction: int
    upgrade1: int
    upgrade2: int
    item_indices: list[int]
    strength: int
    agility: int
    intelligence: int
    charisma: int
    level: int
    proficiencies: list[int]
    skill_words: list[int]
    face_words: list[int]


def parse_item_kinds(path: Path) -> list[LitdumItem]:
    """Parse Warband item_kinds1.txt accurately, including faction and trigger blocks."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) < 3 or not lines[0].startswith("itemsfile version"):
        raise ValueError(f"Unsupported item_kinds1.txt header in {path}")
    items: list[LitdumItem] = []
    i = 2
    total = len(lines)
    while i < total:
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue
        if not raw.startswith("itm_"):
            raise ValueError(f"Unexpected item line {i + 1} in {path}: {raw[:80]}")
        parts = raw.split()
        item_id, name, plural = parts[0], parts[1], parts[2]
        n_mesh = int(parts[3])
        cursor = 4
        meshes: list[tuple[str, int]] = []
        for _ in range(n_mesh):
            meshes.append((parts[cursor], int(parts[cursor + 1])))
            cursor += 2
        flags = int(parts[cursor])
        caps = int(parts[cursor + 1])
        price = int(parts[cursor + 2])
        modbits = int(parts[cursor + 3])
        weight = float(parts[cursor + 4])
        abundance = int(parts[cursor + 5])
        head_armor = int(parts[cursor + 6])
        body_armor = int(parts[cursor + 7])
        leg_armor = int(parts[cursor + 8])
        difficulty = int(parts[cursor + 9])
        hit_points = int(parts[cursor + 10])
        spd_rtng = int(parts[cursor + 11])
        shoot_speed = int(parts[cursor + 12])
        weapon_length = int(parts[cursor + 13])
        max_ammo = int(parts[cursor + 14])
        thrust_damage = int(parts[cursor + 15])
        swing_damage = int(parts[cursor + 16])
        i += 1

        factions: list[int] = []
        if i < total and lines[i].strip():
            n_fac = int(lines[i].strip())
            i += 1
            if n_fac > 0 and i < total:
                factions = [int(tok) for tok in lines[i].strip().split()]
                i += 1
        if i < total and lines[i].strip().isdigit():
            n_trig = int(lines[i].strip())
            i += 1 + n_trig

        items.append(
            LitdumItem(
                index=len(items),
                item_id=item_id,
                name=name,
                plural=plural,
                meshes=meshes,
                flags=flags,
                caps=caps,
                price=price,
                modbits=modbits,
                weight=weight,
                abundance=abundance,
                head_armor=head_armor,
                body_armor=body_armor,
                leg_armor=leg_armor,
                difficulty=difficulty,
                hit_points=hit_points,
                spd_rtng=spd_rtng,
                shoot_speed=shoot_speed,
                weapon_length=weapon_length,
                max_ammo=max_ammo,
                thrust_damage=thrust_damage,
                swing_damage=swing_damage,
                factions=factions,
            )
        )
    return items


def parse_troops(path: Path) -> list[LitdumTroop]:
    """Parse Warband troops.txt records accurately."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) < 3 or not lines[0].startswith("troopsfile version"):
        raise ValueError(f"Unsupported troops.txt header in {path}")
    troops: list[LitdumTroop] = []
    i = 2
    total = len(lines)
    while i < total:
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue
        if not raw.startswith("trp_"):
            raise ValueError(f"Unexpected troop line {i + 1} in {path}: {raw[:80]}")
        hdr = raw.split()
        inv = lines[i + 1].strip().split()
        item_indices = [int(inv[k]) for k in range(0, len(inv), 2) if int(inv[k]) >= 0]
        stats = [int(tok) for tok in lines[i + 2].strip().split()]
        profs = [int(tok) for tok in lines[i + 3].strip().split()]
        skills = [int(tok) for tok in lines[i + 4].strip().split()]
        faces = [int(tok) for tok in lines[i + 5].strip().split()]
        troops.append(
            LitdumTroop(
                index=len(troops),
                troop_id=hdr[0],
                name=hdr[1],
                plural=hdr[2],
                flags=int(hdr[4]),
                scene=int(hdr[5]),
                reserved=int(hdr[6]),
                faction=int(hdr[7]),
                upgrade1=int(hdr[8]),
                upgrade2=int(hdr[9]),
                item_indices=item_indices,
                strength=stats[0],
                agility=stats[1],
                intelligence=stats[2],
                charisma=stats[3],
                level=stats[4],
                proficiencies=profs,
                skill_words=skills,
                face_words=faces,
            )
        )
        i += 6
    return troops


def parse_module_resources(module_ini: Path) -> list[str]:
    """Return ordered list of load_mod_resource names from module.ini."""
    text = module_ini.read_text(encoding="utf-8", errors="replace")
    return re.findall(r"^[ \t]*load_mod_resource[ \t]*=[ \t]*([A-Za-z0-9_.-]+)", text, re.M)


def index_brf_assets(resource_dir: Path, resource_names: list[str]) -> tuple[dict[str, str], list[str]]:
    """Build a quick lookup of BRF filename -> raw bytes tags without full mesh decoding."""
    mesh_to_brf: dict[str, str] = {}
    missing: list[str] = []
    for name in resource_names:
        path = resource_dir / f"{name}.brf"
        if not path.is_file():
            missing.append(name)
            continue
        mesh_to_brf[name] = path.name
    return mesh_to_brf, missing


def brf_contains_names(brf_path: Path, names: set[str]) -> set[str]:
    """Return which length-prefixed ASCII asset names appear in a binary BRF file."""
    if not names:
        return set()
    raw = brf_path.read_bytes()
    found: set[str] = set()
    for name in names:
        encoded = name.encode("ascii", errors="ignore")
        token = struct.pack("<I", len(encoded)) + encoded
        if token in raw:
            found.add(name)
    return found


def extract_dds_references(brf_path: Path, texture_names_lower: dict[str, str]) -> set[str]:
    """Extract .dds texture filenames referenced as length-prefixed strings inside a BRF."""
    raw = brf_path.read_bytes()
    matched: set[str] = set()
    for match in re.finditer(rb"([A-Za-z0-9_.-]{2,80}\.[dD][dD][sS])", raw):
        candidate = match.group(1).decode("ascii", errors="ignore").lower()
        if candidate in texture_names_lower:
            matched.add(texture_names_lower[candidate])
    return matched

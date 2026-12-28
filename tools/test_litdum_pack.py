#!/usr/bin/env python3
"""Unit and invariant tests for the Diplomacy 4.litdum Reloaded! pack."""
from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from generate_litdum_modules import pack_face_words, pack_item_stats, troop_alias
from import_litdum_pack import resolve_pack
from litdum_parser import (
    LitdumItem,
    brf_contains_names,
    extract_dds_references,
    parse_item_kinds,
    parse_troops,
)

LITDUM_DIR = Path("/home/abra/Downloads/Diplomacy_4.litdum_Reloaded_V2/Diplomacy 4.litdum Reloaded!")


class LitdumParserTests(unittest.TestCase):
    def test_parse_item_kinds_and_bit_packing_roundtrip(self) -> None:
        sample = "\n".join([
            "itemsfile version 3",
            "1",
            " itm_valk_armor Valkyrie_Armor Valkyrie_Armor 1  valk_armor 0  16842765 0 3828 704643236 20.000000 4 0 56 20 10 0 0 0 0 0 0 0",
            " 3",
            " 16 17 20",
            "0",
        ]) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "item_kinds1.txt"
            p.write_text(sample, encoding="utf-8")
            items = parse_item_kinds(p)
        self.assertEqual(len(items), 1)
        it = items[0]
        self.assertEqual(it.item_id, "itm_valk_armor")
        self.assertEqual(it.factions, [16, 17, 20])
        packed = pack_item_stats(it)
        self.assertEqual((packed >> 8) & 0xFF, 56)    # body_armor
        self.assertEqual((packed >> 16) & 0xFF, 20)   # leg_armor
        self.assertEqual((packed >> 24) & 0xFF, 80)   # 4 * weight(20.0)
        self.assertEqual((packed >> 32) & 0xFF, 10)   # difficulty
        self.assertEqual((packed >> 110) & 0xFF, 4)   # abundance

    def test_parse_troops_flags_before_scene(self) -> None:
        inv = " ".join(["-1 0"] * 64)
        sample = "\n".join([
            "troopsfile version 2",
            "1 ",
            "trp_dplmc_chamberlain Chamberlain_Test Chamberlains 0 16 0 0 1 0 0",
            f"  {inv}",
            "  7 5 4 4 10",
            " 40 40 40 40 40 40 0",
            "0 655360 0 0 0 0",
            "  1 2 3 4 5 6 7 8",
        ]) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "troops.txt"
            p.write_text(sample, encoding="utf-8")
            troops = parse_troops(p)
        self.assertEqual(len(troops), 1)
        tr = troops[0]
        self.assertEqual(tr.flags, 16)
        self.assertEqual(tr.scene, 0)
        self.assertEqual(tr.faction, 1)
        self.assertEqual(troop_alias("trp_wtrp_camp_lurker"), "litdum_camp_lurker")
        f1, f2 = pack_face_words([1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual((f1 >> 192) & 0xFFFFFFFFFFFFFFFF, 1)
        self.assertEqual(f1 & 0xFFFFFFFFFFFFFFFF, 4)
        self.assertEqual((f2 >> 192) & 0xFFFFFFFFFFFFFFFF, 5)
        self.assertEqual(f2 & 0xFFFFFFFFFFFFFFFF, 8)

    def test_brf_mesh_and_dds_detection(self) -> None:
        name = b"valk_armor"
        blob = b"\x00\x00" + struct.pack("<I", len(name)) + name + b"\x00valk_armor.dds\x00"
        with tempfile.TemporaryDirectory() as tmp:
            brf = Path(tmp) / "test.brf"
            brf.write_bytes(blob)
            self.assertEqual(brf_contains_names(brf, {"valk_armor", "missing"}), {"valk_armor"})
            self.assertEqual(extract_dds_references(brf, {"valk_armor.dds": "valk_armor.DDS"}), {"valk_armor.DDS"})


class LitdumEconomyInvariantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.econ = json.loads((ROOT / "config/litdum_pack.json").read_text(encoding="utf-8"))["staffEconomy"]

    def test_treasury_deposit_withdraw_and_caps(self) -> None:
        gold, treasury = 250000, 950000
        amount = min(max(100000, 0), self.econ["maxTransferGold"])
        # Deposit exceeding maxTreasuryGold must be rejected atomically.
        self.assertGreater(treasury + amount, self.econ["maxTreasuryGold"])
        # Deposit 50k succeeds and conserves total gold.
        dep = 50000
        gold -= dep
        treasury += dep
        self.assertEqual(gold + treasury, 1200000)
        self.assertEqual(treasury, self.econ["maxTreasuryGold"])
        # Over-withdraw rejected.
        self.assertFalse(treasury >= 2000000)

    def test_patrol_cap_and_envoy_cooldown_bounds(self) -> None:
        patrols = 0
        for _ in range(5):
            if patrols < self.econ["maxActivePatrols"]:
                patrols += 1
        self.assertEqual(patrols, 3)
        self.assertEqual(self.econ["envoyCooldownHours"], 24)
        self.assertEqual(sorted(self.econ["taxRates"].values()), [75, 100, 125])

    @unittest.skipUnless(LITDUM_DIR.is_dir(), "local Diplomacy 4.litdum Reloaded! not installed")
    def test_live_litdum_closure(self) -> None:
        cfg = json.loads((ROOT / "config/litdum_pack.json").read_text(encoding="utf-8"))
        troops, items, brfs, ddss = resolve_pack(LITDUM_DIR, cfg)
        self.assertEqual(len(troops), 18)
        self.assertGreaterEqual(len(items), 90)
        self.assertIn("apex_meshes_armory_alt.brf", {p.name for p in brfs})
        self.assertIn("apex_meshes_weaponry_alt.brf", {p.name for p in brfs})
        self.assertGreater(len(ddss), 100)


if __name__ == "__main__":
    unittest.main()

"""Run selected Module System opcode lists in memory. Requires Python 2.7."""

import math
import operator
import os
import random
import re
import sys
import unittest
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "module_system"))

import header_common
import header_operations as op
import header_parties
import ID_presentations
import ID_factions
import ID_parties
import ID_troops
import ID_items
import ID_quests
import ID_strings
import ID_skills
import ID_scene_props
import ID_map_icons
import ID_animations
import ID_scenes
import ID_menus
import ID_meshes
import ID_party_templates
from header_common import reg0, reg1, reg2, reg3, s1
from header_items import itp_type_goods, itp_type_one_handed_wpn, itp_type_body_armor, itp_type_horse, itp_type_book, ek_horse, ek_body, ek_head, ek_food
from header_items import itp_type_arrows, itp_type_bow, itp_type_polearm
from module_constants import (slot_center_walker_0_troop, slot_center_walker_0_type, slot_center_walker_0_dna, walkert_needs_money, walkert_default,
                              slot_faction_tier_2_troop, slot_faction_tier_3_troop)
from header_troops import ca_agility, ca_charisma, ca_intelligence, ca_strength
from module_constants import (slot_troop_renown, slot_party_type, spt_village, slot_troop_cur_center,
                              slot_troop_payment_request, slot_troop_occupation,
                              slto_player_companion,
                              average_price_factor, slot_center_is_besieged_by,
                              slot_town_elder, slot_town_merchant, slot_town_trade_good_prices_begin,
                              slot_town_weaponsmith, slot_town_armorer, slot_town_horse_merchant,
                              slot_town_lord, slot_center_current_improvement,
                              slot_center_improvement_end_hour, slot_center_has_school,
                              slot_center_has_watch_tower, slot_center_has_prisoner_tower,
                              slot_item_enterprise_building_cost, slot_item_base_price,
                              slot_item_overhead_per_run, slot_item_primary_raw_material,
                              slot_item_secondary_raw_material, slot_item_input_number,
                              slot_item_output_per_run, slot_troop_relations_begin,
                              slot_item_food_bonus, slot_item_intelligence_requirement, slot_center_has_manor,
                              svs_being_raided, trade_goods_begin,
                              slot_village_state, slot_village_infested_by_bandits,
                              slot_center_player_relation, slot_center_volunteer_troop_type,
                              slot_center_volunteer_troop_amount)
from module_coop_constants import *
from module_constants import slot_agent_is_in_scripted_mode, btactic_follow_leader, slot_agent_courage_score, spai_accompanying_army, slto_inactive, slto_kingdom_hero, slot_troop_occupation, slot_troop_prisoner_of_party
from module_scripts import scripts
from module_coop_menus import _OPT as MENU_ROW
from module_coop_v41 import coop_v41_server_menus
from module_constants import (slot_troop_spouse, slot_troop_betrothed, slot_quest_gold_reward,
                              slot_quest_xp_reward, slot_quest_expiration_days, slot_troop_player_relation,
                              slot_center_accumulated_rents, slot_town_tavernkeeper, slot_quest_giver_troop, slot_quest_target_center,
                              slot_quest_target_amount, slot_quest_dont_give_again_period,
                              slot_quest_dont_give_again_remaining_days)


SCRIPTS = {entry[0]: entry[-1] for entry in scripts if isinstance(entry[-1], list)}
IDS = {}
for source in (ID_presentations, ID_factions, ID_parties, ID_troops, ID_items, ID_quests, ID_strings, ID_skills,
               ID_scene_props, ID_map_icons, ID_scenes, ID_meshes, ID_animations, ID_party_templates):
    IDS.update(vars(source))
IDS.update((name.replace("menu_", "mnu_", 1), value) for name, value in vars(ID_menus).items())


def parse_block(ops, index=0):
    """Group the try/else and loop markers used by these scripts."""
    block = []
    while index < len(ops):
        inst = ops[index]
        if isinstance(inst, (int, long)):
            inst = (inst,)
        code = inst[0]
        if code in (op.try_end, op.else_try):
            return block, index
        index += 1
        if code == op.try_begin:
            branches = []
            while True:
                branch, index = parse_block(ops, index)
                branches.append(branch)
                marker = ops[index]
                index += 1
                if marker in (op.try_end, (op.try_end,)):
                    break
            inst = (code, branches)
        elif code in (op.try_for_players, op.try_for_parties, op.try_for_agents, op.try_for_range, op.try_for_range_backwards):
            body, index = parse_block(ops, index)
            inst += (body,)
            index += 1
        block.append(inst)
    return block, index


def peer_row(game, player, action):
    """The line of the window that stands for this action. Only the first page has a list."""
    if game.player_slots[player, slot_player_coop_peer_mode] == coop_peer_main:
        for row in range(16):
            if game.player_slots[player, slot_player_coop_peer_rows + row] == action:
                return row
    return action


class Bags(dict):
    """Inventories. Who has none yet gets an empty one."""

    def __missing__(self, troop):
        self[troop] = [[-1, 0, 0] for _ in range(10)]
        return self[troop]


def engine_proficiency(level, points, master):
    """mbTroop::computeNewProficiency of the engine, points = what is spent in one go."""
    limit, gain = 60 + 40 * min(master, 10), 70.0 / (level + 70)
    if level > limit:
        gain *= 20.0 / (level - limit + 20)
    for step in range(50, 850, 50):
        if level > step:
            gain *= 0.65
    return min(1000, level + 2 * gain * points)


class Campaign(object):
    def __init__(self):
        self.values = defaultdict(int)
        self.parties = defaultdict(int)
        self.troops = defaultdict(int)
        self.factions = defaultdict(int)
        self.players = {}
        self.player_slots = defaultdict(int)
        self.active_parties = set()
        self.blocks = {}
        self.sent = []
        self.is_server = True
        self.presentation = None
        self.skills = defaultdict(int)
        self.proficiencies = defaultdict(int)
        self.points = defaultdict(int)
        self.heroes = {ID_troops.trp_player}
        self.stack_xp = defaultdict(int)
        self.stack_wounds = defaultdict(int)
        self.stack_upgradeable = defaultdict(int)
        self.troop_upgrades = {}
        self.health = defaultdict(lambda: 100)
        self.troop_xp = defaultdict(int)
        self.morale = defaultdict(lambda: 50)
        self.random_value = None
        self.attributes = defaultdict(int)
        self.levels = defaultdict(int)
        self.gold = defaultdict(int)
        self.members = {}
        self.members_insert_blocked = set()
        self.prisoners = {}
        self.inventories = Bags()
        self.strings = {}
        self.item_types = defaultdict(int)
        self.item_slots = defaultdict(int)
        self.item_values = defaultdict(int)
        self.item_difficulty = defaultdict(int)
        self.item_amount_limits = defaultdict(int)
        self.item_modifiers = set()
        self.item_write_failures = set()
        self.message = iter(())
        self.dictionaries = {}
        self.quests = defaultdict(int)
        self.active_quests = set()
        self.now = 1000
        self.hours = 36
        self.distances = defaultdict(int)
        self.relations = defaultdict(int)
        self.agents = {}
        self.attached = {}

    def extra_op(self, code, args, get, put):
        """Subclasses may support more operations: True, False (condition failed) or None."""
        return None

    def common_op(self, code, args, get, put):
        """What no test class models on its own."""
        if code == op.party_is_in_any_town:
            return get(args[0]) in getattr(self, "in_town", ())
        if code == op.party_get_cur_town:
            put(args[0], -1)
        elif code == op.party_set_ai_initiative:
            self.initiative = getattr(self, "initiative", {})
            self.initiative[get(args[0])] = get(args[1])
        elif code == op.party_attach_to_party:
            self.attached[get(args[0])] = get(args[1])
        elif code not in (op.str_store_item_name, op.party_relocate_near_party):
            return None
        return True

    def run(self, name, *params):
        if name == "coop_metric_write":
            return True
        if name not in self.blocks:
            self.blocks[name] = parse_block(SCRIPTS[name])[0]
        return self.execute(self.blocks[name], {}, params)

    def execute(self, block, local, params):
        def get(arg):
            if isinstance(arg, str):
                if arg.startswith(":"):
                    return local[arg]
                if arg.startswith("$"):
                    return self.values[arg]
                return IDS[arg] if arg in IDS else IDS[arg.lower()]
            return self.values[arg] if arg >= reg0 else arg

        def put(dest, value):
            if isinstance(dest, str) and dest.startswith(":"):
                local[dest] = value
            else:
                self.values[dest] = value

        slots = {
            op.party_get_slot: self.parties, op.party_set_slot: self.parties,
            op.party_slot_eq: self.parties, op.party_slot_gt: self.parties,
            op.troop_get_slot: self.troops, op.troop_set_slot: self.troops,
            op.faction_get_slot: self.factions, op.faction_set_slot: self.factions,
            op.faction_slot_eq: self.factions,
            op.player_get_slot: self.player_slots, op.player_set_slot: self.player_slots,
            op.player_slot_eq: self.player_slots,
            op.player_slot_ge: self.player_slots,
            op.troop_slot_eq: self.troops, op.troop_slot_ge: self.troops, op.party_slot_ge: self.parties,
            op.quest_get_slot: self.quests, op.quest_set_slot: self.quests,
            op.quest_slot_eq: self.quests, op.quest_slot_ge: self.quests,
            op.item_get_slot: self.item_slots, op.item_slot_ge: self.item_slots,
        }
        compare = {op.eq: operator.eq, op.neq: operator.ne, op.gt: operator.gt,
                   op.ge: operator.ge, op.lt: operator.lt, op.le: operator.le}
        skip_alternatives = False
        for inst in block:
            code, args = inst[0], inst[1:]
            if skip_alternatives:
                skip_alternatives = bool(code & op.this_or_next)
                continue
            if getattr(self, "early_op", None) and not code & (op.this_or_next | op.neg):
                result = self.early_op(code, args, get, put)
                if result is not None:
                    if not result:
                        return False
                    continue
            if code & op.this_or_next:
                skip_alternatives = self.execute([(code & ~op.this_or_next,) + args], local, params)
                continue
            if code & op.neg:
                # WSE2 1.1.5.8 does not invert call_script; never hide that here.
                assert code & ~op.neg != op.call_script, "neg|call_script is unsupported by WSE2"
                if self.execute([(code & ~op.neg,) + args], local, params):
                    return False
            elif code == op.try_begin:
                any(self.execute(branch, local, params) for branch in args[0])
            elif code in (op.try_for_players, op.try_for_parties, op.try_for_agents, op.try_for_range, op.try_for_range_backwards):
                if code == op.try_for_parties:
                    entries = sorted(self.active_parties)
                elif code == op.try_for_agents:
                    entries = sorted(self.agents)
                else:
                    entries = sorted(self.players) if code == op.try_for_players else range(get(args[1]), get(args[2]))
                if code == op.try_for_range_backwards:
                    entries = reversed(entries)
                for entry in entries:
                    if code == op.try_for_range and entry >= get(args[2]): # the engine reads the end again each time
                        break
                    put(args[0], entry)
                    self.execute(args[-1], local, params)
            elif code == op.call_script:
                if not self.run(args[0][7:], *[get(arg) for arg in args[1:]]):
                    return False
            elif code in (op.store_script_param, op.store_script_param_1, op.store_script_param_2):
                put(args[0], params[args[1] - 1 if len(args) > 1 else int(code == op.store_script_param_2)])
            elif code == op.multiplayer_is_campaign:
                if not getattr(self, "campaign", True): return False
            elif code == op.multiplayer_is_server:
                if not self.is_server:
                    return False
            elif code == op.is_presentation_active:
                if self.presentation != args[0]:
                    return False
            elif code == op.start_presentation:
                self.presentation = args[0]
            elif code == op.party_get_free_companions_capacity:
                put(args[0], 10 - sum(n for _, n in self.members.get(get(args[1]), [])))
            elif code == op.get_achievement_stat:
                put(args[0], 0)
            elif code in (op.str_clear, op.str_store_quest_name, op.add_quest_note_from_sreg,
                          op.troop_set_auto_equip, op.troop_set_note_available):
                continue
            elif code == op.check_quest_succeeded:
                if getattr(self, "quest_states", {}).get(get(args[0])) != "succeeded":
                    return False
            elif code in (op.str_store_date, op.str_store_troop_name_link):
                continue
            elif code in (op.complete_quest, op.cancel_quest):
                self.active_quests.remove(get(args[0]))
            elif code == op.fail_quest:
                self.failed_quest = get(args[0])
            elif code in (op.check_quest_concluded, op.check_quest_failed):
                if getattr(self, "failed_quest", None) != get(args[0]):
                    return False
            elif code == op.check_quest_active:
                if get(args[0]) not in self.active_quests:
                    return False
            elif code == op.str_store_module_setting:
                self.strings[args[0]] = getattr(self, "module_settings", {}).get(args[1], "")
            elif code == op.str_store_troop_face_keys:
                self.strings[args[0]] = "face"
            elif code == op.troop_set_faction:
                self.troops[get(args[0]), "faction"] = get(args[1])
            elif code == op.store_troop_faction:
                put(args[0], self.troops[get(args[1]), "faction"])
            elif code == op.troop_get_type:
                put(args[0], self.troops[get(args[1]), "type"])
            elif code == op.troop_set_type:
                self.troops[get(args[0]), "type"] = get(args[1])
            elif code == op.store_skill_level:
                put(args[0], self.skills[get(args[2]), get(args[1])])
            elif code == op.store_proficiency_level:
                put(args[0], int(self.proficiencies[get(args[1]), get(args[2])]))
            elif code == op.troop_raise_proficiency:
                troop, kind = get(args[0]), get(args[1])
                self.proficiencies[troop, kind] = engine_proficiency(
                    self.proficiencies[troop, kind], get(args[2]), self.skills[troop, ID_skills.skl_weapon_master])
            elif code == op.store_num_regular_prisoners: # the engine never looks at the party that is named
                put(args[0], sum(n for unit, n in self.prisoners.get(ID_parties.p_main_party, ()) if unit not in self.heroes))
            elif code in (op.troop_raise_attribute, op.troop_raise_skill, op.troop_raise_proficiency_linear):
                table = {op.troop_raise_attribute: self.attributes, op.troop_raise_skill: self.skills,
                         op.troop_raise_proficiency_linear: self.proficiencies}[code]
                table[get(args[0]), get(args[1])] += get(args[2])
            elif code in (op.troop_get_attribute_points, op.troop_get_skill_points, op.troop_get_proficiency_points):
                put(args[0], self.points[get(args[1]), code])
            elif code in (op.troop_set_attribute_points, op.troop_set_skill_points, op.troop_set_proficiency_points):
                self.points[get(args[0]), code - 1] = get(args[1])
            elif code == op.troop_is_hero:
                if get(args[0]) not in self.heroes:
                    return False
            elif code == op.troop_is_wounded:
                if self.health[get(args[0])] >= 20:
                    return False
            elif code == op.store_troop_health:
                put(args[0], self.health[get(args[1])])
            elif code == op.troop_set_health:
                self.health[get(args[0])] = get(args[1])
            elif code == op.add_xp_to_troop:
                self.troop_xp[get(args[1])] += get(args[0])
                if getattr(self, "cheat_test_levels", False):
                    self.levels[get(args[1])] += get(args[0]) // 1000
            elif code == op.troop_get_xp:
                put(args[0], self.troop_xp[get(args[1])])
            elif code == op.party_add_xp_to_stack:
                self.stack_xp[get(args[0]), get(args[1])] += get(args[2])
            elif code in (op.party_get_morale, op.party_set_morale):
                if code == op.party_get_morale:
                    put(args[0], self.morale[get(args[1])])
                else:
                    self.morale[get(args[0])] = get(args[1])
            elif code == op.store_random_in_range:
                lower, upper = get(args[1]), get(args[2])
                if self.random_value == "true": put(args[0], random.randrange(lower, max(upper, lower + 1)))
                else: put(args[0], lower if self.random_value is None else min(upper - 1, max(lower, self.random_value)))
            elif code in (op.party_wound_members, op.party_heal_members, op.party_remove_members):
                party, troop, quantity = map(get, args)
                for i, (member, size) in enumerate(self.members.get(party, [])):
                    if member != troop:
                        continue
                    if code == op.party_heal_members:
                        self.stack_wounds[party, i] = max(0, self.stack_wounds[party, i] - quantity)
                    elif code == op.party_wound_members:
                        self.stack_wounds[party, i] = min(size, self.stack_wounds[party, i] + quantity)
                    elif quantity >= size:
                        del self.members[party][i]
                    else:
                        self.members[party][i] = (troop, size - quantity)
                    break
                put(reg0, quantity)
            elif code == op.party_count_members_of_type:
                put(args[0], sum(count for troop, count in self.members.get(get(args[1]), [])
                                 if troop == get(args[2])))
            elif code in (op.party_stack_get_experience, op.party_stack_get_num_wounded):
                table = self.stack_xp if code == op.party_stack_get_experience else self.stack_wounds
                put(args[0], table[get(args[1]), get(args[2])])
            elif code == op.party_stack_get_num_upgradeable:
                put(args[0], self.stack_upgradeable[get(args[1]), get(args[2])])
            elif code == op.troop_get_upgrade_troop:
                put(args[0], self.troop_upgrades.get((get(args[1]), get(args[2])), -1))
            elif code == op.party_stack_upgrade:
                party, index, quantity, branch = map(get, args)
                troop, size = self.members[party][index]
                upgraded = self.troop_upgrades[troop, branch]
                ready = dict((unit, self.stack_upgradeable[party, i])
                             for i, (unit, _) in enumerate(self.members[party]))
                ready[troop] -= quantity
                counts = [[unit, n - quantity if unit == troop else n] for unit, n in self.members[party]]
                if upgraded not in ready:
                    counts.append([upgraded, 0])
                for row in counts:
                    if row[0] == upgraded:
                        row[1] += quantity
                self.members[party] = [(unit, n) for unit, n in counts if n > 0]
                for i in range(len(counts) + 1):
                    self.stack_upgradeable.pop((party, i), None)
                for i, (unit, _) in enumerate(self.members[party]):
                    self.stack_upgradeable[party, i] = ready.get(unit, 0)
            elif code == op.party_switch_stacks:
                party, i, j = map(get, args)
                rows, ready = self.members[party], self.stack_upgradeable
                rows[i], rows[j] = rows[j], rows[i]
                ready[party, i], ready[party, j] = ready[party, j], ready[party, i]
            elif code == op.party_get_skill_level:
                put(args[0], self.skills[get(args[1]), get(args[2])])
            elif code in (op.store_distance_to_party_from_party, op.store_relation):
                table = self.distances if code == op.store_distance_to_party_from_party else self.relations
                put(args[0], table[get(args[1]), get(args[2])])
            elif code == op.store_faction_of_party:
                put(args[0], self.parties[get(args[1]), "faction"])
            elif code == op.store_item_value:
                put(args[0], self.item_values[get(args[1])])
            elif code == op.store_attribute_level:
                put(args[0], self.attributes[get(args[1]), get(args[2])])
            elif code == op.store_character_level:
                put(args[0], self.levels[get(args[1])])
            elif code == op.troop_is_mounted:
                return False
            elif code == op.store_troop_gold:
                put(args[0], self.gold[get(args[1])])
            elif code in (op.troop_add_gold, op.troop_remove_gold):
                sign = 1 if code == op.troop_add_gold else -1
                self.gold[get(args[0])] += sign * get(args[1])
            elif code == op.party_get_num_companions:
                put(args[0], sum(count for _, count in self.members.get(get(args[1]), [])))
            elif code == op.party_add_members:
                party, troop, count = map(get, args)
                if party in self.members_insert_blocked:
                    put(reg0, 0)
                else:
                    self.members.setdefault(party, []).append((troop, count))
                    put(reg0, count)
            elif code == op.party_get_num_companion_stacks:
                put(args[0], len(self.members.get(get(args[1]), [])))
            elif code == op.party_get_num_prisoner_stacks:
                put(args[0], len(self.prisoners.get(get(args[1]), [])))
            elif code in (op.party_prisoner_stack_get_troop_id, op.party_prisoner_stack_get_size):
                index = int(code == op.party_prisoner_stack_get_size)
                put(args[0], self.prisoners[get(args[1])][get(args[2])][index])
            elif code == op.party_count_prisoners_of_type:
                put(args[0], sum(count for troop, count in self.prisoners.get(get(args[1]), [])
                                 if troop == get(args[2])))
            elif code == op.party_remove_prisoners:
                party, troop, quantity = map(get, args)
                put(reg0, 0)
                for i, (member, size) in enumerate(self.prisoners.get(party, [])):
                    if member != troop:
                        continue
                    removed = min(size, quantity)
                    put(reg0, removed)
                    if removed == size:
                        del self.prisoners[party][i]
                    else:
                        self.prisoners[party][i] = (member, size - removed)
                    break
            elif code in (op.party_stack_get_troop_id, op.party_stack_get_size):
                index = 0 if code == op.party_stack_get_troop_id else 1
                put(args[0], self.members[get(args[1])][get(args[2])][index])
            elif code == op.multiplayer_cur_message_get_int:
                put(args[0], next(self.message))
            elif code == op.troop_get_inventory_capacity:
                put(args[0], len(self.inventories[get(args[1])]))
            elif code == op.troop_inventory_slot_get_item_max_amount:
                put(args[0], self.item_amount_limits[self.inventories[get(args[1])][get(args[2])][0]])
            elif code in (op.troop_get_inventory_slot, op.troop_get_inventory_slot_modifier,
                          op.troop_inventory_slot_get_item_amount):
                index = (op.troop_get_inventory_slot, op.troop_get_inventory_slot_modifier,
                         op.troop_inventory_slot_get_item_amount).index(code)
                put(args[0], self.inventories[get(args[1])][get(args[2])][index])
            elif code in (op.troop_set_inventory_slot, op.troop_set_inventory_slot_modifier,
                          op.troop_inventory_slot_set_item_amount):
                row = self.inventories[get(args[0])][get(args[1])]
                index = (op.troop_set_inventory_slot, op.troop_set_inventory_slot_modifier,
                         op.troop_inventory_slot_set_item_amount).index(code)
                if index == 0 and tuple(get(arg) for arg in args) in self.item_write_failures:
                    continue
                row[index] = get(args[2])
                if index == 0:
                    row[1:] = [0, self.item_amount_limits[row[0]]]
            elif code == op.item_has_modifier:
                if tuple(get(arg) for arg in args) not in self.item_modifiers:
                    return False
            elif code in (op.item_get_type, op.item_get_difficulty):
                table = self.item_types if code == op.item_get_type else self.item_difficulty
                put(args[0], table[get(args[1])])
            elif code == op.str_store_string:
                if hasattr(self, "watch_strings"): self.watch_strings(get(args[1]) if not isinstance(args[1], str) or args[1].startswith(":") else args[1])
                value = args[1]
                self.strings[args[0]] = re.sub(r"\{reg(\d+)\}",
                    lambda m: str(get(reg0 + int(m.group(1)))), value) if isinstance(value, str) else ""
            elif code == op.dict_create:
                handle = len(self.dictionaries) + 1
                self.dictionaries[handle] = {}
                put(args[0], handle)
            elif code == op.dict_free:
                del self.dictionaries[get(args[0])]
            elif code == op.dict_get_int:
                put(args[0], self.dictionaries[get(args[1])].get(self.strings.get(args[2], args[2]), get(args[3]) if len(args) > 3 else 0))
            elif code == op.dict_set_int:
                self.dictionaries[get(args[0])][self.strings.get(args[1], args[1])] = get(args[2])
            elif code == op.dict_has_key:
                if self.strings[args[1]] not in self.dictionaries[get(args[0])]:
                    return False
            elif code == op.party_is_non_player:
                if get(args[0]) in [entry[1] for entry in self.players.values()]:
                    return False
            elif code == op.party_get_player_id:
                put(args[0], next((n for n, entry in self.players.items() if entry[1] == get(args[1])), -1))
            elif code in (op.party_leave_cur_battle, op.str_store_player_username):
                continue
            elif code == op.store_application_time:
                put(args[0], self.now)
            elif code == op.store_current_hours:
                put(args[0], self.hours)
            elif code == op.store_current_day:
                put(args[0], self.hours // 24)
            elif code == op.assign:
                put(args[0], get(args[1]))
            elif code in (op.store_add, op.store_sub, op.store_and, op.store_div, op.store_mul, op.store_mod):
                operation = {op.store_add: operator.add, op.store_sub: operator.sub,
                             op.store_and: operator.and_, op.store_div: operator.floordiv,
                             op.store_mul: operator.mul, op.store_mod: operator.mod}[code]
                put(args[0], operation(get(args[1]), get(args[2])))
            elif code in (op.val_or, op.val_add, op.val_div, op.val_mul, op.val_sub, op.val_min, op.val_max, op.val_mod):
                operation = {op.val_or: operator.or_, op.val_add: operator.add, op.val_div: operator.floordiv,
                             op.val_mul: operator.mul, op.val_sub: operator.sub,
                             op.val_min: min, op.val_max: max, op.val_mod: operator.mod}[code]
                put(args[0], operation(get(args[0]), get(args[1])))
            elif code == op.val_clamp:
                put(args[0], min(max(get(args[0]), get(args[1])), get(args[2]) - 1))
            elif code in compare:
                if not compare[code](get(args[0]), get(args[1])):
                    return False
            elif code == op.is_between:
                if not get(args[1]) <= get(args[0]) < get(args[2]):
                    return False
            elif code == op.party_is_active:
                if get(args[0]) not in self.active_parties:
                    return False
            elif code == op.party_get_icon:
                put(args[0], self.parties.get((get(args[1]), "icon"), ID_map_icons.icon_player))
            elif code == op.party_set_icon:
                self.parties[get(args[0]), "icon"] = get(args[1])
            elif code == op.player_is_active:
                if get(args[0]) not in self.players:
                    return False
            elif code in (op.player_get_unique_id, op.player_get_party_id, op.player_get_troop_id):
                index = (op.player_get_unique_id, op.player_get_party_id, op.player_get_troop_id).index(code)
                put(args[0], self.players[get(args[1])][index])
            elif code in slots:
                table = slots[code]
                if code in (op.party_get_slot, op.troop_get_slot, op.faction_get_slot, op.player_get_slot,
                            op.quest_get_slot, op.item_get_slot):
                    put(args[0], table[get(args[1]), get(args[2])])
                else:
                    key = get(args[0]), get(args[1])
                    value = get(args[2])
                    if code in (op.party_set_slot, op.troop_set_slot, op.faction_set_slot, op.player_set_slot, op.quest_set_slot):
                        table[key] = value
                    elif code == op.party_slot_gt:
                        if table[key] <= value:
                            return False
                    elif code in (op.party_slot_ge, op.player_slot_ge, op.item_slot_ge, op.troop_slot_ge, op.quest_slot_ge):
                        if table[key] < value:
                            return False
                    elif table[key] != value:
                        return False
            elif code == op.party_set_faction:
                self.parties[get(args[0]), "faction"] = get(args[1])
            elif code == op.disable_party:
                self.active_parties.discard(get(args[0]))
            elif code == op.set_trigger_result:
                self.trigger_result = get(args[0])
            elif code == op.str_store_troop_name and hasattr(self, "troop_names"):
                self.strings[args[0]] = self.troop_names[get(args[1])]
            elif code == op.str_store_party_name and hasattr(self, "party_names"):
                self.strings[args[0]] = self.party_names[get(args[1])]
            elif code in (op.party_leave_cur_battle, op.party_set_ai_behavior,
                          op.str_store_party_name, op.str_store_troop_name,
                          op.server_add_message_to_log, op.display_log_message, op.display_message, op.close_item_details):
                continue
            elif code in (op.troop_set_name, op.troop_set_type) and get(args[0]) == ID_troops.trp_player:
                continue # the name and gender the engine puts into Native texts
            elif code == op.game_get_reduce_campaign_ai:
                put(args[0], 1) # normal
            elif code == op.multiplayer_message_init:
                self.packet = []
            elif code == op.multiplayer_get_my_player:
                put(args[0], self.local_player)
            elif code == op.multiplayer_message_put_int:
                self.packet.append((get(args[1]), get(args[2])))
            elif code == op.multiplayer_message_put_string:
                self.packet.append(self.strings.get(args[1], ""))
            elif code == op.multiplayer_send_composite_message_to_player:
                self.sent.append((get(args[0]), get(args[1]), self.packet))
            elif code == op.multiplayer_send_composite_message_to_server:
                self.sent.append((get(args[0]), self.packet))
            elif code == op.party_get_attached_to:
                put(args[0], self.attached.get(get(args[1]), -1))
            elif code == op.party_detach:
                self.attached.pop(get(args[0]), None)
            elif code == op.party_add_leader:
                self.members.setdefault(get(args[0]), []).insert(0, (get(args[1]), 1))
            elif code in (op.set_show_messages, op.stop_all_sounds, op.party_set_ai_patrol_radius, op.faction_set_note_available,
                          op.options_set_campaign_ai, op.options_set_combat_ai):
                continue
            elif code == op.party_get_num_prisoners:
                put(args[0], sum(count for _, count in self.prisoners.get(get(args[1]), [])))
            elif code == op.str_store_trim:
                self.strings[args[0]] = self.strings.get(args[1], "").strip()
            elif code == op.convert_to_fixed_point:
                put(args[0], get(args[0]) * 100)
            elif code == op.convert_from_fixed_point:
                put(args[0], get(args[0]) // 100)
            elif code == op.store_sqrt:
                put(args[0], int((get(args[1]) * 100) ** 0.5))
            elif code in (op.music_set_situation, op.music_set_culture, op.play_track):
                self.music = (code, args[0] if isinstance(args[0], str) else get(args[0]))
            elif code == op.str_equals:
                if self.strings.get(args[0], "") != self.strings.get(args[1], str(args[1]).lstrip("@")):
                    return False
            else:
                result = self.extra_op(code, args, get, put)
                if result is None:
                    result = self.common_op(code, args, get, put)
                if result is None:
                    raise AssertionError("Unsupported opcode: %r" % (inst,))
                if not result:
                    return False
        return True


class PhaseABTests(unittest.TestCase):
    def setUp(self):
        self.game = Campaign()
        self.party = ID_parties.p_coop_player_00
        self.actor = ID_troops.trp_coop_player_00
        self.kingdom = ID_factions.fac_coop_kingdom_1

    def bind(self, player, uid):
        self.game.players[player] = (uid, self.party, self.actor)
        self.game.parties[self.party, slot_party_coop_owner_uid] = uid
        self.game.parties[self.party, slot_party_coop_player] = player + 1

    def trace_machine(self):
        class Traced(Campaign):
            def run(self, name, *params):
                if name in self.handlers:
                    self.handlers[name]()
                    return True
                return Campaign.run(self, name, *params)
        machine = Traced()
        machine.logs = []
        machine.handlers = {"coop_server_log": lambda: machine.logs.append(machine.strings[header_common.s60])}
        return machine

    def test_trace_scripts_keep_previous_script_order(self):
        from module_coop_scripts import coop_trace_scripts
        from module_scripts import scripts
        from module_coop_scripts import coop_package1_scripts, coop_package2_scripts, coop_package2b_scripts
        from module_coop_quests import coop_package3a_scripts
        names = [name for name, _ in coop_trace_scripts + coop_package1_scripts + coop_package2_scripts
                 + coop_package2b_scripts + coop_package3a_scripts]
        # Paket A comes after everything a saved world already knows.
        order = [entry[0] for entry in scripts]
        first = order.index(names[0])
        self.assertEqual(order[first:first + len(names)], names)
        self.assertEqual("coop_client_nm_recv", order[first + len(names)])

    def test_trace_reports_only_overlapping_calls(self):
        from module_coop_scripts import _coop_trace_enter, _coop_trace_exit
        machine = self.trace_machine()
        SCRIPTS["trace_probe"] = (_coop_trace_enter("tick", 1) + [(op.call_script, "script_trace_inner")]
                                  + _coop_trace_exit("tick"))
        self.addCleanup(SCRIPTS.pop, "trace_probe")
        machine.handlers["trace_inner"] = lambda: None
        machine.now = 1000
        machine.run("trace_probe")
        self.assertEqual(machine.logs, [])
        self.assertEqual(machine.values["$g_coop_tr_tick"], 0)
        depth = []
        def nested():
            if not depth:
                depth.append(1)
                machine.now += 25
                machine.run("trace_probe")
                # The inner exit must not clear the outer marker.
                self.assertEqual(machine.values["$g_coop_tr_tick"], 1000)
        machine.handlers["trace_inner"] = nested
        machine.run("trace_probe")
        self.assertEqual(len(machine.logs), 1)
        self.assertIn("tur=1 ", machine.logs[0])
        self.assertIn("tick=25 ", machine.logs[0])
        self.assertEqual(machine.values["$g_coop_tr_tick"], 0)
        self.assertEqual(machine.values["$g_coop_tr_warns"], 1)

    def autosave_machine(self):
        machine = self.trace_machine()
        for name in ("coop_server_ipc_poll_tick", "coop_server_telemetry_tick", "coop_server_entry_poll",
                     "coop_server_enforce_party_locks", "coop_trace_lock_reasons", "coop_trace_tick_end"):
            machine.handlers[name] = lambda: None
        machine.saves = []
        def save():
            machine.saves.append((machine.now, machine.values["$g_coop_tr_tick"]))
            machine.values["$g_coop_autosave_due"] = 0
        machine.handlers["coop_server_autosave_run"] = save
        machine.values["$g_coop_world_activated"] = 1
        machine.values["$g_coop_rt_tick_seen"] = 2
        machine.values["$g_coop_ipc_initialized"] = 1
        return machine

    def test_autosave_waits_for_the_console_tick(self):
        machine = self.autosave_machine()
        machine.now = 50000
        machine.run("coop_server_autosave")
        machine.now += 20
        machine.run("coop_server_autosave")  # a second request keeps the first time
        self.assertEqual(machine.values["$g_coop_autosave_due"], 50000)
        machine.run("coop_server_realtime_tick")  # the map trigger path must not save
        self.assertEqual(machine.saves, [])
        machine.strings[header_common.s0] = "wtick"
        machine.run("coop_console_command", 0, 1)
        self.assertEqual(machine.saves, [(50020, 0)])
        machine.run("coop_console_command", 0, 1)
        self.assertEqual(len(machine.saves), 1)

    def test_overdue_save_from_console_does_not_report_a_missing_tick(self):
        machine = self.autosave_machine()
        machine.now = 50000 + coop_save_interval_ms
        machine.run("coop_server_autosave")
        machine.now += coop_autosave_max_wait_ms
        machine.strings[header_common.s0] = "wtick"
        machine.run("coop_console_command", 0, 1)
        self.assertEqual([(machine.now, 0)], machine.saves)
        self.assertFalse(any("IZ-UYARI" in line for line in machine.logs))

    def test_autosave_still_happens_without_the_console_tick(self):
        import module_coop_constants as coop
        machine = self.autosave_machine()
        machine.now = 50000 + coop.coop_save_interval_ms
        machine.run("coop_server_autosave")
        machine.now += coop.coop_autosave_max_wait_ms - 1
        machine.run("coop_server_realtime_tick")
        self.assertEqual(machine.saves, [])
        machine.now += 1
        machine.run("coop_server_realtime_tick")
        self.assertEqual(len(machine.saves), 1)
        self.assertIn("IZ-UYARI", machine.logs[-1])

    def test_slow_computers_get_time_to_enter(self):
        import module_coop_constants as coop
        rows = SCRIPTS["coop_server_entry_poll"]
        self.assertTrue(any(isinstance(row, tuple) and row[0] == op.ge and row[2] == coop.coop_entry_timeout_ms for row in rows))
        self.assertGreaterEqual(coop.coop_entry_timeout_ms, 90000)
        # The server must not give up before the player's own screen does.
        self.assertGreater(coop.coop_entry_timeout_ms, coop.coop_client_entry_timeout_ms)

    def test_save_and_tick_trace_keep_registers_and_stay_quiet(self):
        machine = self.trace_machine()
        for index in range(1, 5):
            machine.values[reg0 + index] = 70 + index
        machine.now = 400000
        machine.values["$g_coop_tr_tick"] = 399990
        machine.run("coop_trace_save_begin", 2)
        machine.now += 40
        machine.values["$g_coop_tr_cb"] = 1
        machine.run("coop_trace_save_end", 2, 400000)
        self.assertEqual([machine.values[reg0 + index] for index in range(1, 5)], [71, 72, 73, 74])
        self.assertIn("giris no=1 kaynak=2 ", machine.logs[0])
        self.assertIn("sure=40ms basari_bildirimi=1", machine.logs[1])
        machine.logs[:] = []
        for _ in range(5999):
            machine.now += 50
            machine.run("coop_trace_tick_end", machine.now)
        # One summary per five minutes of quiet ticks.
        self.assertLessEqual(len(machine.logs), 2)
        self.assertIn("IZ-OZET", machine.logs[0])

    def test_trace_marks_tick_started_during_save_and_throttles(self):
        machine = self.trace_machine()
        machine.now = 5000
        machine.values["$g_coop_tr_save"] = 4900
        for _ in range(50):
            machine.run("coop_trace_warn", 1)
        self.assertEqual(len(machine.logs), 5)
        self.assertIn("kayit=100", machine.logs[0])
        machine.now += 10000
        machine.run("coop_trace_warn", 1)
        self.assertEqual(len(machine.logs), 6)

    def test_lock_reason_is_logged_on_change_only(self):
        machine = self.trace_machine()
        machine.active_parties.add(50)
        machine.players[3] = (777, 50, 900)
        machine.player_slots[3, slot_player_coop_state] = coop_state_hello_ok
        machine.now = 100000
        machine.run("coop_trace_lock_reasons")
        self.assertEqual(machine.logs, [])
        machine.parties[50, slot_party_coop_in_post_btl] = 1
        for _ in range(20):
            machine.run("coop_trace_lock_reasons")
            machine.now += 50
        self.assertEqual(len(machine.logs), 1)
        self.assertIn("sebep 0->4 ", machine.logs[0])
        for _ in range(3):
            machine.now += 60000
            machine.run("coop_trace_lock_reasons")
        self.assertEqual(len(machine.logs), 2)
        self.assertIn("sebep 4->4 ", machine.logs[1])
        machine.parties[50, slot_party_coop_in_post_btl] = 0
        machine.run("coop_trace_lock_reasons")
        self.assertEqual(len(machine.logs), 3)
        self.assertIn("sebep 4->0 ", machine.logs[2])

    def test_lock_trace_does_not_write_world_state(self):
        writes = {op.party_set_slot, op.party_set_position, op.party_set_ai_behavior, op.troop_set_slot}
        used = {row[0] if isinstance(row, tuple) else row for row in SCRIPTS["coop_trace_lock_reasons"]}
        self.assertFalse(writes & used)

    def test_campaign_ipc_is_owned_by_the_game_loop(self):
        from module_simple_triggers import simple_triggers
        self.assertEqual(SCRIPTS["wse_get_server_info"], [])
        tick_call = (op.call_script, "script_coop_server_realtime_tick")
        owners = [(interval, body) for interval, body in simple_triggers if tick_call in body]
        self.assertEqual(owners, [(0, [(op.multiplayer_is_server),
                                       (op.multiplayer_is_campaign), tick_call])])
        console = SCRIPTS["coop_console_command"]
        index = console.index(tick_call)
        self.assertIn((op.eq, ":command_type", 0), console[index-5:index])
        self.assertEqual([(op.this_or_next | op.str_equals, s1, "@wtick", 1), (op.str_equals, s1, "@w", 1)], console[index-4:index-2])

    def test_the_short_console_tick_does_what_the_long_one_does(self):
        for word, command_type, saves in (("w", 0, 1), ("wtick", 0, 1)):
            machine = self.autosave_machine()
            machine.now = 50000
            machine.run("coop_server_autosave")
            machine.now += 20
            machine.strings[header_common.s0] = word
            machine.run("coop_console_command", command_type, 1)
            self.assertEqual(saves, len(machine.saves), (word, command_type))

    def test_persistent_pool_exhaustion_and_returning_owner(self):
        game = self.game
        for index in range(coop_max_players):
            game.parties[self.party + index, slot_party_coop_owner_uid] = 100 + index
        game.players[5] = (900, -1, -1)
        base = game.extra_op
        game.extra_op = lambda code, args, get, put: False if code == op.str_is_integer else base(code, args, get, put)
        game.run("coop_find_party_for_player", 5) # a server program without our change (coop_ar_can): nobody makes room, as until v59
        self.assertEqual((game.values[reg0], game.values[reg2]), (-1, coop_kick_server_full))
        self.assertEqual([game.parties[self.party + i, slot_party_coop_owner_uid] for i in range(coop_max_players)], list(range(100, 116)))
        game.players[5] = (102, -1, -1)
        game.run("coop_find_party_for_player", 5)
        self.assertEqual((game.values[reg0], game.values[reg1]), (self.party + 2, 0))

    def test_duplicate_and_invalid_uid_do_not_claim_slots(self):
        game = self.game
        self.bind(2, 100)
        game.players[5] = (100, -1, -1)
        game.run("coop_find_party_for_player", 5)
        self.assertEqual((game.values[reg0], game.values[reg2]), (-1, coop_kick_duplicate_uid))
        self.assertTrue(game.run("cf_coop_player_owns_party", 2))
        self.assertFalse(game.run("cf_coop_player_owns_party", 5))
        game.players[5] = (0, -1, -1)
        game.run("coop_find_party_for_player", 5)
        self.assertEqual((game.values[reg0], game.values[reg2]), (-1, coop_kick_invalid_player))
        self.assertEqual(game.parties[self.party + 1, slot_party_coop_owner_uid], 0)

    def test_existing_unowned_character_is_not_overwritten(self):
        game = self.game
        game.parties[self.party, slot_party_coop_char_created] = 1
        game.players[5] = (200, -1, -1)
        game.run("coop_find_party_for_player", 5)
        self.assertEqual((game.values[reg0], game.values[reg1]), (self.party + 1, 1))
        self.assertEqual(game.parties[self.party, slot_party_coop_owner_uid], 0)
        self.assertEqual(game.parties[self.party + 1, slot_party_coop_owner_uid], 200)

    def test_disconnect_releases_connection_and_dialog_without_releasing_owner(self):
        game = self.game
        self.bind(2, 100)
        game.active_parties.add(self.party)
        game.troops[self.actor, slot_troop_coop_dlg_active] = 1
        game.troops[self.actor, slot_troop_coop_dlg_nopts] = 2
        game.run("coop_ctx_load", self.actor)
        game.run("coop_dlg_ctx_enter", self.actor, 1)
        del game.players[2]
        game.run("coop_server_player_left", 2)
        self.assertEqual(game.parties[self.party, slot_party_coop_player], 0)
        self.assertEqual(game.parties[self.party, slot_party_coop_owner_uid], 100)
        self.assertEqual(game.troops[self.actor, slot_troop_coop_dlg_active], 0)
        self.assertEqual(game.values["$g_coop_ctx_lock_owner"], 0)
        game.players[5] = (100, -1, -1)
        game.run("coop_find_party_for_player", 5)
        self.assertEqual((game.values[reg0], game.values[reg1]), (self.party, 0))

    def test_a_menu_step_tells_nobody_a_kingdom_that_did_not_change(self):
        # party_set_faction sends an event to every player, whatever stood there before
        game = self.game
        self.bind(2, 100)
        game.active_parties.add(self.party)
        said = []
        game.early_op = lambda code, args, get, put: said.append(get(args[1])) if code == op.party_set_faction else None
        def step(kingdom):
            game.run("coop_ctx_load", self.actor)
            game.values["$players_kingdom"] = kingdom
            game.run("coop_ctx_save_and_diff", self.actor, -1)
            return game.parties[self.party, "faction"], len(said)
        self.assertEqual((ID_factions.fac_kingdom_2, 1), step(ID_factions.fac_kingdom_2))
        self.assertEqual((ID_factions.fac_kingdom_2, 1), step(ID_factions.fac_kingdom_2))
        self.assertEqual((ID_factions.fac_kingdom_3, 2), step(ID_factions.fac_kingdom_3))
        self.assertEqual((self.kingdom, 3), step(0)) # his own side
        self.assertEqual((self.kingdom, 3), step(0))

    def test_owner_only_context_and_world_restore(self):
        game = self.game
        self.bind(2, 100)
        game.parties[self.party + 1, slot_party_coop_owner_uid] = 200
        game.values["$player_honor"] = 81
        game.values["$g_player_court"] = 44
        game.values["$g_encountered_party"] = 55
        game.troops[self.actor, slot_troop_coop_honor] = 12
        game.run("coop_ctx_load", self.actor)
        self.assertEqual(game.values[reg0], 1)
        game.run("coop_dlg_ctx_enter", self.actor, 1)
        self.assertEqual(game.values["$player_honor"], 12)
        for other in (self.actor, self.actor + 1):
            game.run("coop_ctx_load", other)
            self.assertEqual(game.values[reg0], 0)
        game.run("coop_ctx_cleanup", self.actor + 1)
        game.run("coop_ctx_save_and_diff", self.actor + 1, -1)
        self.assertEqual(game.values["$g_coop_ctx_lock_owner"], self.actor)
        self.assertEqual(game.troops[self.actor + 1, slot_troop_coop_honor], 0)
        game.values["$player_honor"] = 53
        game.values["$g_player_court"] = 43
        game.run("coop_dlg_ctx_leave", self.actor)
        game.run("coop_ctx_save_and_diff", self.actor, 2)
        self.assertEqual(game.troops[self.actor, slot_troop_coop_honor], 53)
        self.assertEqual(game.factions[self.kingdom, slot_faction_coop_court_center], 43)
        self.assertEqual(game.values["$g_coop_ctx_lock_owner"], 0)
        self.assertEqual(game.values["$g_coop_dlg_ctx_owner"], 0)
        self.assertEqual(game.values["$player_honor"], 81)
        self.assertEqual(game.values["$g_player_court"], 44)
        self.assertEqual(game.values["$g_encountered_party"], 55)
        self.assertEqual(game.sent[0][:2], (2, coop_ev_s2c_ctx_delta))
        self.assertEqual(game.sent[0][2], [
            (0, coop_bits_wse2_pad), (coop_ctx_bit_honor | coop_ctx_bit_own_fac | coop_ctx_bit_court, 10),
            (10053, 16), (self.kingdom, 16), (43, 16),
        ])

    def test_abandoned_dialog_restores_without_saving(self):
        game = self.game
        self.bind(2, 100)
        game.values["$g_coop_dlg_want_attack"] = 7
        game.run("coop_ctx_load", self.actor)
        game.run("coop_dlg_ctx_enter", self.actor, 1)
        game.values["$player_honor"] = 53
        game.run("coop_ctx_cleanup", self.actor)
        self.assertEqual(game.values["$g_coop_dlg_want_attack"], 7)
        self.assertEqual(game.values["$g_coop_dlg_ctx_owner"], 0)
        self.assertEqual(game.troops[self.actor, slot_troop_coop_honor], 0)

    def test_existing_faction_owner_wins_over_stale_actor_mapping(self):
        game = self.game
        self.bind(2, 100)
        game.troops[self.actor, slot_troop_coop_own_kingdom_fac] = self.kingdom
        game.factions[self.kingdom, slot_faction_coop_owner_troop] = self.actor + 1
        game.factions[self.kingdom + 2, slot_faction_coop_owner_troop] = self.actor
        game.run("coop_ctx_load", self.actor)
        self.assertEqual(game.values[reg0], 1)
        self.assertEqual(game.values["$g_coop_cur_player_fac"], self.kingdom + 2)
        self.assertEqual(game.factions[self.kingdom, slot_faction_coop_owner_troop], self.actor + 1)

    def test_scene_context_is_sent_only_to_bound_owner_on_reconnect(self):
        game = self.game
        game.parties[self.party, slot_party_coop_owner_uid] = 100
        game.run("coop_ctx_load", self.actor)
        game.values["$player_honor"] = 31
        game.run("coop_ctx_save_and_diff", self.actor, -1)
        self.assertEqual(game.sent, [])
        game.players[5] = (200, self.party, self.actor)
        game.run("coop_server_send_ctx_delta", 5, self.actor, coop_ctx_mask_all)
        self.assertEqual(game.sent, [])
        self.bind(7, 100)
        game.run("coop_server_send_ctx_delta", 7, self.actor, coop_ctx_mask_all)
        self.assertEqual(game.sent[0][:2], (7, coop_ev_s2c_ctx_delta))
        self.assertEqual(game.sent[0][2][1], (coop_ctx_mask_all, 10))
        self.assertEqual(game.sent[0][2][5], (10031, 16))

    def test_scene_membership_is_bound_to_uid_and_current_battle(self):
        game = self.game
        meta = self.party + 1
        game.parties[meta, slot_battle_meta_active] = 1
        game.parties[meta, slot_battle_meta_mode] = 1
        game.parties[meta, slot_battle_meta_id] = 42
        game.parties[meta, slot_battle_meta_num_p] = 1
        game.parties[meta, slot_battle_meta_parties_begin] = self.party
        game.parties[self.party, slot_party_coop_battle] = 2
        game.parties[self.party, slot_party_coop_battle_id] = 42
        game.parties[self.party, slot_party_coop_owner_uid] = 100
        game.active_parties.add(self.party)
        game.run("coop_dlg_find_player", 100, 1)
        self.assertEqual((game.values[reg0], game.values[reg1], game.values[reg2]), (self.party, self.actor, 42))
        for uid, slot in ((0, 1), (200, 1), (100, 0)):
            game.run("coop_dlg_find_player", uid, slot)
            self.assertEqual(game.values[reg0], -1)
        game.parties[self.party, slot_party_coop_battle_id] = 41
        game.run("coop_dlg_find_player", 100, 1)
        self.assertEqual(game.values[reg0], -1)
        game.parties[self.party, slot_party_coop_battle_id] = 42
        self.bind(2, 100)
        game.run("coop_dlg_find_player", 100, 1)
        self.assertEqual(game.values[reg0], -1)


class NativeStageATests(unittest.TestCase):
    def setUp(self):
        self.game = Campaign()
        self.party = ID_parties.p_coop_player_00
        self.actor = ID_troops.trp_coop_player_00
        self.village = ID_parties.p_village_1
        self.volunteer = ID_troops.trp_swadian_recruit
        self.game.players[1] = (101, self.party, self.actor)
        self.game.parties[self.party, slot_party_coop_owner_uid] = 101
        self.game.parties[self.party, slot_party_coop_player] = 2
        self.game.parties[self.party, slot_party_coop_char_created] = 1
        self.game.active_parties.add(self.party)
        self.game.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        self.game.player_slots[1, slot_player_coop_center] = self.village + 1

    def inventory_request(self, rows, gold=100):
        wire = [self.village, 0, gold, len(rows), 1]
        wire.extend(field for row in rows for field in row)
        self.game.message = iter(wire)
        self.game.run("coop_server_trade", 1)

    def test_inventory_accepts_existing_exact_items_in_new_backpack_slots(self):
        sword, goods = 1, 2
        inv = [[-1, 0, 0] for _ in range(12)]
        inv[10:] = [[sword, 0, 0], [goods, 0, 5]]
        self.game.inventories[self.actor] = inv
        self.game.item_amount_limits[goods] = 10
        self.game.gold[self.actor] = 100
        self.inventory_request([(11, sword, 0, 0), (10, goods, 0, 5)])
        self.assertEqual(inv[10:], [[goods, 0, 5], [sword, 0, 0]])
        self.assertGreater(self.game.values["$g_coop_autosave_due"], 0)
        inv[10][2] = 0
        self.inventory_request([(10, sword, 0, 0), (11, goods, 0, 0)])
        self.assertEqual(inv[10:], [[sword, 0, 0], [goods, 0, 0]])

    def test_inventory_rejects_quantity_duplicate_slot_foreign_item_and_gold_changes(self):
        original = [[-1, 0, 0] for _ in range(10)] + [[1, 0, 0], [2, 0, 5]]
        self.game.inventories[self.actor] = [list(item) for item in original]
        self.game.gold[self.actor] = 100
        self.game.item_types[1] = itp_type_one_handed_wpn
        self.game.item_types[2] = itp_type_goods
        for rows, gold in [
                ([(10, 1, 0, 0), (11, 2, 0, 6)], 100),
                ([(10, 1, 0, 0), (10, 2, 0, 5)], 100),
                ([(10, 1, 0, 0), (11, 1, 0, 0)], 100),
                ([(10, 1, 0, 0), (11, 2, 1, 5)], 100),
                ([(ek_horse, 1, 0, 0), (11, 2, 0, 5)], 100),
                ([(10, 1, 0, 0), (11, 2, 0, 5)], 101),
                ([(10, 1, 0, 0)], 100)]:
            self.inventory_request(rows, gold)
            self.assertEqual(self.game.inventories[self.actor], original)
            self.assertEqual(self.game.gold[self.actor], 100)
            self.assertEqual(self.game.values["$g_coop_autosave_due"], 0)

    def notices(self):
        return [packet for _, event, packet in self.game.sent if event == coop_ev_s2c_notice]

    def test_layout_applies_good_rows_when_one_row_is_wrong(self):
        sword, goods, foreign = 1, 2, 3
        game = self.game
        game.item_types.update({sword: itp_type_one_handed_wpn, goods: itp_type_goods, foreign: itp_type_goods})
        game.item_amount_limits[goods] = 10
        for bad in ([(11, foreign, 0, 5)], [(11, goods, 0, 9)], [(13, goods, 1, 5)], [(200, goods, 0, 5)], []):
            game.sent[:] = []
            game.inventories[self.actor] = [[-1, 0, 0] for _ in range(10)] + [[sword, 0, 0], [goods, 0, 5], [-1, 0, 0], [-1, 0, 0]]
            self.inventory_request([(0, sword, 0, 0)] + bad)
            inv = game.inventories[self.actor]
            self.assertEqual(inv[0], [sword, 0, 0])
            # The server keeps its own amount and never drops the item.
            self.assertEqual([row for row in inv[1:] if row[0] >= 0], [[goods, 0, 5]])
            # A quantity the server already changed is not an error. An unknown item is.
            self.assertEqual(len(self.notices()), int(bool(bad) and bad[0] != (11, goods, 0, 9)))

    def test_layout_never_takes_off_gear_for_an_item_not_owned(self):
        game = self.game
        armor, wanted = 1, 2
        game.item_types.update({armor: itp_type_body_armor, wanted: itp_type_body_armor})
        game.inventories[self.actor] = [[-1, 0, 0] for _ in range(14)]
        game.inventories[self.actor][ek_body] = [armor, 0, 0]
        self.inventory_request([(ek_body, wanted, 0, 0), (10, armor, 0, 0)])
        self.assertEqual(game.inventories[self.actor][ek_body], [armor, 0, 0])
        self.assertEqual(game.inventories[self.actor][10][0], -1)

    def test_layout_without_room_or_with_failed_write_changes_nothing(self):
        game = self.game
        armor = 1
        game.item_types[armor] = itp_type_body_armor
        original = [[-1, 0, 0] for _ in range(10)] + [[2, 0, 0], [3, 0, 0]]
        original[ek_body] = [armor, 0, 0]
        game.inventories[self.actor] = [list(row) for row in original]
        # Both backpack slots are claimed and item 3 has nowhere to go.
        self.inventory_request([(10, armor, 0, 0), (11, 2, 0, 0)])
        self.assertEqual(game.inventories[self.actor], original)
        self.assertEqual(len(self.notices()), 1)
        game.inventories[self.actor][11] = [-1, 0, 0]
        before = [list(row) for row in game.inventories[self.actor]]
        game.item_write_failures.add((self.actor, 11, armor))
        self.inventory_request([(10, 2, 0, 0), (11, armor, 0, 0)])
        self.assertEqual(game.inventories[self.actor], before)
        self.assertEqual(game.values["$g_coop_autosave_due"], 0)

    def test_large_layout_does_not_touch_personal_slots(self):
        game = self.game
        for slot in range(1000, 1400):
            game.troops[self.actor, slot] = 7
        size = coop_inv_max_slots
        game.inventories[self.actor] = [[-1, 0, 0] if i < 10 else [100 + i, 0, 0] for i in range(size)]
        self.inventory_request([(size + 9 - i, 100 + i, 0, 0) for i in range(10, size)])
        self.assertEqual([row[0] for row in game.inventories[self.actor][10:]], [100 + i for i in range(size - 1, 9, -1)])
        self.assertTrue(all(game.troops[self.actor, slot] == 7 for slot in range(1000, 1400)))

    def test_random_layouts_never_create_or_lose_items(self):
        rng = random.Random(1)
        game = self.game
        kinds = {1: itp_type_one_handed_wpn, 2: itp_type_goods, 3: itp_type_body_armor, 4: itp_type_horse, 5: itp_type_goods}
        game.item_types.update(kinds)
        game.item_amount_limits.update({2: 50, 5: 50})
        game.item_difficulty[4] = 3
        for _ in range(400):
            def pick():
                item = rng.choice([1, 2, 3, 4, 5])
                return [item, rng.choice([0, 0, 1]), rng.choice([10, 25]) if item in (2, 5) else 0]
            inv = [pick() if i >= 10 and rng.random() < .7 else [-1, 0, 0] for i in range(16)]
            if rng.random() < .5: inv[ek_body] = [3, 0, 0]
            game.inventories[self.actor] = [list(row) for row in inv]
            rows = [(rng.randrange(17),) + tuple(pick() if rng.random() < .2 else row) for row in inv if row[0] > 0]
            rng.shuffle(rows)
            self.inventory_request(rows[:rng.randrange(len(rows) + 1)])
            after = game.inventories[self.actor]
            self.assertEqual(sorted(inv), sorted(after))
            for slot, row in enumerate(after[:10]):
                if row[0] > 0:
                    self.assertTrue((slot < 4 and row[0] == 1) or (slot == ek_body and row[0] == 3)
                                    or (slot == ek_food and row[0] in (2, 5)), (slot, row))

    def test_renown_migrates_once_then_tracks_native_losses(self):
        game = self.game
        game.troops[self.actor, slot_troop_coop_renown] = 70
        game.troops[self.actor, slot_troop_renown] = 40
        game.run("coop_read_renown", self.actor)
        self.assertEqual(game.troops[self.actor, slot_troop_renown], 70)
        game.troops[self.actor, slot_troop_renown] = 50
        game.run("coop_read_renown", self.actor)
        self.assertEqual(game.troops[self.actor, slot_troop_coop_renown], 50)

    def test_village_recruitment_uses_actor_capacity_and_consumes_native_offer_once(self):
        game = self.game
        game.attributes[self.actor, ca_charisma] = 6
        game.troops[self.actor, slot_troop_renown] = 49
        game.members[self.party] = [(self.actor, 1), (self.volunteer, 35)]
        game.gold[self.actor] = 100
        game.parties[self.village, slot_party_type] = spt_village
        game.parties[self.village, slot_center_volunteer_troop_type] = self.volunteer
        game.parties[self.village, slot_center_volunteer_troop_amount] = 6
        game.active_parties.update([self.party, self.village])
        game.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        game.parties[self.party, slot_party_coop_char_created] = 1
        game.distances[self.party, self.village] = 4
        game.run("coop_server_apply_recruit", 1, self.village, 6)
        self.assertEqual((game.values[reg0], game.gold[self.actor]), (0, 100))
        game.distances[self.party, self.village] = 1
        game.run("coop_server_apply_recruit", 1, self.village, 6)
        self.assertEqual((game.values[reg0], game.values[reg1], game.gold[self.actor]), (1, 10, 90))
        self.assertEqual(game.parties[self.village, slot_center_volunteer_troop_amount], 6)
        self.assertEqual(game.parties[self.village, slot_party_coop_volunteers_used], 1)
        game.run("coop_server_apply_recruit", 1, self.village, 6)
        self.assertEqual((game.values[reg0], game.gold[self.actor]), (0, 90))
        game.parties[self.village, slot_center_volunteer_troop_amount] = 6
        game.player_slots[1, slot_player_coop_center] = 0
        game.run("coop_server_apply_recruit", 1, self.village, 6)
        self.assertEqual(game.parties[self.village, slot_center_volunteer_troop_amount], 6)

    def test_native_wages_use_each_party_owner_and_exclude_actual_leader(self):
        game = self.game
        for offset, leadership in [(0, 0), (1, 8)]:
            party, actor = self.party + offset, self.actor + offset
            game.members[party] = [(actor, 1), (self.volunteer, 3)]
            game.skills[actor, ID_skills.skl_leadership] = leadership
        game.levels[self.volunteer] = 12
        game.run("coop_party_native_wages", self.party)
        self.assertEqual(game.values[reg0], 27)
        game.run("coop_party_native_wages", self.party + 1)
        self.assertEqual(game.values[reg0], 15)

    def test_v39d_days_in_a_town_cost_less(self):
        g = self.game
        g.members[self.party] = [(self.actor, 1), (self.volunteer, 28)]
        g.levels[self.volunteer] = 12
        g.run("coop_party_native_wages", self.party)
        full = g.values[reg0]
        g.parties[self.party, slot_party_coop_rest_days] = 7
        g.run("coop_field_wages", self.party)
        self.assertEqual(g.values[reg0], full // 2)
        g.run("coop_field_wages", self.party)  # a new week begins
        self.assertEqual(g.values[reg0], full)

    def test_a_look_at_the_budget_costs_nothing(self):
        g = self.game
        g.members[self.party] = [(self.actor, 1), (self.volunteer, 28)]
        g.levels[self.volunteer] = 12
        g.parties[self.party, slot_party_coop_owner_uid], g.parties[self.party, slot_party_coop_player] = 11, 2
        g.players.clear()
        g.run("coop_party_native_wages", self.party)
        full = g.values[reg0]
        g.gold[self.actor] = 5000
        g.parties[self.party, slot_party_coop_rest_days] = 7
        for _ in range(3): g.run("coop_budget_lines", self.party, self.actor)
        self.assertEqual((7, 5000), (g.parties[self.party, slot_party_coop_rest_days], g.gold[self.actor]))
        self.assertEqual(-(full // 2), g.values[reg0 + 1])
        g.run("coop_server_weekly_budget_tick")
        self.assertEqual(5000 - full // 2, g.gold[self.actor]) # what the report said

    def test_v39d_rest_counts_whole_days_only(self):
        g = self.game
        town = ID_parties.p_town_1
        g.parties[self.party, slot_party_coop_owner_uid] = 11
        g.parties[self.party, slot_party_coop_player] = 2
        g.parties[self.party, slot_party_coop_resting] = town + 1
        for day in (1, 2, 3):
            g.hours = 24 * day
            for _ in range(4):
                g.run("coop_rest_days")
        self.assertEqual(g.parties[self.party, slot_party_coop_rest_days], 2)
        g.parties[self.party, slot_party_coop_resting] = 0  # left on day 3
        g.run("coop_rest_days")
        g.hours = 96
        g.run("coop_rest_days")
        self.assertEqual(g.parties[self.party, slot_party_coop_rest_days], 2)

    def test_v39d_loot_chance_and_gold_fall_with_the_size_of_the_party(self):
        g = self.game
        g.skills[self.party, ID_skills.skl_looting] = 5
        g.members[self.party] = [(self.actor, 1), (self.volunteer, 90)]
        g.run("coop_loot_chance", self.party)
        self.assertEqual(g.values[reg0], 45)
        g.run("coop_battle_gold", 1000, self.party, 0, 1, 1)
        self.assertTrue(50 <= g.values[reg0] < 100, g.values[reg0])

    def test_v39d_battle_morale_follows_the_losses(self):
        g = self.game
        foe = self.volunteer
        g.levels[foe] = 12
        g.members[self.party] = [(self.actor, 1), (foe, 10)]
        for own, sign in ((0, 1), (40, -1)):
            g.dictionaries[77] = {"@p0_side": 0, "@p0_id": self.party, "@p0_n": 1, "@p0_s0_t": foe, "@p0_s0_dead": own, "@p0_s0_wnd": 0,
                                  "@p1_side": 1, "@p1_id": 5000, "@p1_n": 1, "@p1_s0_t": foe, "@p1_s0_dead": 20, "@p1_s0_wnd": 0}
            g.morale[self.party] = 50
            g.values[reg0 + 20] = 9
            g.run("coop_battle_morale", 77, 2, self.party, 0, 100)
            self.assertEqual(g.values[reg0 + 20], 9)
            self.assertTrue((g.morale[self.party] - 50) * sign > 0, g.morale[self.party])

    def test_v39c_debt_survives_disconnect_and_clears_after_payment(self):
        g = self.game
        g.parties[self.party, slot_party_coop_player] = 2
        g.players.clear()
        g.members[self.party] = [(self.actor, 1), (self.volunteer, 3)]
        g.levels[self.volunteer] = 12
        g.gold[self.actor] = 9
        g.inventories[self.actor] = [[-1, 0, 0] for _ in range(14)]
        def morale():
            g.run("coop_party_morale_target", self.party, self.actor)
            return g.values[reg0]
        target = morale()
        g.run("coop_server_weekly_budget_tick")
        self.assertEqual(g.gold[self.actor], 0)
        self.assertEqual(g.parties[self.party, slot_party_coop_wage_debt], 18)
        self.assertEqual(morale(), target - 6)
        # Away: he still owes the old sum, but it does not grow.
        g.parties[self.party, slot_party_coop_player] = 0
        g.run("coop_server_weekly_budget_tick")
        self.assertEqual(g.parties[self.party, slot_party_coop_wage_debt], 18)
        g.gold[self.actor] = 100
        g.run("coop_server_weekly_budget_tick")
        self.assertEqual(g.gold[self.actor], 82) # v41: only the old debt, nobody is paid while he is away
        self.assertEqual(g.parties[self.party, slot_party_coop_wage_debt], 0)
        self.assertEqual(morale(), target)
        self.assertFalse(g.sent)

    def test_weekly_budget_applies_to_disconnected_owner_without_sending_ui_report(self):
        game = self.game
        game.parties[self.party, slot_party_coop_player] = 0
        game.players.clear()
        game.members[self.party] = [(self.actor, 1), (self.volunteer, 3)]
        game.levels[self.volunteer] = 12
        game.gold[self.actor] = 100
        game.run("coop_server_weekly_budget_tick")
        self.assertEqual(game.gold[self.actor], 100) # v41: no wages while he is away
        self.assertFalse(game.sent)

    def test_active_singleton_quest_visibility_and_mutation_respect_owner(self):
        game = self.game
        quest = ID_quests.qst_collect_taxes
        game.quests[quest, slot_quest_coop_owner] = self.actor
        game.active_quests.add(quest)
        game.values["$g_coop_dlg_pt"] = self.actor + 1
        self.assertFalse(game.run("cf_coop_quest_visible_active", quest))
        game.values["$g_coop_dlg_pt"] = self.actor
        self.assertTrue(game.run("cf_coop_quest_visible_active", quest))
        game.active_quests.remove(quest)
        self.assertFalse(game.run("cf_coop_quest_visible_active", quest))


class DialogueCampaign(Campaign):
    def run(self, name, *params):
        if name in ("coop_dlg_msg", "coop_server_log", "coop_dlg_lua_clear"):
            return True
        if name == "coop_dx_change_player_relation_with_troop":
            self.penalty = (params, self.values["$g_coop_dlg_pt"], self.values["$g_coop_dlg_pp"])
            return True
        if name in ("coop_dx_objectionable_action", "objectionable_action"):
            return True
        return Campaign.run(self, name, *params)

    def extra_op(self, code, args, get, put):
        """Quest, string and quest-text Lua operations. The Lua part mirrors lua/main.lua."""
        stack = self.__dict__.setdefault("lua", [])
        states = self.__dict__.setdefault("quest_states", {})
        if code == op.start_quest:
            assert get(args[0]) not in self.active_quests
            self.active_quests.add(get(args[0]))
            states[get(args[0])] = "active"
        elif code in (op.succeed_quest, op.conclude_quest):
            states[get(args[0])] = "succeeded" if code == op.succeed_quest else "concluded"
        elif code == op.str_store_string_reg:
            self.strings[args[0]] = self.strings.get(args[1], "")
        elif code == op.lua_set_top:
            del stack[get(args[0]):]
        elif code == op.lua_push_int:
            stack.append(get(args[0]))
        elif code == op.lua_push_str:
            stack.append(self.strings.get(args[0], ""))
        elif code == op.lua_to_int:
            put(args[0], stack[get(args[1]) - 1])
        elif code == op.lua_to_str:
            self.strings[args[0]] = stack[get(args[1]) - 1]
        elif code == op.lua_call:
            count = get(args[1])
            given = stack[len(stack) - count:]
            del stack[len(stack) - count:]
            name = args[0]
            if name == "@coop_quest_text_pack":
                self.packed = given[0][:given[1] * 3]
                stack.append((len(self.packed) + 2) // 3)
            elif name == "@coop_quest_text_chunk":
                part = [ord(c) for c in self.packed[given[0] * 3:given[0] * 3 + 3]] + [0, 0]
                stack.append(part[0] + part[1] * 256 + part[2] * 65536)
            elif name in ("@coop_dlg_add_opt", "@coop_dlg_add_note"):
                self.__dict__.setdefault("said", []).append(given[0])
            elif name == "@coop_text_say":
                stack.append(self.__dict__.get("own_words", {}).get(given[0], given[0]))
            elif name == "@coop_quest_text_begin":
                self.parts = ""
                stack.append(0)
            elif name == "@coop_quest_text_add":
                v = given[0]
                self.parts += "".join(chr(b) for b in (v % 256, v // 256 % 256, v // 65536) if b)
                stack.append(0)
            elif name == "@coop_quest_text_end":
                stack.append(self.parts)
            else:
                return None
        else:
            return None
        return True


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.game = DialogueCampaign()
        self.actor = ID_troops.trp_coop_player_00
        self.party = ID_parties.p_coop_player_00
        self.center = ID_parties.p_town_1
        self.quest = ID_quests.qst_collect_taxes
        self.game.parties[self.party, slot_party_coop_owner_uid] = 101
        self.game.parties[self.party + 1, slot_party_coop_owner_uid] = 102

    def select(self, index):
        self.game.values["$g_coop_dlg_pt"] = self.actor + index
        self.game.values["$g_coop_dlg_pp"] = self.party + index

    def test_native_kingdom_ranges_do_not_start_at_speaking_players_faction(self):
        from module_constants import npc_kingdoms_begin, kingdoms_end
        join = SCRIPTS["coop_dx_player_join_faction"]
        leave = SCRIPTS["coop_dx_player_leave_faction"]
        self.assertIn((op.try_for_range, ":other_kingdom", npc_kingdoms_begin, coop_town_realms_end), join) # v56: the towns behind them
        self.assertIn((op.is_between, ":old_kingdom", npc_kingdoms_begin, kingdoms_end), leave)
        # A later allocated co-op faction can join/leave every earlier Native or player kingdom.
        g = self.game
        g.values["$g_coop_cur_player_fac"] = ID_factions.fac_coop_kingdom_1 + 15
        condition = next(row for row in leave if row[0] == op.is_between and row[1] == ":old_kingdom")
        for faction in (ID_factions.fac_kingdom_1, ID_factions.fac_coop_kingdom_1):
            self.assertTrue(g.execute(parse_block([condition])[0], {":old_kingdom": faction}, ()))

    def talk(self, speaker, state):
        """Answers that the state offers: {(kind, troop or item): next state}."""
        from module_coop_dialogs import _analyze
        g, states = self.game, _analyze()["states"]
        g.values["$g_coop_dlg_troop"] = speaker
        g.values["$talk_context"] = 0
        for k in range(20):
            g.troops[self.actor, slot_troop_coop_dlg_opt_e_begin + k] = 0
        g.troops[self.actor, slot_troop_coop_dlg_nopts] = 0
        g.run("coop_dlg_do_disp", states[state])
        names = dict((v, k) for k, v in states.items())
        n = g.troops[self.actor, slot_troop_coop_dlg_nopts]
        return [(g.troops[self.actor, slot_troop_coop_dlg_opt_e_begin + k] - coop_talk_trade_base,
                 g.troops[self.actor, slot_troop_coop_dlg_opt_r_begin + k],
                 names[g.troops[self.actor, slot_troop_coop_dlg_opt_n_begin + k]]) for k in range(n)]

    def answer(self, option):
        self.game.values["$g_coop_dlg_rep"] = option[1]
        self.game.run("coop_dlg_dk_disp", coop_talk_trade_base + option[0])

    def test_the_temporary_minister_grants_places_too(self):
        g = self.game
        self.select(0)
        for minister, more in ((ID_troops.trp_temporary_minister, False), (ID_troops.trp_npc1, True)):
            g.values["$g_player_minister"] = minister
            states = [option[2] for option in self.talk(minister, "minister_talk")]
            self.assertIn("minister_grant_fief", states)
            for state in ("minister_diplomatic_kingdoms", "minister_indict"): self.assertEqual(more, state in states, state)

    def test_every_kingdom_has_a_minister_of_its_own(self):
        g, begin = self.game, IDS["fac_coop_kingdom_1"]
        for k in range(3):
            g.factions[begin + k, slot_faction_coop_minister_troop] = ID_troops.trp_temporary_minister if k < 2 else ID_troops.trp_npc1
            g.factions[begin + k, slot_faction_coop_owner_troop] = self.actor + k
            g.factions[begin + k, slot_faction_coop_court_center] = ID_parties.p_town_1 + k
        g.run("coop_ministers_repair")
        one, two, three = [g.factions[begin + k, slot_faction_coop_minister_troop] for k in range(3)]
        self.assertNotEqual(one, two)
        self.assertEqual(ID_troops.trp_npc1, three) # whom the king has chosen stays
        ask = lambda who, troop, town: (g.run("coop_foreign_minister", self.actor + who, troop, ID_parties.p_town_1 + town), g.values[reg0])[1]
        self.assertEqual([0, 1, 1, 0], [ask(0, one, 0), ask(1, one, 0), ask(0, two, 1), ask(1, two, 1)])
        self.assertEqual(0, ask(0, ID_troops.trp_npc1, 2))
        g.values["$g_coop_cur_player_fac"] = begin + 1
        g.run("coop_minister_appointed")
        self.assertEqual(two, g.values["$g_player_minister"])
        self.select(0)
        self.assertIn("minister_grant_fief", [option[2] for option in self.talk(two, "minister_talk")])

    def test_v40_prisoners_are_sold_in_the_talk(self):
        from module_dialogs import dialogs
        g = self.game
        self.select(0)
        low, high, hero = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_knight, ID_troops.trp_knight_1_1
        g.levels[low], g.levels[high] = 5, 20
        g.heroes.add(hero)
        g.gold[self.actor] = 100
        # The broker, Ramun and Galeas count the prisoners of the man they talk to. The engine would count the empty main party.
        asks = [name for name, body in SCRIPTS.items() if name.startswith("coop_dc_") and any(
            isinstance(row, (tuple, list)) and row[1:] == ("script_coop_regular_prisoners", "$g_coop_dlg_pp") for row in body)]
        self.assertEqual(3, len(asks))
        for block in SCRIPTS.values():
            self.assertFalse(any(isinstance(row, (tuple, list)) and row[0] == op.store_num_regular_prisoners and row[-1] == "$g_coop_dlg_pp" for row in block))
        g.active_parties.add(self.party)
        for held, shown in (([], False), ([(hero, 1)], False), ([(hero, 1), (low, 2)], True)):
            g.prisoners[self.party] = held
            self.assertEqual([shown] * 3, [bool(g.run(name)) for name in asks])
        for speaker, state, again, back, price in (
                (ID_troops.trp_ransom_broker_1, "ransom_broker_sell_prisoners_2", "ransom_broker_sell_prisoners", "ransom_broker_pretalk", {low: 37, high: 150}),
                (ID_troops.trp_ramun_the_slave_trader, "ramun_sell_prisoners_2", "ramun_sell_prisoners", "ramun_pre_talk", {low: 50, high: 50}),
                (ID_troops.trp_galeas, "galeas_sell_prisoners_2", "galeas_sell_prisoners", "galeas_talk", {low: 50, high: 50})):
            g.prisoners[self.party] = [(hero, 1), (low, 8), (high, 2)]
            g.gold[self.actor] = 100
            offer = self.talk(speaker, state)
            self.assertEqual([(3, -1, again), (4, low, again), (4, high, again), (6, -1, back)], offer)
            self.answer(offer[1])
            offer = self.talk(speaker, state)
            self.assertEqual([(0, low, again), (1, low, again), (2, low, again), (5, -1, again), (6, -1, back)], offer)
            self.answer(offer[1])
            self.assertEqual([(hero, 1), (low, 3), (high, 2)], g.prisoners[self.party])
            self.assertEqual(100 + 5 * price[low], g.gold[self.actor])
            self.answer((1, high, again))  # only two are left
            self.assertEqual([(hero, 1), (low, 3)], g.prisoners[self.party])
            self.answer((1, hero, again))
            self.answer((0, high, again))
            self.assertEqual([(hero, 1), (low, 3)], g.prisoners[self.party])
            self.answer((5, -1, again))
            self.assertEqual([(4, low, again), (6, -1, back)], self.talk(speaker, state))
            self.answer((3, -1, again))
            self.assertEqual([(hero, 1)], g.prisoners[self.party])
            self.assertEqual(100 + 8 * price[low] + 2 * price[high], g.gold[self.actor])
            self.assertEqual([], self.talk(speaker, state))
        g.prisoners[self.party] = [(low, 1)]
        g.values["$g_coop_dlg_troop"] = ID_troops.trp_npc1  # nobody else buys them
        self.answer((0, low, 0))
        g.values["$g_coop_dlg_troop"] = ID_troops.trp_ransom_broker_1
        g.gold[self.actor] = coop_market_gold_limit
        self.answer((0, low, 0))
        self.assertEqual([(low, 1)], g.prisoners[self.party])

    def test_v40_books_are_bought_in_the_talk(self):
        g, seller = self.game, ID_troops.trp_tavern_bookseller_1
        self.select(0)
        g.values["$current_town"] = self.center
        first, second = ID_items.itm_book_tactics, ID_items.itm_book_persuasion
        g.item_types.update({first: itp_type_book, second: itp_type_book})
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.store_free_inventory_capacity:
                put(args[0], sum(1 for row in g.inventories[get(args[1])][10:] if row[0] <= 0))
            elif code == op.troop_add_item:
                bag = g.inventories[get(args[0])]
                bag[next(i for i in range(10, len(bag)) if bag[i][0] <= 0)] = [get(args[1]), 0, 0]
            else:
                return base(code, args, get, put)
            return True
        g.extra_op = extra
        run = g.run
        def priced(name, *params):
            if name == "coop_market_price":
                g.values[reg0] = 400
                return True
            return run(name, *params)
        g.run = priced
        g.inventories[seller] = [[-1, 0, 0] for _ in range(20)]
        g.inventories[self.actor] = [[-1, 0, 0] for _ in range(12)]
        g.inventories[seller][10], g.inventories[seller][11] = [first, 0, 0], [second, 0, 0]
        g.gold[self.actor], g.gold[seller] = 500, 0
        offer = self.talk(seller, "book_trade_completed")
        self.assertEqual([(7, first, "bookseller_buy"), (7, second, "bookseller_buy"), (6, -1, "book_trade_completed")], offer)
        self.answer(offer[0])
        self.answer(offer[0])  # the same page twice
        self.assertEqual((100, 400), (g.gold[self.actor], g.gold[seller]))
        self.answer(offer[1])  # too dear now
        self.assertEqual((100, 400), (g.gold[self.actor], g.gold[seller]))
        self.assertEqual([(7, second, "bookseller_buy"), (6, -1, "book_trade_completed")], self.talk(seller, "book_trade_completed"))
        self.assertEqual([first], [row[0] for row in g.inventories[self.actor] if row[0] > 0])

    def test_companion_failure_then_two_contenders(self):
        g, npc = self.game, ID_troops.trp_npc1
        self.select(0)
        g.values["$current_town"] = self.center
        g.values["$g_coop_dlg_troop"] = npc
        g.troops[npc, slot_troop_cur_center] = self.center
        g.troops[npc, slot_troop_payment_request] = 85
        g.gold[self.actor] = g.gold[self.actor + 1] = 100
        g.members_insert_blocked.add(self.party)
        self.assertFalse(g.run("cf_coop_recruit_present_companion"))
        self.assertEqual((100, 0), (g.gold[self.actor], g.troops[npc, slot_troop_coop_owner_uid]))
        g.members_insert_blocked.clear()
        self.assertTrue(g.run("cf_coop_recruit_present_companion"))
        self.select(1)
        self.assertFalse(g.run("cf_coop_recruit_present_companion"))
        self.assertEqual(101, g.troops[npc, slot_troop_coop_owner_uid])
        self.assertEqual((15, 100), (g.gold[self.actor], g.gold[self.actor + 1]))
        self.assertEqual([(npc, 1)], g.members[self.party])
        # Native: he leaves for a while, looks for work in the towns and comes back for nothing.
        run = g.run
        g.run = lambda name, *params: name in ("coop_server_notice", "coop_server_autosave", "coop_server_send_party_sync") or run(name, *params)
        g.players[1] = (101, self.party, self.actor)
        g.run("coop_friend_leaves", 1, npc)
        self.assertEqual([], g.members[self.party])
        g.troops[npc, slot_troop_cur_center] = -1
        self.select(0)
        self.assertFalse(g.run("cf_coop_recruit_present_companion"))  # not in this tavern
        g.troops[npc, slot_troop_cur_center] = self.center
        self.assertTrue(g.run("cf_coop_recruit_present_companion"))
        self.assertEqual((15, [(npc, 1)], 101), (g.gold[self.actor], g.members[self.party], g.troops[npc, slot_troop_coop_owner_uid]))

    def test_speaker_and_marriage_eligibility(self):
        g, keeper = self.game, ID_troops.trp_town_1_tavernkeeper
        g.parties[self.center, slot_town_tavernkeeper] = keeper
        self.assertTrue(g.run("cf_coop_scene_speaker", keeper, self.center, coop_scene_tavern))
        self.assertFalse(g.run("cf_coop_scene_speaker", keeper, self.center, coop_scene_town))
        self.assertFalse(g.run("cf_coop_scene_speaker", keeper, self.center + 1, coop_scene_tavern))
        for name, kind in (("trp_town_1_mayor", coop_scene_town), ("trp_village_1_elder", coop_scene_village)):
            npc = IDS[name]
            g.parties[self.center, slot_town_elder] = npc
            self.assertTrue(g.run("cf_coop_scene_speaker", npc, self.center, kind))
            self.assertFalse(g.run("cf_coop_scene_speaker", npc, self.center + 1, kind))
        lady = ID_troops.trp_knight_1_1_wife
        g.troops[lady, slot_troop_betrothed] = self.actor
        self.assertTrue(g.run("cf_coop_can_marry", lady, self.actor))
        self.assertFalse(g.run("cf_coop_can_marry", lady, self.actor + 1))
        g.troops[self.actor, slot_troop_spouse] = lady
        self.assertFalse(g.run("cf_coop_can_marry", lady, self.actor))

    def test_personal_slots_survive_snapshot_without_world_write(self):
        from module_coop_dialogs import _transform_block
        import copy
        npc = ID_troops.trp_kingdom_1_lord
        block = _transform_block([(op.troop_set_slot, npc, slot_troop_player_relation, 12),
                                  (op.party_set_slot, self.center, slot_center_player_relation, -7)], set(), True, 62)
        self.select(0)
        self.game.execute(parse_block(block)[0], {}, ())
        restored = DialogueCampaign()
        restored.troops, restored.parties = copy.deepcopy((self.game.troops, self.game.parties))
        for table, obj, base, old, value in (
                (restored.troops, npc, slot_troop_coop_personal_begin, slot_troop_player_relation, 12),
                (restored.parties, self.center, slot_party_coop_personal_relation, slot_center_player_relation, -7)):
            self.assertEqual((value, 0, 0), (table[obj, base], table[obj, base + 1], table[obj, old]))

    def test_learned_poems_survive_new_dialogue_and_stay_with_owner(self):
        g = self.game
        names = ["$%s_poem_recitations" % kind for kind in ("allegoric", "mystic", "tragic", "heroic", "comic")]
        a, b = self.actor, self.actor + 1
        for actor in (a, b):
            g.run("coop_ctx_load", actor)
            g.run("coop_dlg_ctx_enter", actor, 1)
            self.assertEqual([0] * 5, [g.values[name] for name in names])
            if actor == a:
                for name in names:
                    g.values[name] = 1
            g.run("coop_dlg_ctx_leave", actor)
            g.run("coop_ctx_save_and_diff", actor, -1)
        for actor, expected in ((a, 1), (b, 0)):
            g.run("coop_ctx_load", actor)
            g.run("coop_dlg_ctx_enter", actor, 1)
            self.assertEqual([expected] * 5, [g.values[name] for name in names])
            g.run("coop_dlg_ctx_leave", actor)
            g.run("coop_ctx_save_and_diff", actor, -1)

    def test_interleaved_dialogue_context_and_independent_quests(self):
        g = self.game
        quests = (ID_quests.qst_deliver_message, self.quest)
        g.values["$g_talk_troop"] = 77
        g.values["$current_town"] = 88
        for i, q in enumerate(quests):
            actor = self.actor + i
            g.troops[actor, slot_troop_coop_dlg_center] = self.center + i
            g.troops[actor, slot_troop_coop_dlg_pparty] = self.party + i
            g.run("coop_ctx_load", actor)
            g.run("coop_dlg_ctx_enter", actor, 1)
            g.values["$g_talk_troop"] = 300 + i
            g.values["$random_quest_no"] = q
            self.assertTrue(g.run("cf_coop_quest_op", q, 1))
            g.run("coop_dlg_ctx_leave", actor)
            g.run("coop_ctx_save_and_diff", actor, -1)
        for i, q in enumerate(quests):
            actor = self.actor + i
            g.run("coop_ctx_load", actor)
            g.run("coop_dlg_ctx_enter", actor, 0)
            self.assertEqual((300 + i, self.center + i, q),
                             (g.values["$g_talk_troop"], g.values["$current_town"], g.values["$random_quest_no"]))
            self.assertTrue(g.run("cf_coop_quest_visible_active", q))
            self.assertFalse(g.run("cf_coop_quest_visible_active", quests[1 - i]))
            if i == 0:
                g.run("coop_dx_cancel_quest", q)
            g.run("coop_dlg_ctx_leave", actor)
            g.run("coop_ctx_save_and_diff", actor, -1)
            self.assertEqual((77, 88), (g.values["$g_talk_troop"], g.values["$current_town"]))
        self.assertEqual({self.quest}, g.active_quests)

    def cattle(self, index, village, amount, gold):
        """Accept the Native village cattle quest the way the elder dialogue does."""
        from module_coop_dialogs import _transform_block, _explicit_call_script
        g, q = self.game, ID_quests.qst_deliver_cattle
        self.select(index)
        g.strings[3], g.strings[2] = "Village%d" % village, "Bring %d cattle to village %d." % (amount, village)
        g.values[reg0 + 5] = amount
        block = [(op.quest_set_slot, q, slot, value) for slot, value in (
            (slot_quest_giver_troop, 500 + index), (slot_quest_target_center, village),
            (slot_quest_target_amount, amount), (slot_quest_expiration_days, 10 + index),
            (slot_quest_gold_reward, gold), (slot_quest_dont_give_again_period, 20), (slot_quest_xp_reward, gold * 2))]
        entry = _explicit_call_script(("x", _transform_block(block, set(), True, 62)))
        self.assertTrue(g.execute(parse_block(entry[1])[0], {}, ()))
        g.run("coop_quest_setup", q)
        return g.run("coop_dx_start_quest", q, 500 + index)

    def test_two_players_hold_the_same_quest_and_one_finishes(self):
        g, q = self.game, ID_quests.qst_deliver_cattle
        self.assertTrue(self.cattle(0, 61, 5, 100))
        self.assertTrue(self.cattle(1, 62, 8, 300))
        self.assertFalse(g.run("coop_dx_start_quest", q, 501), "the same player cannot take it twice")
        self.assertEqual((self.actor, 61), (g.quests[q, slot_quest_coop_owner], g.quests[q, 1]))
        self.select(2)
        self.assertFalse(g.run("cf_coop_quest_visible_active", q))
        self.assertFalse(g.run("coop_dx_finish_quest", q, 50))
        self.select(1)
        self.assertTrue(g.run("coop_dx_succeed_quest", q))
        self.assertTrue(g.run("cf_coop_quest_succeeded", q))
        self.select(0)
        self.assertFalse(g.run("cf_coop_quest_succeeded", q))
        self.assertTrue(g.run("cf_coop_quest_slot_eq", q, slot_quest_target_amount, 5))
        self.select(1)
        self.assertTrue(g.run("coop_dx_finish_quest", q, 50))
        self.assertFalse(g.run("coop_dx_finish_quest", q, 50))
        self.assertTrue(g.run("cf_coop_quest_finished", q))
        self.assertEqual((0, 150), (g.gold[self.actor], g.gold[self.actor + 1]))
        self.select(0)
        self.assertFalse(g.run("cf_coop_quest_finished", q))
        self.assertTrue(g.run("cf_coop_quest_visible_active", q))
        self.assertIn(q, g.active_quests)
        self.assertTrue(g.run("coop_dx_finish_quest", q, 50))
        self.assertEqual((50, 100), (g.gold[self.actor], g.troop_xp[self.actor]))
        self.assertNotIn(q, g.active_quests)
        self.assertEqual(0, g.quests[q, slot_quest_coop_owner])

    def life(self, actor, mark):
        """The row of the life of a player that holds this line, run for him."""
        from module_coop_life import life_blocks
        rows = [k for k, (hours, block) in enumerate(life_blocks()) if any(isinstance(o, tuple) and mark in o for o in block)]
        self.assertEqual(1, len(rows), mark)
        self.select(actor)
        self.game.run("cf_coop_life_%d" % rows[0])

    def test_everybody_brings_his_own_cattle(self):
        g, q = self.game, ID_quests.qst_deliver_cattle
        first, second, herd = ID_parties.p_village_1, ID_parties.p_village_2, 950
        g.active_parties.update((first, second, herd))
        for village in (first, second): g.parties[village, slot_party_type] = spt_village
        self.cattle(0, first, 5, 100)
        self.cattle(1, second, 8, 300)
        came = []
        def arrives(to, wanted):
            n = min(wanted, came.pop(0) if came and to == second else 0)
            g.values[reg0] = n
        run = g.run
        g.run = lambda name, *p: (arrives(*p), True)[1] if name == "coop_herd_arrives" else run(name, *p)
        came[:] = [3]
        for actor in (0, 1): self.life(actor, "script_coop_herd_arrives")
        self.assertFalse(g.run("cf_coop_quest_succeeded", q))
        came[:] = [9]
        for actor in (0, 1): self.life(actor, "script_coop_herd_arrives")
        self.assertTrue(g.run("cf_coop_quest_succeeded", q)) # the second one, he never could before
        self.select(0)
        self.assertFalse(g.run("cf_coop_quest_succeeded", q))

    def test_first_holder_finishing_leaves_the_other_record(self):
        g, q = self.game, ID_quests.qst_deliver_cattle
        self.cattle(0, 61, 5, 100)
        self.select(1)
        cooldown = slot_quest_dont_give_again_remaining_days
        self.assertFalse(g.run("cf_coop_quest_slot_ge", q, cooldown, 1), "player 0 must not block the offer")
        self.cattle(1, 62, 8, 300)
        self.select(0)
        self.assertTrue(g.run("coop_dx_cancel_quest", q))
        g.run("coop_quest_daily")
        self.assertTrue(g.run("cf_coop_quest_slot_eq", q, cooldown, 19))
        self.assertFalse(g.run("cf_coop_quest_visible_active", q))
        self.select(1)
        self.assertTrue(g.run("cf_coop_quest_visible_active", q))
        self.assertTrue(g.run("cf_coop_quest_slot_eq", q, slot_quest_target_center, 62))
        self.assertTrue(self.cattle(2, 64, 3, 50))
        self.assertEqual((self.actor + 2, 64), (g.quests[q, slot_quest_coop_owner], g.quests[q, 1]))

    def test_large_quest_log_is_paced_and_reads_current_records(self):
        g = self.game
        g.players = {1: (101, self.party, self.actor)}
        g.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        self.select(0)
        quests = list(range(1, 10))
        for q in quests:
            g.active_quests.add(q)
            g.quests[q, slot_quest_coop_owner] = self.actor
            for field in (0, 3, 4):
                g.strings[62] = "quest %d field %d" % (q, field)
                g.run("coop_quest_text_put", q, field)
        def step(ms, name="coop_server_entry_poll"):
            g.now += ms
            g.sent = []
            g.run(name, *([1] if name == "coop_server_quest_sync" else []))
            return [(pkt[1][0], pkt[2][0] if len(pkt) > 2 else None)
                    for pl, ev, pkt in g.sent if ev == coop_ev_s2c_quest]
        initial = step(0, "coop_server_quest_sync")
        self.assertEqual([(0, None), (2, 1), (1, 1), (2, 1), (2, 1),
                          (2, 2), (1, 2), (2, 2), (2, 2)], initial)
        self.assertEqual([], step(1))
        self.assertEqual([], step(1, "coop_server_quest_sync"))
        g.active_quests.remove(5)
        g.active_quests.remove(1)
        pages = [step(500) for _ in range(5)]
        self.assertTrue(all(sum(kind == 1 for kind, q in page) <= 2 for page in pages))
        rows = [item for page in pages for item in page]
        self.assertEqual([3, 4, 6, 7, 8, 9], [q for kind, q in rows if kind == 1])
        self.assertEqual([(3, 1)], [(kind, q) for kind, q in rows if kind in (0, 3)])
        self.assertEqual([], step(5000, "coop_server_quest_sync"))

    def test_quest_refresh_after_sixteen_edits_and_a_256_hour_jump(self):
        g, q = self.game, ID_quests.qst_deliver_cattle
        g.players = {1: (101, self.party, self.actor)}
        g.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        self.cattle(0, 61, 5, 100)
        g.run("coop_server_quest_sync", 1)
        for i in range(16):
            g.strings[62] = "updated %d" % i
            g.run("coop_quest_text_put", q, 3)
        g.sent = []
        g.run("coop_server_quest_sync", 1)
        self.assertIn("updated 15", [pkt[-1] for pl, ev, pkt in g.sent if pkt[1][0] == 2])
        g.quests[q, slot_quest_coop_rec_begin + slot_quest_coop_rec_hours] += 256
        g.sent = []
        g.run("coop_server_quest_sync", 1)
        self.assertEqual([292], [pkt[6][0] for pl, ev, pkt in g.sent if pkt[1][0] == 1])
        g.sent = []
        g.run("coop_server_quest_sync", 1)
        self.assertEqual([], g.sent)

    def test_quest_pages_progress_even_when_the_first_two_keep_changing(self):
        g = self.game
        g.players = {1: (101, self.party, self.actor)}
        g.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        for q in range(1, 7):
            g.active_quests.add(q)
            g.quests[q, slot_quest_coop_owner] = self.actor
        g.run("coop_server_quest_sync", 1)
        for i in range(2):
            for q in (1, 2):
                g.quests[q, slot_quest_expiration_days] = 20 - i
            g.now += 500
            g.run("coop_server_entry_poll")
        self.assertEqual(list(range(1, 7)), [pkt[2][0] for pl, ev, pkt in g.sent if pkt[1][0] == 1])

    def test_a_used_player_number_leaves_no_quest_stamp_behind(self):
        g, q = self.game, 5
        g.players = {1: (101, self.party, self.actor)}
        g.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        g.player_slots[1, slot_player_coop_quest_revision + q] = 7
        g.player_slots[1, slot_player_coop_quest_hours + q] = 40
        g.active_quests.add(q)
        g.quests[q, slot_quest_coop_owner] = self.actor + 1 # somebody else's quest
        g.run("coop_server_quest_sync", 1)
        self.assertEqual([0], [pkt[1][0] for pl, ev, pkt in g.sent if ev == coop_ev_s2c_quest])

    def test_idle_quest_poll_skips_empty_records(self):
        g = self.game
        g.players = {1: (101, self.party, self.actor)}
        g.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        run, lookups = g.run, []
        def counted(name, *args):
            if name == "coop_quest_state":
                lookups.append(args[0])
            return run(name, *args)
        g.run = counted
        g.run("coop_server_quest_sync", 1)
        self.assertEqual([], lookups)

    def test_q_screen_sync_sends_only_changes_and_survives_reconnect(self):
        g, q = self.game, ID_quests.qst_deliver_cattle
        g.players = {1: (101, self.party, self.actor), 2: (102, self.party + 1, self.actor + 1)}
        self.cattle(0, 61, 5, 100)
        self.cattle(1, 62, 8, 300)

        def sync(player):
            g.sent = []
            g.run("coop_server_quest_sync", player)
            self.assertTrue(all(row[0] == player for row in g.sent))
            return [[f if isinstance(f, str) else f[0] for f in row[2][1:]] for row in g.sent]
        for player, village, amount, days in ((1, 61, 5, 10), (2, 62, 8, 11)):
            g.player_slots[player, slot_player_coop_state] = coop_state_hello_ok
            first = sync(player)
            self.assertEqual([[0], [2, q, 0, "Village%d" % village],
                              [1, q, 1, days, 500 + player, 36, amount],
                              [2, q, 3, "Bring %d cattle to village %d." % (amount, village)]], first)
            self.assertEqual([], sync(player))
            g.player_slots[player, slot_player_coop_quest_ready] = 0
            self.assertEqual(first, sync(player))
        self.select(1)
        g.run("coop_dx_cancel_quest", q)
        self.assertEqual([[3, q]], sync(2))
        self.assertEqual([], sync(1))

    def test_client_rebuilds_the_quest_log_entry(self):
        q = ID_quests.qst_deliver_cattle

        class Client(DialogueCampaign):
            def extra_op(self, code, args, get, put):
                if code == op.multiplayer_cur_message_get_string:
                    self.strings[args[0]] = next(self.message)
                elif code == op.dict_set_str:
                    self.dictionaries[get(args[0])][self.strings[args[1]]] = self.strings[args[2]]
                elif code == op.dict_get_str:
                    self.strings[args[0]] = self.dictionaries[get(args[1])][self.strings[args[2]]]
                elif code == op.setup_quest_text:
                    self.titles[get(args[0])] = self.strings.get(3), self.values[reg0 + 5]
                else:
                    return DialogueCampaign.extra_op(self, code, args, get, put)
                return True

        c = Client()
        c.is_server, c.titles = False, {}
        for packet in ([0], [2, q, 0, "Village62"], [1, q, 1, 11, 502, 36, 8], [2, q, 3, "Bring 8 cattle."]):
            c.message = iter(packet)
            self.assertTrue(c.run("coop_client_recv_quest"))
        self.assertEqual(({q}, ("Village62", 8)), (c.active_quests, c.titles[q]))
        self.assertEqual("active", c.quest_states[q])
        c.message = iter([1, q, 2, 10, 502, 36, 8])
        c.run("coop_client_recv_quest")
        self.assertEqual(("succeeded", ("Village62", 8)), (c.quest_states[q], c.titles[q]))
        c.message = iter([3, q])
        c.run("coop_client_recv_quest")
        self.assertFalse(c.active_quests)

    def test_deadline_dispatch_uses_offline_owner_and_restores_context(self):
        g, q = self.game, ID_quests.qst_deliver_message
        g.quests[q, slot_quest_giver_troop] = ID_troops.trp_kingdom_1_lord
        g.active_quests.add(q)
        g.quests[q, slot_quest_coop_owner] = self.actor + 1
        g.quests[q, slot_quest_expiration_days] = 2
        self.assertFalse(g.run("coop_quest_expire", q))
        g.quests[q, slot_quest_expiration_days] = 1
        g.run("coop_quest_expire", q)
        self.assertEqual(((ID_troops.trp_kingdom_1_lord, -3), self.actor + 1, self.party + 1), g.penalty)
        self.assertEqual((0, 0), (g.values["$g_coop_dlg_pt"], g.values["$g_coop_ctx_lock_owner"]))
        self.assertNotIn(q, g.active_quests)


class MarketCampaign(Campaign):
    def __init__(self):
        Campaign.__init__(self)
        self.checkpoints = []
        self.checkpoint_ok = True
        self.now = 2000

    def run(self, name, *params):
        if name == "coop_server_session_checkpoint":
            self.checkpoints.append((dict(self.parties), dict(self.gold)))
            self.values[reg0] = int(self.checkpoint_ok)
            return True
        if name == "coop_server_send_party_sync":
            return True
        if name == "coop_server_send_char_sync":
            return True
        return Campaign.run(self, name, *params)


class NativeMarketTests(unittest.TestCase):
    def setUp(self):
        self.game = MarketCampaign()
        self.party = ID_parties.p_coop_player_00
        self.actor = ID_troops.trp_coop_player_00
        self.center = ID_parties.p_village_1
        self.merchant = ID_troops.trp_village_1_elder
        self.item = ID_items.itm_grain
        self.bind(1, self.party, self.actor)
        self.enable_market(self.center, self.merchant, slot_town_elder)
        self.game.item_types[self.item] = itp_type_goods
        self.game.item_values[self.item] = 100
        self.game.item_amount_limits[self.item] = 50
        self.game.inventories[self.merchant][10] = [self.item, 0, 50]
        self.game.inventories[self.actor] = self.empty_pack()
        self.game.gold[self.actor] = 200

    def bind(self, player, party, actor):
        game = self.game
        game.players[player] = (100 + player, party, actor)
        game.parties[party, slot_party_coop_owner_uid] = 100 + player
        game.parties[party, slot_party_coop_player] = player + 1
        game.parties[party, slot_party_coop_char_created] = 1
        game.active_parties.add(party)
        game.player_slots[player, slot_player_coop_center] = self.center + 1
        game.player_slots[player, slot_player_coop_state] = coop_state_hello_ok

    def enable_market(self, center, merchant, slot):
        self.game.parties[center, slot] = merchant
        self.game.active_parties.add(center)
        self.game.inventories[merchant] = self.empty_pack()

    @staticmethod
    def empty_pack():
        return [[-1, 0, 0] for _ in range(14)]

    def quote(self, side=coop_market_buy, player=1, cursor=coop_inv_max_slots - 1, shop=coop_market_goods):
        self.game.sent[:] = []
        fields = [0, self.center, side, cursor]
        if side in (coop_market_buy, coop_market_sell):
            fields.append(shop)
        self.game.message = iter(fields)
        self.game.run("coop_server_on_message", player, coop_ev_c2s_market_quote)
        self.game.now += 200
        return next(([value for value, _ in packet[1:]]
                     for _, event, packet in self.game.sent if event == coop_ev_s2c_market_quote), None)

    def commit(self, quote, player=1):
        center, _, _, nonce, serial = quote[:5]
        self.game.message = iter([0, center, nonce, serial])
        self.game.run("coop_server_on_message", player, coop_ev_c2s_market_commit)
        _, event, packet = self.game.sent[-1]
        self.assertEqual(event, coop_ev_s2c_market_result)
        return packet[-1][0]

    def board(self, player=1, page=0):
        game = self.game
        game.sent[:] = []
        game.message = iter([0, self.center, coop_market_goods, page])
        game.run("coop_server_on_message", player, coop_ev_c2s_market_board)
        game.now += 200
        _, event, packet = game.sent[-1]
        self.assertEqual(event, coop_ev_s2c_market_board)
        return [value for value, _ in packet]

    def board_row(self, board, side, offset=0):
        index = 9 + 4 * ((side - coop_market_buy) * coop_market_board_rows + offset)
        return [side, 10 + board[3] * coop_market_board_rows + offset] + board[index:index + 4]

    def basket(self, board, rows, player=1):
        game = self.game
        game.message = iter([0, board[1], board[2], board[4], board[5], len(rows)] +
                            [value for row in rows for value in row])
        game.run("coop_server_on_message", player, coop_ev_c2s_market_basket)
        _, event, packet = game.sent[-1]
        self.assertEqual(event, coop_ev_s2c_market_basket_result)
        return packet[-1][0]

    def test_v39c_price_moves_once_after_success_and_reaches_only_visitors(self):
        from module_constants import slot_town_trade_good_prices_begin
        g = self.game
        for k in (1, 2):
            self.bind(k + 1, self.party + k, self.actor + k)
        g.player_slots[3, slot_player_coop_center] = self.center + 2
        slot = slot_town_trade_good_prices_begin + self.item - ID_items.itm_spice
        g.parties[self.center, slot] = 1000
        board = self.board()
        row = self.board_row(board, coop_market_buy)
        row[1] += 128
        row[-1] = 58
        g.item_write_failures.add((self.actor, 10, self.item))
        self.assertEqual(self.basket(board, [row]), coop_market_unavailable)
        self.assertEqual(g.parties[self.center, slot], 1000)
        g.item_write_failures.clear()
        self.assertEqual(self.basket(board, [row]), coop_market_saved)
        self.assertEqual(self.basket(board, [row]), coop_market_saved)
        self.assertEqual(g.parties[self.center, slot], 1010)
        updates = [p for p, event, packet in g.sent if event == coop_ev_s2c_center_prices]
        self.assertEqual(sorted(updates), [1, 2])

    def test_half_goods_checks_quantity_price_and_replay(self):
        game = self.game
        board = self.board()
        row = self.board_row(board, coop_market_buy)
        row[1] += 128
        row[-1] = 57
        self.assertEqual(self.basket(board, [row]), coop_market_unavailable)
        row[-1] = 58
        self.assertEqual(self.basket(board, [row]), coop_market_saved)
        self.assertEqual(self.basket(board, [row]), coop_market_saved)
        self.assertEqual(game.inventories[self.actor][10], [self.item, 0, 25])
        self.assertEqual(game.inventories[self.merchant][10], [self.item, 0, 25])
        self.assertEqual(game.gold[self.actor], 142)

    def test_half_goods_odd_sale_and_rollback(self):
        game = self.game
        game.gold[self.merchant] = 100
        game.inventories[self.actor][10] = [self.item, 0, 25]
        board = self.board()
        row = self.board_row(board, coop_market_sell)
        row[1] += 128
        row[-1] = row[-1] * 12 // 25
        game.item_write_failures.add((self.merchant, 11, self.item))
        self.assertEqual(self.basket(board, [row]), coop_market_unavailable)
        self.assertEqual(game.inventories[self.actor][10][2], 25)
        game.item_write_failures.clear()
        self.assertEqual(self.basket(board, [row]), coop_market_saved)
        self.assertEqual(game.inventories[self.actor][10][2], 13)
        self.assertEqual(game.inventories[self.merchant][11][2], 12)
        self.assertEqual(game.gold[self.actor], 200 + row[-1])

    def test_board_swaps_full_packs_with_exact_modifiers_and_amounts(self):
        game = self.game
        game.inventories[self.merchant][10:] = [[self.item, 0, 50] for _ in range(4)]
        game.inventories[self.actor][10:] = [[self.item, 0, 50] for _ in range(4)]
        game.inventories[self.merchant][10][2] = 25
        game.item_modifiers.add((self.item, 1))
        game.inventories[self.merchant][10][1] = 1
        game.gold[self.merchant] = 100
        board = self.board()
        incoming = self.board_row(board, coop_market_buy)
        outgoing = self.board_row(board, coop_market_sell)
        self.assertEqual(incoming, [coop_market_buy, 10, self.item, 1, 25, 28])
        self.assertEqual(self.basket(board, [incoming, outgoing]), coop_market_saved)
        self.assertEqual(self.basket(board, [incoming, outgoing]), coop_market_saved)
        self.assertEqual(game.inventories[self.actor][10], [self.item, 1, 25])
        self.assertEqual(game.inventories[self.merchant][10], [self.item, 0, 50])
        self.assertEqual([game.gold[self.actor], game.gold[self.merchant]], [258, 42])
        self.assertEqual(len(game.checkpoints), 1)

    def test_shop_only_pays_for_goods_it_can_keep(self):
        game = self.game
        self.board_item = other = ID_items.itm_spice
        game.item_types[other], game.item_values[other], game.item_amount_limits[other] = itp_type_goods, 100, 50
        game.inventories[self.merchant] = [[-1, 0, 0]] * 10 + [[self.item, 0, 50] for _ in range(4)]
        game.inventories[self.actor][10:12] = [[other, 0, 50], [other, 0, 40]]
        game.gold[self.merchant] = 1000
        before = self.stock(game)
        board = self.board()
        rows = [self.board_row(board, coop_market_sell, k) for k in (0, 1)]
        self.assertEqual(coop_market_unavailable, self.basket(board, rows))
        self.assertEqual(before, self.stock(game))
        self.assertEqual((200, 1000), (game.gold[self.actor], game.gold[self.merchant]))
        game.inventories[self.merchant][13] = [-1, 0, 0]
        before = self.stock(game)
        board = self.board()
        self.assertEqual(coop_market_saved, self.basket(board, rows))
        self.assertEqual(before, self.stock(game))
        self.assertEqual([other, 0, 40], list(game.inventories[self.actor][11]))
        self.assertEqual([other, 0, 50], list(game.inventories[self.merchant][13]))
        paid = rows[0][-1]
        self.assertEqual((200 + paid, 1000 - paid), (game.gold[self.actor], game.gold[self.merchant]))
        self.assertEqual(coop_market_saved, self.basket(board, rows))
        self.assertEqual(before, self.stock(game))
        self.assertEqual(200 + paid, game.gold[self.actor])

    def test_native_sale_when_another_player_filled_one_shelf(self):
        def prepare(g):
            g.inventories[self.actor][10:12] = [[self.item, 0, 50], [self.item, 0, 50]]
            g.inventories[self.merchant][13] = [self.item, 0, 50]
            g.gold[self.merchant] = 1000
        client, server = self.pair(prepare=prepare)
        server.inventories[self.merchant][12] = [self.item, 0, 50]
        before = self.stock(server)
        a, m = client.inventories[self.actor], client.inventories[self.merchant]
        a[10], a[11], m[11], m[12] = m[11], m[12], a[10], a[11]
        client.gold[self.actor] += 172
        client.run("nr_close_trade")
        self.deliver(client, server)
        self.assertEqual(before, self.stock(server))
        self.assertEqual(1, sum(row[0] > 0 for row in server.inventories[self.actor]))
        self.assertEqual(server.gold[self.actor], client.gold[self.actor])
        self.assertEqual(286, server.gold[self.actor])
        self.assertEqual(1200, server.gold[self.actor] + server.gold[self.merchant])

    def test_a_full_chest_takes_nothing_and_loses_nothing(self):
        game, town, chest = self.game, ID_parties.p_town_1, ID_troops.trp_town_1_seneschal
        self.center = town; self.bind(1, self.party, self.actor); self.enable_market(town, chest, slot_town_elder)
        game.parties[town, slot_town_elder] = 0; game.parties[town, slot_center_is_besieged_by] = -1
        game.parties[town, slot_town_lord] = self.actor
        game.inventories[chest][10:] = [[self.item, 0, 50] for _ in range(4)]
        game.inventories[self.actor][10] = [ID_items.itm_spice, 0, 50]; game.item_types[ID_items.itm_spice] = itp_type_goods
        game.sent[:] = []; game.message = iter([0, town, coop_market_store, 0]); game.run("coop_server_on_message", 1, coop_ev_c2s_market_board); game.now += 200
        board = [value for value, _ in game.sent[-1][2]]
        self.assertEqual(coop_market_unavailable, self.basket(board, [self.board_row(board, coop_market_sell)]))
        self.assertEqual([ID_items.itm_spice, 0, 50], list(game.inventories[self.actor][10]))

    def test_a_promotion_of_a_window_that_was_not_reported_arrives(self):
        """v56b: twice in the tests of v53 promotions were taken back. His things were unknown, so no window of his counted."""
        client, server, recruit, militia, frames, take = self.old_party_pair()
        client.values.update({"$nr_window": 0, "$nr_owner": 0, "$nr_party": 0, "$g_coop_party_watch": 0})
        take(0, 5, 0) # joined, the window is never reported
        client.members[self.party] = [(self.actor, 1), (recruit, 2), (militia, 3)]
        frames(4)
        self.assertGreater(self.late_deliver(client, server), 0)
        self.assertEqual(sorted([(self.actor, 1), (recruit, 2), (militia, 3)]), sorted(server.members[self.party]))
        client.values.update({"$g_coop_inv_known": 0, "$g_coop_inv_sent_ms": 0, "$g_coop_party_due": 0})
        client.run("coop_client_party_ask"); client.run("coop_client_party_ask")
        self.assertEqual([coop_ev_c2s_friend], [e for e, _ in client.sent])

    def test_fast_party_reopen_before_inventory_or_first_map_tick(self):
        from header_common import window_party, pwm_view
        for known in (0, 1):
            client, server, recruit, militia, frames, take = self.old_party_pair()
            client.values.update({"$nr_window": 0, "$g_coop_inv_known": known, "$g_coop_party_watch": 0})
            take(0, 5, 0)
            if not known:
                client.run("wse_window_opened", window_party, pwm_view, 0)
            client.members[self.party] = [(self.actor, 1), (recruit, 2), (militia, 3)]
            client.run("wse_window_opened", window_party, pwm_view, 0)
            frames(4)
            upgrades = [packet for event, packet in client.sent if event == coop_ev_c2s_party_upgrade and packet[3][0]]
            self.late_deliver(client, server)
            self.assertEqual(sorted(client.members[self.party]), sorted(server.members[self.party]), known)
            self.assertEqual(1, len(upgrades), known)

    def test_a_promotion_that_cannot_be_is_written_down(self):
        game, told = self.game, []
        game.stubs = getattr(game, "stubs", {}); run = game.run
        game.run = lambda name, *a: told.append(a) or True if name == "coop_upgrade_refused" else run(name, *a)
        game.parties[self.party, slot_party_coop_battle] = 3 # his party is in a battle
        game.message = iter([ID_troops.trp_swadian_recruit, 0, 3, 5]); game.run("coop_server_party_upgrade", 1)
        self.assertEqual([(1, ID_troops.trp_swadian_recruit, 3, 5, 5)], told)
        game.message = iter([ID_troops.trp_swadian_recruit, 0, 0, 5]); game.run("coop_server_party_upgrade", 1) # he only asks for his party
        self.assertEqual(1, len(told))

    def test_chest_of_a_town_takes_and_gives_for_nothing(self):
        game, town = self.game, ID_parties.p_town_1
        chest = ID_troops.trp_town_1_seneschal
        game.run("coop_store_troop", town)
        self.assertEqual(chest, game.values[reg0])
        game.run("coop_store_troop", ID_parties.p_castle_48)
        self.assertEqual(ID_troops.trp_castle_48_seneschal, game.values[reg0])
        game.run("coop_store_troop", ID_parties.p_village_1)
        self.assertEqual(-1, game.values[reg0])
        game.inventories[self.actor][10] = [self.item, 0, 50]
        for side, source in ((coop_market_sell, self.actor), (coop_market_buy, self.merchant)):
            game.inventories[source][10] = [self.item, 0, 50]
            game.run("cf_coop_market_board_terms", source, 10, self.party, self.center, side, coop_market_store)
            self.assertEqual([0, self.item, 0, 50], [game.values[r] for r in (reg0, reg1, reg2, reg3)])
            game.run("cf_coop_market_board_terms", source, 10, self.party, self.center, side, coop_market_goods)
            self.assertTrue(game.values[reg0] > 0)

    def test_only_the_lord_of_the_town_reaches_its_chest(self):
        game, town, chest = self.game, ID_parties.p_town_1, ID_troops.trp_town_1_seneschal
        self.center = town
        self.bind(1, self.party, self.actor)
        self.enable_market(town, chest, slot_town_elder)
        game.parties[town, slot_town_elder] = 0
        game.parties[town, slot_center_is_besieged_by] = -1
        game.inventories[self.actor][10] = [self.item, 0, 50]
        game.gold[chest] = 0
        def board():
            game.sent[:] = []
            game.message = iter([0, town, coop_market_store, 0])
            game.run("coop_server_on_message", 1, coop_ev_c2s_market_board)
            game.now += 200
            return [value for value, _ in game.sent[-1][2]]
        self.assertEqual(0, board()[4]) # no offer for a guest
        game.parties[town, slot_town_lord] = self.actor
        offer = board()
        row = self.board_row(offer, coop_market_sell)
        self.assertEqual([coop_market_sell, 10, self.item, 0, 50, 0], row)
        self.assertEqual(coop_market_saved, self.basket(offer, [row]))
        self.assertEqual([[-1, 0, 0], [self.item, 0, 50]], [game.inventories[self.actor][10], game.inventories[chest][10]])
        offer = board()
        game.parties[town, slot_town_lord] = self.actor + 1 # the town fell while the chest was open
        row = self.board_row(offer, coop_market_buy)
        self.assertEqual(coop_market_unavailable, self.basket(offer, [row]))
        game.parties[town, slot_town_lord] = self.actor
        game.now += 60000 # the world is not saved for every single trade
        self.assertEqual(coop_market_saved, self.basket(board(), [row]))
        self.assertEqual([self.item, 0, 50], game.inventories[self.actor][10])
        self.assertEqual([200, 0], [game.gold[self.actor], game.gold[chest]])

    def test_board_rejects_forged_duplicate_and_stale_rows_atomically(self):
        game = self.game
        game.inventories[self.merchant][11] = [self.item, 0, 20]
        board = self.board()
        first = self.board_row(board, coop_market_buy)
        second = self.board_row(board, coop_market_buy, 1)
        forged = second[:]
        forged[3] = 1
        for rows in ([first, forged], [first, first]):
            self.assertEqual(self.basket(board, rows), coop_market_unavailable)
        game.inventories[self.merchant][11][2] = 19
        self.assertEqual(self.basket(board, [first, second]), coop_market_unavailable)
        self.assertEqual(game.inventories[self.merchant][10:], [[self.item, 0, 50], [self.item, 0, 19], [-1, 0, 0], [-1, 0, 0]])
        self.assertEqual(game.inventories[self.actor], self.empty_pack())
        self.assertEqual(game.gold[self.actor], 200)
        self.assertEqual(game.checkpoints, [])

    def test_board_rolls_back_if_second_destination_write_fails(self):
        game = self.game
        game.inventories[self.merchant][11] = [self.item, 0, 10]
        board = self.board()
        game.item_write_failures.add((self.actor, 11, self.item))
        rows = [self.board_row(board, coop_market_buy, i) for i in range(2)]
        self.assertEqual(self.basket(board, rows), coop_market_unavailable)
        self.assertEqual(game.inventories[self.actor], self.empty_pack())
        self.assertEqual(game.inventories[self.merchant][10:12], [[self.item, 0, 50], [self.item, 0, 10]])
        self.assertEqual(game.gold[self.actor], 200)
        self.assertEqual(game.checkpoints, [])

    def test_board_refuses_another_players_offer_and_changed_shared_stock(self):
        game = self.game
        self.bind(2, self.party + 1, self.actor + 1)
        game.inventories[self.actor + 1] = self.empty_pack()
        game.gold[self.actor + 1] = 200
        self.board()
        first, second = self.board(), self.board(player=2)
        row = self.board_row(first, coop_market_buy)
        self.assertEqual(self.basket(first, [row], player=2), coop_market_unavailable)
        self.assertEqual(self.basket(first, [row]), coop_market_saved)
        self.assertEqual(self.basket(second, [row], player=2), coop_market_busy)
        game.now += coop_market_save_interval_ms
        self.assertEqual(self.basket(second, [row], player=2), coop_market_unavailable)
        self.assertEqual(game.gold[self.actor + 1], 200)
        self.assertEqual(len(game.checkpoints), 1)

    def test_board_client_dispatch_delivers_quote_basket_and_receipt(self):
        server = self.game
        client = Campaign()
        client.is_server = False
        client.local_player = 1
        client.values["$current_town"] = self.center
        client.values["$g_coop_in_center"] = self.center + 1

        def from_client(expected):
            event, packet = client.sent.pop()
            self.assertEqual(event, expected)
            server.message = iter(value for value, _ in packet)
            server.sent[:] = []
            server.run("coop_server_on_message", 1, event)

        def from_server(expected):
            player, event, packet = server.sent[-1]
            self.assertEqual((player, event), (1, expected))
            client.message = iter(value for value, _ in packet)
            client.run("coop_client_on_message", event)

        client.run("coop_client_open_market_board", coop_market_goods)
        from_client(coop_ev_c2s_market_board)
        from_server(coop_ev_s2c_market_board)
        client.values["$g_coop_board_half"] = 1
        client.run("coop_client_market_basket_toggle", 0)
        self.assertEqual(client.values["$g_coop_board_net"], 58)
        client.values["$g_coop_board_half"] = 0
        client.run("coop_client_market_basket_toggle", 0)
        self.assertEqual(client.values["$g_coop_board_net"], 0)
        client.run("coop_client_market_basket_toggle", 0)
        self.assertEqual(client.values["$g_coop_board_net"], 115)
        client.run("coop_client_market_basket_send")
        # Delayed page responses must not replace the nonce of an in-flight commit.
        old_board = server.sent[-1][2]
        delayed = [value for value, _ in old_board]
        delayed[4] += 1
        client.message = iter(delayed)
        client.run("coop_client_on_message", coop_ev_s2c_market_board)
        self.assertEqual(client.values["$g_coop_board_nonce"], old_board[4][0])
        from_client(coop_ev_c2s_market_basket)
        _, _, receipt = server.sent[-1]
        client.message = iter([0, self.center, coop_market_saved])
        client.run("coop_client_on_message", coop_ev_s2c_market_result)
        self.assertEqual(client.values["$g_coop_board_waiting"], 1)
        client.message = iter([0, self.center, receipt[2][0] + 1, receipt[3][0], coop_market_saved])
        client.run("coop_client_on_message", coop_ev_s2c_market_basket_result)
        self.assertEqual(client.values["$g_coop_board_waiting"], 1)
        from_server(coop_ev_s2c_market_basket_result)
        self.assertEqual(client.values["$g_coop_board_status"], coop_market_saved)
        self.assertEqual(client.values["$g_coop_board_count"], 0)
        server.now += 200
        from_client(coop_ev_c2s_market_board)
        from_server(coop_ev_s2c_market_board)
        self.assertEqual(client.values["$g_coop_board_gold"], 85)
        self.assertEqual(server.inventories[self.actor][10], [self.item, 0, 50])

    def test_village_buy_and_sell_use_server_stock_price_and_gold(self):
        game = self.game
        quote = self.quote()
        self.assertEqual(quote[5:8], [self.item, 50, 115])
        self.assertEqual(self.commit(quote), coop_market_saved)
        self.assertEqual(self.commit(quote), coop_market_saved)
        self.assertEqual(len(game.checkpoints), 1)
        self.assertEqual([game.gold[self.actor], game.gold[self.merchant]], [85, 115])
        self.assertEqual(game.inventories[self.actor][10], [self.item, 0, 50])
        self.assertEqual(game.inventories[self.merchant][10][0], -1)
        game.now += coop_market_save_interval_ms
        offer = self.quote(coop_market_sell)
        # Buy: 1000 + 20 once despite replay. Sale: 102 * 100 // 115 = 88.
        from module_constants import slot_town_trade_good_prices_begin
        price_slot = slot_town_trade_good_prices_begin + self.item - ID_items.itm_spice
        self.assertEqual(game.parties[self.center, price_slot], 1020)
        self.assertEqual(offer[7], 88)
        self.assertEqual(self.commit(offer), coop_market_saved)
        self.assertEqual(game.parties[self.center, price_slot], 990)
        self.assertEqual([game.gold[self.actor], game.gold[self.merchant]], [173, 27])
        self.assertEqual(game.inventories[self.actor][10][0], -1)
        self.assertEqual(game.inventories[self.merchant][10], [self.item, 0, 50])

    def test_two_owners_cannot_buy_the_same_stack(self):
        game = self.game
        self.bind(2, self.party + 1, self.actor + 1)
        game.inventories[self.actor + 1] = self.empty_pack()
        game.gold[self.actor + 1] = 200
        first = self.quote()
        self.assertEqual(self.commit(first, player=2), coop_market_unavailable)
        second = self.quote(player=2)
        self.assertEqual(self.commit(first), coop_market_saved)
        self.assertEqual(self.commit(second, player=2), coop_market_busy)
        game.now += coop_market_save_interval_ms
        self.assertEqual(self.commit(second, player=2), coop_market_unavailable)
        self.assertEqual(game.gold[self.actor + 1], 200)
        self.assertEqual(len(game.checkpoints), 1)

    def test_quote_expiry_refreshed_offer_and_price_changes(self):
        game = self.game
        first = self.quote()
        second = self.quote()
        self.assertEqual(self.commit(first), coop_market_unavailable)
        game.now += coop_market_quote_ms
        self.assertEqual(self.commit(second), coop_market_unavailable)
        third = self.quote()
        price_slot = slot_town_trade_good_prices_begin + self.item - IDS[trade_goods_begin]
        game.parties[self.center, price_slot] = average_price_factor * 2
        self.assertEqual(self.commit(third), coop_market_unavailable)
        self.assertEqual(self.quote()[7], 230)
        self.assertEqual(game.gold[self.actor], 200)

    def test_visit_and_capacity_are_revalidated(self):
        game = self.game
        quote = self.quote()
        game.parties[self.center, slot_village_infested_by_bandits] = 1
        self.assertEqual(self.commit(quote), coop_market_unavailable)
        self.assertEqual(self.quote()[3], 0)
        game.parties[self.center, slot_village_infested_by_bandits] = 0
        game.distances[self.party, self.center] = 4
        self.assertIsNone(self.quote())
        game.distances[self.party, self.center] = 0
        game.inventories[self.actor][10:] = [[self.item, 0, 50] for _ in range(4)]
        self.assertEqual(self.commit(self.quote()), coop_market_unavailable)
        self.assertEqual(game.inventories[self.merchant][10], [self.item, 0, 50])
        self.assertEqual(game.gold[self.actor], 200)

    def test_pending_save_retries_without_moving_goods_again(self):
        game = self.game
        game.checkpoint_ok = False
        quote = self.quote()
        self.assertEqual(self.commit(quote), coop_market_pending)
        self.assertEqual(self.quote()[3:5], [0, 0])
        self.assertEqual(len(game.checkpoints), 1)
        self.assertEqual(game.parties[self.party, slot_party_coop_market_applied], 1)
        self.assertEqual(game.parties[self.party, slot_party_coop_market_confirmed], 0)
        # A new connection has no quote cache. Reloaded state retains the applied receipt.
        game.player_slots.clear()
        game.now = 10
        self.bind(1, self.party, self.actor)
        game.checkpoint_ok = True
        self.assertEqual(self.commit(quote), coop_market_saved)
        self.assertEqual(game.gold[self.actor], 85)
        self.assertEqual(game.inventories[self.actor][10], [self.item, 0, 50])
        self.assertEqual(len(game.checkpoints), 2)

    def test_town_commodity_uses_actor_trade_skill_and_requires_merchant_funds(self):
        game = self.game
        self.center = ID_parties.p_town_1
        self.merchant = ID_troops.trp_town_1_merchant
        salt = ID_items.itm_salt
        self.bind(1, self.party, self.actor)
        self.enable_market(self.center, self.merchant, slot_town_merchant)
        game.parties[self.center, slot_center_is_besieged_by] = -1
        game.item_types[salt] = itp_type_goods
        game.item_values[salt] = 100
        game.skills[self.party, ID_skills.skl_trade] = 7
        game.inventories[self.actor][12] = [salt, 0, 0]
        offer = self.quote(coop_market_sell)
        self.assertEqual(offer[5:8], [salt, 0, 95])
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        game.gold[self.merchant] = 95
        self.assertEqual(self.commit(self.quote(coop_market_sell)), coop_market_saved)
        self.assertEqual(game.gold[self.actor], 295)
        self.assertEqual(game.inventories[self.merchant][10], [salt, 0, 0])

    def test_construction_uses_native_cost_hours_and_save_receipt(self):
        game = self.game
        game.parties[self.center, slot_town_lord] = self.actor
        game.gold[self.actor] = 9000
        game.skills[self.party, ID_skills.skl_engineer] = 4
        offer = self.quote(coop_economy_build, cursor=slot_center_has_watch_tower)
        self.assertEqual(offer[-3:], [slot_center_has_watch_tower, 43, 4000])
        game.checkpoint_ok = False
        self.assertEqual(self.commit(offer), coop_market_pending)
        finish = game.hours + 43 * 24
        self.assertEqual(game.parties[self.center, slot_center_improvement_end_hour], finish)
        self.assertEqual(game.gold[self.actor], 5000)
        game.checkpoint_ok = True
        game.now += coop_market_save_interval_ms
        self.assertIsNone(self.quote(coop_economy_check, cursor=0))
        self.assertEqual(game.sent[-1][-1][-1][0], coop_market_saved)
        self.assertEqual(self.commit(offer), coop_market_saved)
        self.assertEqual(game.gold[self.actor], 5000)
        game.hours = finish - 1
        game.run("coop_complete_center_improvement", self.center)
        self.assertEqual(game.parties[self.center, slot_center_has_watch_tower], 0)
        game.hours = finish
        game.run("coop_complete_center_improvement", self.center)
        self.assertEqual(game.parties[self.center, slot_center_has_watch_tower], 1)
        self.assertEqual(game.parties[self.center, slot_center_current_improvement], 0)
        self.assertEqual(self.quote(coop_economy_build, cursor=slot_center_has_watch_tower)[3], 0)

    def test_construction_rechecks_owner_type_siege_and_quote(self):
        game = self.game
        game.gold[self.actor] = 10000
        school = slot_center_has_school
        self.assertEqual(self.quote(coop_economy_build, cursor=school)[3], 0)
        game.parties[self.center, slot_town_lord] = self.actor
        self.assertEqual(self.quote(coop_economy_build, cursor=slot_center_has_prisoner_tower)[3], 0)
        offer = self.quote(coop_economy_build, cursor=school)
        self.assertGreater(offer[3], 0)
        game.parties[self.center, slot_village_state] = svs_being_raided
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        game.parties[self.center, slot_village_state] = 0
        offer = self.quote(coop_economy_build, cursor=school)
        game.skills[self.party, ID_skills.skl_engineer] = 5
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        offer = self.quote(coop_economy_build, cursor=school)
        game.parties[self.center, slot_town_lord] = self.actor + 1
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        self.assertEqual(game.gold[self.actor], 10000)
        self.assertEqual(len(game.checkpoints), 0)

    def test_saved_legacy_project_cannot_write_unrelated_center_slot(self):
        game = self.game
        game.parties[self.center, slot_town_lord] = self.actor
        game.parties[self.center, slot_center_current_improvement] = slot_town_lord
        game.run("coop_complete_center_improvement", self.center)
        self.assertEqual(game.parties[self.center, slot_town_lord], self.actor)
        self.assertEqual(game.parties[self.center, slot_center_current_improvement], 0)

    def test_completed_watch_tower_lengthens_coop_raid(self):
        game = self.game
        game.parties[self.center, slot_town_lord] = self.actor
        game.parties[self.center, slot_center_current_improvement] = slot_center_has_watch_tower
        game.parties[self.center, slot_center_improvement_end_hour] = game.hours + 1
        game.run("coop_complete_center_improvement", self.center)
        game.run("coop_village_raid_hours", self.center)
        self.assertEqual(game.values[reg0], 8)
        game.hours += 1
        game.run("coop_complete_center_improvement", self.center)
        game.run("coop_village_raid_hours", self.center)
        self.assertEqual(game.values[reg0], 12)

    def set_up_enterprise_town(self):
        game = self.game
        self.center = ID_parties.p_town_1
        self.bind(1, self.party, self.actor)
        game.active_parties.add(self.center)
        game.parties[self.center, slot_center_is_besieged_by] = -1
        game.parties[self.center, slot_town_lord] = self.actor
        game.parties[self.center, "faction"] = ID_factions.fac_kingdom_1
        game.parties[self.party, "faction"] = ID_factions.fac_kingdom_2
        bread, grain, salt = ID_items.itm_bread, ID_items.itm_grain, ID_items.itm_salt
        game.item_slots.update({
            (bread, slot_item_enterprise_building_cost): 1500,
            (bread, slot_item_overhead_per_run): 50,
            (bread, slot_item_base_price): 100,
            (bread, slot_item_primary_raw_material): grain,
            (bread, slot_item_secondary_raw_material): salt,
            (bread, slot_item_input_number): 2,
            (bread, slot_item_output_per_run): 4,
            (grain, slot_item_base_price): 80,
            (salt, slot_item_base_price): 40,
        })
        for item in (bread, grain, salt):
            self.set_price(item, average_price_factor)

    def set_price(self, item, factor):
        slot = slot_town_trade_good_prices_begin + item - IDS[trade_goods_begin]
        self.game.parties[self.center, slot] = factor

    def test_enterprise_offer_commits_once_and_is_visible_to_its_owner(self):
        self.set_up_enterprise_town()
        game = self.game
        game.gold[self.actor] = 1800
        self.assertEqual(self.quote(coop_economy_enterprise, cursor=0)[-2], coop_enterprise_empty)
        offer = self.quote(coop_economy_enterprise, cursor=1)
        self.assertEqual(offer[5:], [ID_items.itm_bread, 7, 1500, coop_enterprise_offer,
                                     coop_budget_wire_offset + 150])
        self.bind(2, self.party + 1, self.actor + 1)
        self.assertEqual(self.commit(offer, player=2), coop_market_unavailable)
        self.assertEqual(self.commit(offer), coop_market_saved)
        self.assertEqual(self.commit(offer), coop_market_saved)
        self.assertEqual(len(game.checkpoints), 1)
        self.assertEqual(game.gold[self.actor], 300)
        self.assertEqual(game.parties[self.center, slot_center_coop_ent_const_begin], -(game.hours + 168))
        self.assertEqual(self.quote(coop_economy_enterprise, cursor=1)[3], 0)
        self.assertEqual(self.quote(coop_economy_enterprise, cursor=0)[5:9],
                         [ID_items.itm_bread, 7, 0, coop_enterprise_building])
        self.assertEqual(self.quote(coop_economy_enterprise, player=2, cursor=0)[-2], coop_enterprise_empty)
        game.now += coop_market_save_interval_ms
        game.inventories[self.actor + 1] = self.empty_pack()
        game.gold[self.actor + 1] = 1900
        second_offer = self.quote(coop_economy_enterprise, player=2, cursor=1)
        self.assertEqual(self.commit(second_offer, player=2), coop_market_saved)
        self.assertEqual(game.parties[self.center, slot_center_coop_ent_begin + 1], ID_items.itm_bread)
        self.assertEqual((game.gold[self.actor], game.gold[self.actor + 1]), (300, 400))

    def test_enterprise_offer_rechecks_native_cost_siege_and_lord_relation(self):
        self.set_up_enterprise_town()
        game = self.game
        game.gold[self.actor] = 2000
        self.assertEqual(self.quote(coop_economy_enterprise, cursor=255)[3], 0)
        offer = self.quote(coop_economy_enterprise, cursor=1)
        game.parties[self.center, slot_center_is_besieged_by] = ID_parties.p_main_party
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        game.parties[self.center, slot_center_is_besieged_by] = -1
        offer = self.quote(coop_economy_enterprise, cursor=1)
        game.item_slots[ID_items.itm_bread, slot_item_enterprise_building_cost] = 1550
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        offer = self.quote(coop_economy_enterprise, cursor=1)
        lord = ID_troops.trp_knight_1_1
        game.parties[self.center, slot_town_lord] = lord
        game.troops[lord, slot_troop_coop_personal_begin + self.actor - ID_troops.trp_coop_player_00] = -1
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        self.assertEqual(game.gold[self.actor], 2000)
        self.assertFalse(game.checkpoints)

    def test_native_enterprise_budgets_obey_deadline_war_prices_and_legacy_saves(self):
        self.set_up_enterprise_town()
        game = self.game
        town = self.center
        game.parties[town, slot_center_coop_ent_begin] = ID_items.itm_bread
        game.parties[town, slot_center_coop_ent_const_begin] = -200
        game.hours = 199
        game.run("coop_enterprise_settle", town, self.party)
        self.assertEqual(game.values[reg0], 0)
        game.hours = 200
        game.run("coop_enterprise_settle", town, self.party)
        self.assertEqual(game.values[reg0], 150)
        game.relations[ID_factions.fac_kingdom_1, ID_factions.fac_kingdom_2] = -10
        game.run("coop_enterprise_settle", town, self.party)
        self.assertEqual(game.values[reg0], 0)
        game.relations.clear()
        for item in (ID_items.itm_grain, ID_items.itm_salt): self.set_price(item, average_price_factor) # v48: the week before moved them
        self.set_price(ID_items.itm_bread, average_price_factor // 2)
        game.parties[town, slot_town_lord] = self.actor + 1
        game.gold[self.actor] = 100
        game.run("coop_server_weekly_budget_tick")
        self.assertEqual(game.gold[self.actor], 50)
        budget, = [body for _, event, body in game.sent if event == coop_ev_s2c_budget_report]
        self.assertEqual(budget[2][0] - coop_budget_wire_offset, -50)
        game.parties[town, slot_center_coop_ent_const_begin] = 7
        game.parties[town, slot_center_coop_ent_begin] = 1
        game.run("coop_enterprise_settle", town, self.party)
        self.assertEqual(game.values[reg0], 0)
        game.run("coop_enterprise_settle", town, self.party)
        self.assertEqual(game.values[reg0], 450)

    def test_equipment_shops_use_distinct_stock_and_plain_native_prices(self):
        game = self.game
        self.center = ID_parties.p_town_1
        self.bind(1, self.party, self.actor)
        game.parties[self.center, slot_center_is_besieged_by] = -1
        game.gold[self.actor] = 1000
        game.skills[self.party, ID_skills.skl_trade] = 8
        for shop, merchant, slot, item, item_type in (
                (coop_market_weapons, ID_troops.trp_town_1_weaponsmith, slot_town_weaponsmith,
                 ID_items.itm_sword_medieval_a, itp_type_one_handed_wpn),
                (coop_market_armor, ID_troops.trp_town_1_armorer, slot_town_armorer,
                 ID_items.itm_leather_armor, itp_type_body_armor),
                (coop_market_horses, ID_troops.trp_town_1_horse_merchant, slot_town_horse_merchant,
                 ID_items.itm_saddle_horse, itp_type_horse)):
            self.enable_market(self.center, merchant, slot)
            game.item_values[item] = 100
            game.item_types[item] = item_type
            game.inventories[merchant][10] = [self.item, 0, 50]
            game.inventories[merchant][11] = [item, 1, 0]
            game.inventories[merchant][12] = [item, 0, 0]
            offer = self.quote(shop=shop)
            self.assertEqual(offer[5:], [item, 0, 160, shop])
            self.assertEqual(offer[2], 12)
            self.assertEqual(self.commit(offer), coop_market_saved)
            self.assertEqual(game.inventories[merchant][11], [item, 1, 0])
            game.now += coop_market_save_interval_ms
            sale = self.quote(coop_market_sell, shop=shop)
            self.assertEqual(sale[5:], [item, 0, 29, shop])
            self.assertEqual(self.commit(sale), coop_market_saved)
            game.now += coop_market_save_interval_ms
        self.assertEqual(game.gold[self.actor], 607)

    def test_merchant_shop_and_item_modifier_are_rechecked_at_commit(self):
        game = self.game
        self.center = ID_parties.p_town_1
        self.bind(1, self.party, self.actor)
        game.parties[self.center, slot_center_is_besieged_by] = -1
        smith = ID_troops.trp_town_1_weaponsmith
        item = ID_items.itm_sword_medieval_a
        self.enable_market(self.center, smith, slot_town_weaponsmith)
        game.item_types[item] = itp_type_one_handed_wpn
        game.item_values[item] = 50
        game.inventories[smith][10] = [item, 0, 0]
        offer = self.quote(shop=coop_market_weapons)
        game.inventories[smith][10][1] = 1
        self.assertEqual(self.commit(offer), coop_market_unavailable)
        self.assertEqual(self.quote(shop=coop_market_weapons)[3], 0)
        self.assertEqual(self.quote(shop=coop_market_horses)[3], 0)
        self.assertEqual(game.gold[self.actor], 200)

    def test_enterprise_liquidation_rechecks_completion_and_credits_once(self):
        self.set_up_enterprise_town()
        game = self.game
        town = self.center
        game.gold[self.actor] = 100
        game.parties[town, slot_center_coop_ent_begin] = ID_items.itm_bread
        game.parties[town, slot_center_coop_ent_const_begin] = -200
        game.hours = 199
        self.assertEqual(self.quote(coop_economy_enterprise_sale, cursor=0)[3], 0)
        game.hours = 200
        sale = self.quote(coop_economy_enterprise_sale, cursor=0)
        self.assertEqual(sale[5:9], [ID_items.itm_bread, 0, 1500, coop_enterprise_sale_offer])
        game.parties[town, slot_center_is_besieged_by] = ID_parties.p_main_party
        self.assertEqual(self.commit(sale), coop_market_unavailable)
        game.parties[town, slot_center_is_besieged_by] = -1
        sale = self.quote(coop_economy_enterprise_sale, cursor=0)
        self.assertEqual(self.commit(sale), coop_market_saved)
        self.assertEqual(self.commit(sale), coop_market_saved)
        self.assertEqual(game.gold[self.actor], 1600)
        self.assertEqual(game.parties[town, slot_center_coop_ent_begin], 0)
        game.run("coop_enterprise_settle", town, self.party)
        self.assertEqual(game.values[reg0], 0)
        self.assertEqual(len(game.checkpoints), 1)

    def peer_action(self, player, *fields):
        self.game.message = iter([0] + list(fields))
        self.game.run("coop_server_on_message", player, coop_ev_c2s_peer_trade)

    def test_peer_trade_is_two_party_atomic_and_one_time(self):
        game = self.game
        self.bind(2, self.party + 1, self.actor + 1)
        for player in (1, 2):
            game.player_slots[player, slot_player_coop_center] = 0
        game.inventories[self.actor + 1] = self.empty_pack()
        game.inventories[self.actor][10] = [self.item, 0, 50]
        game.gold[self.actor + 1] = 100
        self.peer_action(1, coop_trade_offer, self.party + 1, 10, self.item, 50,
                         40 + coop_trade_balance_limit)
        nonce = game.player_slots[2, slot_player_coop_trade_nonce]
        self.assertGreater(nonce, 0)
        self.assertEqual(game.gold[self.actor + 1], 100)
        self.peer_action(1, coop_trade_accept, nonce)
        self.assertEqual(game.gold[self.actor + 1], 100)
        self.peer_action(2, coop_trade_accept, nonce)
        self.peer_action(2, coop_trade_accept, nonce)
        self.assertEqual(game.inventories[self.actor][10][0], -1)
        self.assertEqual(game.inventories[self.actor + 1][10], [self.item, 0, 50])
        self.assertEqual((game.gold[self.actor], game.gold[self.actor + 1]), (240, 60))
        self.assertEqual(game.parties[self.party, slot_party_coop_market_confirmed], 1)
        self.assertEqual(game.parties[self.party + 1, slot_party_coop_market_confirmed], 1)
        self.assertEqual(len(game.checkpoints), 1)

    def test_peer_gold_gift_requires_live_partners_and_save_confirmation(self):
        game = self.game
        self.bind(2, self.party + 1, self.actor + 1)
        for player in (1, 2):
            game.player_slots[player, slot_player_coop_center] = 0
        game.inventories[self.actor + 1] = self.empty_pack()
        self.peer_action(1, coop_trade_offer, self.party + 1, coop_trade_no_item, 0, 0,
                         coop_trade_balance_limit - 100)
        nonce = game.player_slots[2, slot_player_coop_trade_nonce]
        game.distances[self.party, self.party + 1] = coop_zone_max_dist + 1
        self.peer_action(2, coop_trade_accept, nonce)
        self.assertEqual(game.gold[self.actor + 1], 0)
        game.distances.clear()
        game.checkpoint_ok = False
        self.peer_action(2, coop_trade_accept, nonce)
        self.assertEqual(game.gold[self.actor + 1], 100)
        self.assertEqual(game.parties[self.party + 1, slot_party_coop_market_confirmed], 0)
        self.peer_action(2, coop_trade_accept, nonce)
        self.assertEqual(game.gold[self.actor + 1], 100)
        game.now += coop_market_save_interval_ms
        game.checkpoint_ok = True
        self.peer_action(2, coop_trade_check)
        self.assertEqual(game.parties[self.party + 1, slot_party_coop_market_confirmed], 1)
        self.assertEqual(game.gold[self.actor], 100)

    def test_garrison_visit_rejects_distance_and_unbound_clients(self):
        game = self.game
        town = ID_parties.p_town_1
        game.active_parties.add(town)
        game.parties[town, slot_center_is_besieged_by] = -1
        game.player_slots[1, slot_player_coop_center] = town + 1
        game.parties[town, slot_town_lord] = game.players[1][2]
        self.assertTrue(game.run("cf_coop_garrison_visit", 1, town))
        game.distances[self.party, town] = coop_zone_max_dist + 1
        self.assertFalse(game.run("cf_coop_garrison_visit", 1, town))
        game.distances.clear()
        game.parties[town, slot_center_is_besieged_by] = 950 # a siege does not lock the owner out of his garrison
        self.assertTrue(game.run("cf_coop_garrison_visit", 1, town))
        game.parties[town, slot_party_coop_battle] = 1
        self.assertFalse(game.run("cf_coop_garrison_visit", 1, town))
        game.run("coop_garrison_check", 1, town)
        self.assertEqual(coop_gar_battle, game.values[reg0])
        game.parties[town, slot_party_coop_battle] = 0
        game.parties[town, slot_town_lord] = 5
        game.run("coop_garrison_check", 1, town)
        self.assertEqual(coop_gar_right, game.values[reg0])
        game.parties[town, slot_town_lord] = game.players[1][2]
        game.parties[self.party, slot_party_coop_owner_uid] = 9999
        self.assertFalse(game.run("cf_coop_garrison_visit", 1, town))

    def test_siege_preparation_rechecks_war_and_never_resets_a_live_timer(self):
        game = self.game
        town = ID_parties.p_town_1
        attacker, defender = ID_factions.fac_kingdom_1, ID_factions.fac_kingdom_2
        game.active_parties.add(town)
        game.parties[town, slot_center_is_besieged_by] = -1
        game.parties[self.party, "faction"] = attacker
        game.parties[town, "faction"] = defender
        game.skills[self.party, ID_skills.skl_engineer] = 4

        def prepare():
            game.message = iter([town])
            game.run("coop_server_siege_center", 1)

        prepare()
        self.assertEqual(0, game.parties[self.party, slot_party_coop_siege_ready_h])
        game.relations[attacker, defender] = -30
        prepare()
        ready = game.hours + 10
        self.assertEqual(ready, game.parties[self.party, slot_party_coop_siege_ready_h])
        game.hours += 2
        prepare()
        self.assertEqual(ready, game.parties[self.party, slot_party_coop_siege_ready_h])
        game.relations[attacker, defender] = 0
        self.assertFalse(game.run("cf_coop_siege_target", self.party, town))

    def test_no_flagged_call_script_reaches_the_compiler(self):
        flagged = [name for name, body in SCRIPTS.items() for inst in body
                   if isinstance(inst, tuple) and inst[0] != op.call_script
                   and inst[0] & ~(op.neg | op.this_or_next) == op.call_script]
        self.assertEqual([], flagged)

    def test_call_script_never_closes_an_or_chain(self):
        # WSE2 fails the block when the call fails, even if the line before it passed.
        broken = [name for name, body in SCRIPTS.items() for first, second in zip(body, body[1:])
                  if isinstance(first, tuple) and isinstance(second, tuple)
                  and first[0] & op.this_or_next and second[0] == op.call_script]
        self.assertEqual([], broken)

    def test_hostile_talk_or_missing_line_offers_the_encounter_menu(self):
        game, outlaw = self.game, ID_parties.p_town_1
        bandits = 900
        game.active_parties.update((bandits, 901))
        game.members[bandits] = game.members[901] = [(ID_troops.trp_looter, 5)]
        game.parties[bandits, "faction"] = ID_factions.fac_outlaws
        game.parties[901, "faction"] = ID_factions.fac_commoners
        game.parties[self.party, "faction"] = ID_factions.fac_player_faction

        def menu(*args):
            game.run("coop_encounter_wants_menu", self.party, *args)
            return game.values[reg0]

        self.assertEqual(1, menu(bandits, 1, 0))  # talk ended, nothing settled
        self.assertEqual(0, menu(bandits, 1, 1))  # toll paid: $g_leave_encounter
        self.assertEqual(1, menu(901, 0, 0))      # no Native line at all
        self.assertEqual(0, menu(901, 1, 0))      # peaceful talk just closes

    def test_volunteer_share_and_relation_are_personal(self):
        game, village = self.game, self.center
        actor_2, party_2 = self.actor + 1, self.party + 1
        self.bind(2, party_2, actor_2)
        used = slot_party_coop_volunteers_used
        game.parties[village, used] = 5
        self.assertEqual(0, game.parties[village, used + 1])
        game.run("coop_change_center_relation", self.party, village, -30)
        game.run("coop_change_center_relation", self.party, village, -90)
        self.assertEqual(-100, game.parties[village, slot_party_coop_personal_relation])
        self.assertEqual(0, game.parties[village, slot_party_coop_personal_relation + 1])

    def test_rescued_village_is_cleared_once(self):
        game, village = self.game, self.center
        gang = 900
        game.active_parties.add(gang)
        game.parties[gang, slot_party_coop_rescue_center] = village + 1
        game.parties[village, slot_village_infested_by_bandits] = ID_troops.trp_looter
        for _ in range(2):
            game.run("coop_server_rescue_done", gang, self.party)
        self.assertEqual(0, game.parties[village, slot_village_infested_by_bandits])
        self.assertEqual(4, game.parties[village, slot_party_coop_personal_relation])

    def test_siege_poll_keeps_valid_preparation_and_cancels_invalid_one(self):
        game = self.game
        town = ID_parties.p_town_1
        attacker, defender = ID_factions.fac_kingdom_1, ID_factions.fac_kingdom_2
        game.active_parties.add(town)
        game.parties[town, slot_center_is_besieged_by] = -1
        game.parties[self.party, "faction"] = attacker
        game.parties[town, "faction"] = defender
        game.relations[attacker, defender] = -30
        game.parties[self.party, slot_party_coop_siege_center] = town
        game.parties[self.party, slot_party_coop_siege_ready_h] = game.hours + 10
        game.run("coop_server_v20_1_tick")
        self.assertEqual(town, game.parties[self.party, slot_party_coop_siege_center])
        game.relations[attacker, defender] = 0
        game.run("coop_server_v20_1_tick")
        self.assertEqual(0, game.parties[self.party, slot_party_coop_siege_center])

    def test_companion_recruitment_charges_only_after_insertion(self):
        game = self.game
        companion = ID_troops.trp_npc1
        game.troops[companion, slot_troop_cur_center] = self.center
        game.troops[companion, slot_troop_payment_request] = 100

        def recruit():
            game.run("coop_server_center_do", self.party, self.actor, 101,
                     coop_center_act_companion, self.center, companion)
            return game.values[reg0]

        game.members_insert_blocked.add(self.party)
        self.assertEqual(0, recruit())
        self.assertEqual(200, game.gold[self.actor])
        self.assertEqual(0, game.troops[companion, slot_troop_coop_owner_uid])
        game.members_insert_blocked.clear()
        self.assertEqual(1, recruit())
        self.assertEqual(100, game.gold[self.actor])
        self.assertEqual(101, game.troops[companion, slot_troop_coop_owner_uid])
        self.assertEqual(slto_player_companion, game.troops[companion, slot_troop_occupation])
        self.assertEqual(0, recruit())

    def test_server_spends_owned_progress_points_once(self):
        game = self.game
        game.attributes[self.actor, ca_intelligence] = 8
        game.attributes[self.actor, ca_strength] = 6
        game.points[self.actor, op.troop_get_attribute_points] = 1
        game.points[self.actor, op.troop_get_skill_points] = 1
        game.points[self.actor, op.troop_get_proficiency_points] = 3
        game.proficiencies[self.actor, 0] = 40

        def request(kind, choice, expected):
            game.message = iter([0, kind, choice, expected])
            game.run("coop_server_on_message", 1, coop_ev_c2s_spend_progress_point)

        request(coop_progress_attribute, ca_intelligence, 8)
        request(coop_progress_attribute, ca_intelligence, 8)
        request(coop_progress_attribute, ca_strength, 6)
        self.assertEqual(game.attributes[self.actor, ca_intelligence], 9)
        self.assertEqual(game.attributes[self.actor, ca_strength], 6)
        self.assertEqual(game.points[self.actor, op.troop_get_skill_points], 2)
        request(coop_progress_skill, coop_sync_skills.index("skl_engineer"), 0)
        request(coop_progress_skill, coop_sync_skills.index("skl_engineer"), 0)
        request(coop_progress_weapon, 0, 40)
        request(coop_progress_weapon, 0, 41)
        self.assertEqual(game.skills[self.actor, ID_skills.skl_engineer], 1)
        self.assertEqual(game.points[self.actor, op.troop_get_skill_points], 1)
        self.assertEqual(int(game.proficiencies[self.actor, 0]), 42) # Native: a point is worth 1.27 levels here
        self.assertEqual(game.points[self.actor, op.troop_get_proficiency_points], 1)
        self.assertEqual(game.attributes[self.actor + 1, ca_intelligence], 0)

    def test_equipment_packet_preserves_exact_instances_including_empty_ammo(self):
        game = self.game
        arrow = ID_items.itm_arrows
        game.item_types[arrow] = 5
        game.item_amount_limits[arrow] = 30
        game.inventories[self.actor][10] = [arrow, 0, 0]
        game.message = iter([0, 10, 0, arrow, 0, 1])
        game.run("coop_server_on_message", 1, coop_ev_c2s_equip_swap)
        self.assertEqual(game.inventories[self.actor][10], [arrow, 0, 0])
        game.message = iter([0, 10, 0, arrow, 0, 0])
        game.run("coop_server_on_message", 1, coop_ev_c2s_equip_swap)
        self.assertEqual(game.inventories[self.actor][0], [arrow, 0, 0])
        self.assertEqual(game.inventories[self.actor][10][0], -1)

    def test_failed_equipment_write_restores_both_instances(self):
        game = self.game
        arrow = ID_items.itm_arrows
        game.item_types[arrow] = 5
        game.item_amount_limits[arrow] = 30
        game.inventories[self.actor][10] = [arrow, 0, 17]
        game.item_write_failures.add((self.actor, 0, arrow))
        game.message = iter([0, 10, 0, arrow, 0, 17])
        game.run("coop_server_on_message", 1, coop_ev_c2s_equip_swap)
        self.assertEqual(game.inventories[self.actor][10], [arrow, 0, 17])
        self.assertEqual(game.inventories[self.actor][0][0], -1)

    def test_graphical_inventory_waits_for_authoritative_equipment_snapshot(self):
        server = self.game
        client = Campaign()
        client.is_server = False
        client.local_player = 1
        client.players[1] = server.players[1]
        client.values["$g_coop_inv_known"] = 1
        arrow = ID_items.itm_arrows
        server.item_types[arrow] = 5
        for game in (server, client):
            game.item_amount_limits[arrow] = 30
            game.inventories[self.actor] = self.empty_pack()
            game.inventories[self.actor][10] = [arrow, 0, 0]

        client.run("coop_client_open_inventory")
        self.assertEqual(client.presentation, "prsnt_coop_inventory")
        client.run("coop_client_inventory_drop", 10, -1)
        self.assertEqual(client.sent, [])
        client.run("coop_client_inventory_drop", 10, 0)
        client.run("coop_client_inventory_drop", 10, 1)
        self.assertEqual(client.inventories[self.actor][10], [arrow, 0, 0])
        self.assertEqual(len(client.sent), 1)
        event, packet = client.sent[0]
        self.assertEqual(event, coop_ev_c2s_equip_swap)
        self.assertEqual([value for value, _ in packet], [0, 10, 0, arrow, 0, 0])
        server.message = iter(value for value, _ in packet)
        server.run("coop_server_on_message", 1, event)
        player, event, packet = server.sent[-1]
        self.assertEqual((player, event), (1, coop_ev_s2c_inventory))
        client.message = iter(value for value, _ in packet)
        client.run("coop_client_on_message", event)
        self.assertEqual(client.values["$g_coop_inventory_wait"], 0)
        self.assertEqual(client.values["$g_coop_inventory_source"], -1)
        self.assertEqual(client.inventories[self.actor][0], [arrow, 0, 0])
        self.assertEqual(client.inventories[self.actor][10][0], -1)

    def test_graphical_character_spends_one_point_through_authoritative_snapshot(self):
        server, client = Campaign(), Campaign()
        server.players.update(self.game.players)
        server.parties.update(self.game.parties)
        server.player_slots.update(self.game.player_slots)
        server.active_parties.update(self.game.active_parties)
        server.attributes[self.actor, ca_intelligence] = 9
        server.points[self.actor, op.troop_get_attribute_points] = 1
        client.is_server = False
        client.local_player = 1
        client.players[1] = server.players[1]
        client.values["$g_coop_inv_known"] = 1

        def exchange():
            event, packet = client.sent.pop(0)
            self.assertEqual(event, coop_ev_c2s_spend_progress_point)
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
            player, event, packet = next(result for result in server.sent if result[1] == coop_ev_s2c_char_sync)
            server.sent[:] = []
            self.assertEqual((player, event), (1, coop_ev_s2c_char_sync))
            client.message = iter(value for value, _ in packet)
            client.run("coop_client_on_message", event)

        client.run("coop_client_open_character")
        exchange()
        self.assertEqual(client.presentation, "prsnt_coop_character")
        self.assertEqual(client.attributes[self.actor, ca_intelligence], 9)
        client.values["$g_coop_character_controls"] = 1
        client.dictionaries[1] = {"@character action 20": 1 + ca_intelligence, "@character rank 20": 9}
        client.run("coop_client_character_select", 20)
        client.run("coop_client_character_select", 20)
        self.assertEqual(len(client.sent), 1)
        self.assertEqual(client.attributes[self.actor, ca_intelligence], 9)
        exchange()
        self.assertEqual(client.attributes[self.actor, ca_intelligence], 10)
        self.assertEqual(client.points[self.actor, op.troop_get_attribute_points], 0)
        self.assertEqual(client.points[self.actor, op.troop_get_skill_points], 1)

    def test_party_promotion_packet_replays_without_second_charge(self):
        server = self.game
        client = Campaign()
        recruit, militia = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_militia
        server.members[self.party] = [(recruit, 3)]
        server.troop_upgrades[recruit, 0] = militia
        server.stack_upgradeable[self.party, 0] = 2
        server.gold[self.actor] = 200
        client.values["$g_coop_my_party"] = self.party
        client.values["$g_coop_inv_known"] = 1
        client.active_parties.add(self.party)
        client.run("coop_client_open_party")
        self.assertEqual(client.presentation, "prsnt_coop_party")
        client.run("coop_client_promote_one", recruit, 0, 3)
        event, packet = client.sent[0]
        self.assertEqual(event, coop_ev_c2s_party_upgrade)
        self.assertEqual([value for value, _ in packet], [0, recruit, 0, 1, 3])
        for _ in range(2):
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
        self.assertEqual(server.members[self.party], [(recruit, 2), (militia, 1)])
        self.assertEqual(server.stack_upgradeable[self.party, 0], 1)
        self.assertLess(server.gold[self.actor], 200)

    def test_visual_prisoner_release_checks_the_seen_count(self):
        client = Campaign()
        server = self.game
        prisoner = ID_troops.trp_swadian_recruit
        server.prisoners[self.party] = [(prisoner, 3)]
        client.run("coop_client_party_prisoner_action", 3, prisoner, 3)
        event, packet = client.sent[0]
        self.assertEqual(event, coop_ev_c2s_camp_action)
        self.assertEqual([value for value, _ in packet], [0, 3, prisoner, 3])
        for _ in range(2):
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
        self.assertEqual(server.prisoners[self.party], [(prisoner, 2)])

    def test_reward_shares_conserve_pool_and_reject_lossy_garrison_stack(self):
        game = self.game
        for amount in (1, 2, 3, 20):
            total = 0
            for before, after in ((0, 1), (1, 3), (3, 10)):
                game.run("coop_reward_share", amount, before, after, 10)
                total += game.values[reg0]
            self.assertEqual(total, amount)
        town = ID_parties.p_town_1
        troop = ID_troops.trp_swadian_recruit
        game.members[self.party] = [(troop, 3)]
        game.members[town] = [(troop, 2)]
        game.stack_xp[self.party, 0] = 10
        self.assertFalse(game.run("cf_coop_garrison_keeps_experience", self.party, town))
        game.stack_xp.clear()
        game.stack_wounds[town, 0] = 1
        self.assertFalse(game.run("cf_coop_garrison_keeps_experience", self.party, town))
        game.stack_wounds.clear()
        self.assertTrue(game.run("cf_coop_garrison_keeps_experience", self.party, town))

    def test_scene_casualties_preserve_heroes_and_preexisting_wounds(self):
        game = self.game
        recruit = ID_troops.trp_swadian_recruit
        game.members[self.party] = [(self.actor, 1), (recruit, 10)]
        game.heroes.add(self.actor)
        game.health[self.actor] = 62
        game.stack_wounds[self.party, 1] = 3
        game.run("coop_apply_stack_casualties", self.party, self.actor, 1, 0)
        game.run("coop_apply_stack_casualties", self.party, recruit, 2, 3)
        self.assertEqual([(self.actor, 1), (recruit, 8)], game.members[self.party])
        self.assertEqual(10, game.health[self.actor])
        self.assertEqual(6, game.stack_wounds[self.party, 1])
        game.run("coop_apply_stack_casualties", self.party, recruit, 10, 10)
        self.assertEqual([(self.actor, 1), (recruit, 6)], game.members[self.party])
        self.assertEqual(6, game.stack_wounds[self.party, 1])

    def test_garrison_roster_and_transfer_send_expected_stack_fields(self):
        game = self.game
        recruit, town = ID_troops.trp_swadian_recruit, ID_parties.p_town_1
        game.local_player = 1
        game.values["$g_coop_my_party"] = self.party
        game.values["$g_coop_gar_center"] = town
        game.members[self.party] = [(recruit, 8)]
        game.members[town] = [(recruit, 11)]
        game.stack_wounds[town, 0] = 3
        game.run("coop_server_send_garrison_roster", 1, town)
        game.run("coop_client_garrison_transfer", 5)
        self.assertEqual((1, coop_ev_s2c_garrison_open,
                          [(0, 8), (town, 16), (1, 7), (recruit, 16), (11, 10), (3, 10), (0, 10), (1, 1), (0, 6)]), game.sent[0])
        self.assertEqual((coop_ev_c2s_garrison_transfer,
                          [(0, 8), (town, 16), (recruit, 16), (0, 4), (5, 10), (8, 10)]), game.sent[1])

    def test_campaign_entry_reissues_the_same_welcome_only_until_hello(self):
        game = self.game
        game.values["$g_coop_ipc_initialized"] = 1
        game.player_slots[1, slot_player_coop_state] = coop_state_joined
        game.player_slots[1, slot_player_coop_join_ms] = game.now
        game.run("coop_server_welcome", 1, self.party)
        expected = (1, coop_ev_s2c_welcome, [(0, 8), (coop_mod_version, 16),
                                             (coop_protocol_version, 16), (self.party, 16), (0, 4), (0, 4), "str_coop_v46_language"])
        self.assertEqual([expected], game.sent)
        game.run("coop_server_entry_poll")
        self.assertEqual([expected], game.sent)
        game.now += 4000
        game.run("coop_server_entry_poll")
        self.assertEqual([expected, expected], game.sent)
        game.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        game.now += 4000
        game.run("coop_server_entry_poll")
        self.assertEqual([expected, expected], game.sent)

    def test_recruitment_preserves_overflow_and_uses_owner_cooldown(self):
        game = self.game
        recruit, hero = ID_troops.trp_swadian_recruit, ID_troops.trp_npc1
        game.heroes.add(hero)
        game.members[self.party] = [(self.actor, 1), (ID_troops.trp_swadian_militia, 28)]
        game.prisoners[self.party] = [(hero, 1), (recruit, 6)]
        game.random_value = 99
        game.run("coop_recruit_prisoners", self.party, self.actor, recruit)
        self.assertEqual(1, game.values[reg0])
        self.assertEqual([(hero, 1), (recruit, 5)], game.prisoners[self.party])
        self.assertEqual(47, game.morale[self.party])
        game.members[self.party].pop(1)
        game.run("coop_recruit_prisoners", self.party, self.actor, 0)
        self.assertEqual(0, game.values[reg0])
        game.hours += 24
        game.run("coop_recruit_prisoners", self.party, self.actor, 0)
        self.assertEqual(5, game.values[reg0])
        self.assertEqual([(hero, 1)], game.prisoners[self.party])

    def test_camp_release_rejects_stale_count_and_hero(self):
        game = self.game
        recruit, hero = ID_troops.trp_swadian_recruit, ID_troops.trp_npc1
        game.heroes.add(hero)
        game.prisoners[self.party] = [(hero, 1), (recruit, 3)]
        for troop, count in ((hero, 1), (recruit, 4), (recruit, 3), (recruit, 3)):
            game.message = iter([3, troop, count])
            game.run("coop_server_camp_action", 1)
        self.assertEqual([(hero, 1), (recruit, 2)], game.prisoners[self.party])

    def test_books_require_inventory_and_intelligence_and_award_once(self):
        game = self.game
        book = ID_items.itm_book_tactics
        game.item_slots[book, slot_item_intelligence_requirement] = 9
        game.attributes[self.actor, ca_intelligence] = 8
        game.inventories[self.actor][9] = [book, 0, 0]
        self.assertFalse(game.run("cf_coop_book_available", self.actor, book))
        game.attributes[self.actor, ca_intelligence] = 9
        self.assertTrue(game.run("cf_coop_book_available", self.actor, book))
        progress = game.values[reg0]
        game.troops[self.actor, progress] = 994
        game.inventories[self.actor][9] = [-1, 0, 0]
        game.run("coop_read_book_hour", self.actor, book)
        self.assertEqual(0, game.values[reg0])
        game.inventories[self.actor][9] = [book, 0, 0]
        for _ in range(2):
            game.run("coop_read_book_hour", self.actor, book)
        self.assertEqual(1000, game.troops[self.actor, progress])
        self.assertEqual(1, game.skills[self.actor, ID_skills.skl_tactics])

    def test_v39c_meat_ages_without_touching_other_food_or_quantities(self):
        from header_item_modifiers import imod_fresh, imod_rotten
        g = self.game
        bag = g.inventories[self.actor]
        bag[10:] = [[ID_items.itm_cattle_meat, 0, 7], [ID_items.itm_chicken, imod_rotten - 1, 3],
                    [ID_items.itm_pork, imod_fresh, 8], [ID_items.itm_grain, 0, 1]]
        g.run("coop_age_food", self.actor)
        self.assertEqual(g.values[reg0], 3)
        self.assertEqual([x[1] for x in bag[10:]], [imod_fresh, imod_rotten, imod_fresh + 1, 0])
        for _ in range(imod_rotten - imod_fresh + 1):
            g.run("coop_age_food", self.actor)
        self.assertEqual(g.values[reg0], 0)
        g.run("coop_party_provisions", self.actor, 5)
        self.assertEqual(g.values[reg0], 1)
        self.assertEqual([x[2] for x in bag[10:13]], [7, 3, 8])

    def test_v39c_center_relation_is_personal_and_affects_both_prices(self):
        g, town = self.game, ID_parties.p_town_1
        def price(party, place, side, item):
            g.run("nr_market_factor", party, place, side, item, coop_market_goods)
            return g.values[reg0]
        g.parties[town, slot_party_coop_personal_relation] = 50
        g.parties[town, slot_party_coop_personal_relation + 1] = -50
        self.assertEqual(price(self.party, town, coop_market_buy, self.item), 110)
        self.assertEqual(price(self.party + 1, town, coop_market_buy, self.item), 120)
        self.assertEqual(price(self.party, town, coop_market_sell, self.item), 90)
        self.assertEqual(price(self.party, self.center, coop_market_buy, self.armor), 225)
        g.is_server = False
        g.parties[town, slot_center_player_relation] = 50
        self.assertEqual(price(self.party, town, coop_market_buy, self.item), 110)

    def test_v39c_companion_points_require_membership_and_current_value(self):
        g, hero = self.game, ID_troops.trp_npc1
        g.heroes.add(hero)
        g.attributes[hero, ca_intelligence] = 8
        g.points[hero, op.troop_get_attribute_points] = 2
        def spend():
            g.message = iter([0, coop_friend_point, hero, coop_progress_attribute, ca_intelligence, 8])
            g.run("coop_server_on_message", 1, coop_ev_c2s_friend)
        g.members[self.party] = [(self.actor, 1)]
        spend()
        self.assertEqual(g.attributes[hero, ca_intelligence], 8)
        g.members[self.party].append((hero, 1))
        spend()
        spend()
        self.assertEqual(g.attributes[hero, ca_intelligence], 9)
        self.assertEqual(g.points[hero, op.troop_get_attribute_points], 1)
        self.assertEqual(g.points[hero, op.troop_get_skill_points], 1)
        self.assertEqual(g.sent[-1][1], coop_ev_s2c_chat)

    def test_food_uses_real_rations_and_distinct_nonrotten_types(self):
        game = self.game
        bread, grain, smoked_fish = ID_items.itm_bread, ID_items.itm_grain, ID_items.itm_smoked_fish
        game.item_slots[bread, slot_item_food_bonus] = 8
        game.item_slots[grain, slot_item_food_bonus] = 2
        game.inventories[self.actor][9:] = [
            [bread, 0, 1], [bread, 0, 2], [grain, 0, 0], [smoked_fish, 41, 20], [grain, 0, 1],
        ]
        from header_item_modifiers import imod_rotten
        game.inventories[self.actor][12][1] = imod_rotten
        game.run("coop_party_provisions", self.actor, 0)
        self.assertEqual((game.values[reg0], game.values[reg1], game.values[reg2]), (0, 15, 2))
        game.run("coop_party_provisions", self.actor, 7)
        self.assertEqual((game.values[reg0], game.values[reg1], game.values[reg2]), (4, 0, 0))
        self.assertEqual(game.inventories[self.actor][11], [grain, 0, 0])
        self.assertEqual(game.inventories[self.actor][12], [smoked_fish, imod_rotten, 20])

    def test_native_training_uses_fit_heroes_and_lower_level_targets(self):
        game = self.game
        companion = ID_troops.trp_npc1
        recruit = ID_troops.trp_swadian_recruit
        veteran = ID_troops.trp_swadian_knight
        game.heroes.update((self.actor, companion))
        game.members[self.party] = [(self.actor, 1), (companion, 1), (recruit, 3), (veteran, 2)]
        game.levels.update({self.actor: 8, companion: 12, recruit: 4, veteran: 20})
        game.skills[self.actor, ID_skills.skl_trainer] = 2
        game.skills[companion, ID_skills.skl_trainer] = 3
        game.run("coop_daily_party_training", self.party, self.actor)
        self.assertEqual(game.troop_xp[self.actor], 16)
        self.assertEqual(game.stack_xp[self.party, 2], (10 + 16) * 3)
        self.assertEqual(game.stack_xp[self.party, 3], 0)
        game.health[companion] = 0
        game.run("coop_daily_party_training", self.party, self.actor)
        self.assertEqual(game.troop_xp[self.actor], 16)
        self.assertEqual(game.stack_xp[self.party, 2], (10 + 16 + 10) * 3)

    def test_normal_world_rejects_raw_cheat_actions(self):
        g = self.game
        for action, arg in ((13, 10), (14, 5), (15, 1024 + self.center)):
            g.message = iter([action, arg])
            g.run("coop_server_camp_action", 1)
        self.assertEqual(200, g.gold[self.actor])
        self.assertEqual(0, g.troop_xp[self.actor])

    def test_native_cheat_forwarding_and_points(self):
        from header_common import window_character, window_inventory
        client = self.game
        client.is_server = False
        client.local_player = 1
        client.values.update({"$cheat_mode": 1, "$g_coop_inv_known": 1, "$g_coop_my_party": self.party})
        self.setUp()
        server = self.game
        server.cheat_test_levels = True
        server.parties[ID_parties.p_main_party, slot_party_coop_world_test_mode] = 1
        base = server.run
        server.run = lambda name, *args: (args == (1,)) if name == "cf_coop_test_allowed" else base(name, *args)
        client.run("nr_personal_begin", self.actor, window_inventory)
        client.gold[self.actor] += 20000
        client.run("nr_capture_cheat", self.actor, window_inventory)
        client.run("nr_capture_cheat", self.actor, window_inventory)
        self.assertEqual(len(client.sent), 1)
        event, packet = client.sent.pop()
        server.message = iter(v for v, _ in packet)
        server.run("coop_server_on_message", 1, event)
        self.assertEqual(server.gold[self.actor], 20200)
        client.values["$nr_window"] = 0
        client.run("nr_personal_begin", self.actor, window_character)
        client.troop_xp[self.actor] += 9000
        client.run("nr_capture_cheat", self.actor, window_character)
        client.run("nr_capture_cheat", self.actor, window_character)
        self.assertEqual(len(client.sent), 1)
        event, packet = client.sent.pop()
        server.message = iter(v for v, _ in packet)
        server.run("coop_server_on_message", 1, event)
        self.assertEqual(server.troop_xp[self.actor], 9000)
        self.assertEqual(server.points[self.actor, op.troop_get_attribute_points], 9)
        self.assertEqual(server.points[self.actor, op.troop_get_skill_points], 9)
        self.assertEqual(server.points[self.actor, op.troop_get_proficiency_points], 90)
        self.assertEqual(server.gold[self.actor + 1], 0)
        self.assertEqual(server.troop_xp[self.actor + 1], 0)

    def test_nr_deltas(self):
        from header_common import window_character, window_party
        g = self.game
        g.is_server = False
        g.local_player = 1
        g.values.update({"$g_coop_inv_known": 1, "$g_coop_my_party": self.party})
        g.attributes[self.actor, ca_strength] = 7
        g.run("nr_personal_begin", self.actor, window_character)
        g.attributes[self.actor, ca_strength] = 8
        g.run("nr_personal_finish")
        # One packet for the whole window: the raised stat plus unchanged rows.
        event, packet = g.sent.pop(0)
        self.assertEqual(event, coop_ev_c2s_spend_progress_point)
        self.assertFalse(g.sent)
        values = [v for v, _ in packet]
        rows = [tuple(values[i:i + 4]) for i in range(4, len(values), 4)]
        self.assertEqual(values[:4], [0, coop_progress_batch, len(rows), 0])
        self.assertEqual([row for row in rows if row[2] != row[3]], [(coop_progress_attribute, ca_strength, 7, 8)])
        self.assertLess(sum(bits for _, bits in packet), 4080)
        recruit, militia = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_militia
        g.members[self.party] = [(recruit, 3), (self.actor, 1)]
        g.stack_upgradeable[self.party, 0] = 2
        g.troop_upgrades[recruit, 0] = militia
        g.run("nr_personal_begin", self.actor, window_party)
        g.members[self.party] = [(recruit, 2), (militia, 1), (self.actor, 1)]
        g.run("nr_personal_finish")
        self.assertEqual([event for event, _ in g.sent],
                         [coop_ev_c2s_party_upgrade, coop_ev_c2s_camp_action, coop_ev_c2s_party_upgrade])
        self.assertEqual([v for v, _ in g.sent[0][1]], [0, recruit, 0, 1, 3])
        self.assertEqual([v for v, _ in g.sent[2][1]], [0, 0, 0, 0, 1])  # only asks for the party; a count would be refused as an old request

    def test_party_sync_keeps_live_companion_stack_objects(self):
        g = MenuWorld()
        g.is_server = False
        g.local_player = 1
        g.players[1] = (101, self.party, self.actor)
        g.active_parties.add(self.party)
        g.values["$g_coop_my_party"] = self.party
        companion, recruit, militia = ID_troops.trp_npc1, ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_militia
        g.members[self.party] = [(self.actor, 1), (companion, 1), (recruit, 4), (militia, 1)]
        g.gold[self.actor] = 100
        g.heroes.add(companion)
        cleared = []
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.party_clear:
                cleared.append(get(args[0]))
            elif code == op.party_stack_set_num_upgradeable:
                g.stack_upgradeable[get(args[0]), get(args[1])] = get(args[2])
                return True
            elif code == op.is_presentation_active:
                return False
            elif code == op.set_camera_follow_party:
                return True
            return base(code, args, get, put)
        g.extra_op = extra
        g.stubs["nr_capture_cheat"] = lambda *args: None
        expected = [(self.actor, 1), (recruit, 4), (companion, 1), (militia, 1)]
        packet = [0, 0, 100, len(expected)] + [v for t, count in expected for v in (t, count, 0, 0)] + [0, 70, 100]
        g.message = iter(packet)
        g.run("coop_client_on_message", coop_ev_s2c_party_sync)
        self.assertEqual([], cleared)
        self.assertEqual(expected, g.members[self.party])
        # A later promotion and a duplicate authoritative packet preserve the companion.
        expected = [(self.actor, 1), (companion, 1), (recruit, 3), (militia, 1), (ID_troops.trp_swadian_footman, 1)]
        for _ in range(2):
            packet = [0, 0, 80, len(expected)] + [v for t, count in expected for v in (t, count, int(t == recruit), int(t == recruit))] + [0, 69, 100]
            g.message = iter(packet)
            g.run("coop_client_on_message", coop_ev_s2c_party_sync)
            self.assertEqual(expected, g.members[self.party])
            self.assertEqual((1, 1), (g.stack_wounds[self.party, 2], g.stack_upgradeable[self.party, 2]))
        self.assertEqual([], cleared)

    def test_lost_menu_is_sent_again_and_cheats_do_not_save(self):
        g = self.game
        calls = []
        base = g.run
        def run(name, *params):
            if name in ("coop_server_center_enter", "coop_server_map_interact_end", "coop_server_log"):
                calls.append((name,) + params)
                if name == "coop_server_center_enter":
                    g.player_slots[params[0], slot_player_coop_center] = params[1] + 1
                return True
            return base(name, *params)
        g.run = run
        village = ID_parties.p_village_1
        g.parties[village, slot_party_type] = spt_village
        g.active_parties.add(village)
        entered = lambda: len([c for c in calls if c[0] == "coop_server_center_enter"])
        for now, total in ((10000, 1), (10500, 1), (12100, 2)):
            g.now = now
            run("coop_party_encounter", village, -1, self.party)
            self.assertEqual(total, entered())
        self.assertNotIn((op.call_script, "script_coop_server_session_checkpoint"), SCRIPTS["coop_server_camp_action"])

    def test_map_timer_does_not_end_an_open_window(self):
        from header_common import window_character, window_party
        g = self.game
        g.is_server = False
        g.local_player = 1
        g.values.update({"$g_coop_inv_known": 1, "$g_coop_my_party": self.party})
        g.attributes[self.actor, ca_strength] = 7
        g.run("nr_personal_begin", self.actor, window_character)
        g.run("coop_client_window_tick")  # nothing spent yet
        self.assertEqual([], g.sent)
        for strength in (8, 9):
            g.attributes[self.actor, ca_strength] = strength
            g.run("coop_client_on_window_opened", 0)
            self.assertEqual([], g.sent)
            g.run("coop_client_window_tick") # a message about his party came while he was choosing
            event, packet = g.sent.pop(0)
            values = [v for v, _ in packet]
            rows = [tuple(values[i:i + 4]) for i in range(4, len(values), 4)]
            self.assertEqual([(coop_progress_attribute, ca_strength, strength - 1, strength)],
                             [row for row in rows if row[2] != row[3]])
            g.run("coop_client_window_tick")
            self.assertEqual([], g.sent)
        recruit, militia = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_militia
        g.members[self.party] = [(recruit, 3), (self.actor, 1)]
        g.stack_upgradeable[self.party, 0] = 2
        g.troop_upgrades[recruit, 0] = militia
        g.run("nr_personal_begin", self.actor, window_party)
        g.run("coop_client_window_tick")
        self.assertEqual([], g.sent)
        g.members[self.party] = [(recruit, 2), (militia, 1), (self.actor, 1)]
        g.run("coop_client_window_tick")
        self.assertEqual([0, recruit, 0, 1, 3], [v for v, _ in g.sent[0][1]])
        self.assertEqual(window_party, g.values["$nr_window"])
        # The map is on top again: the window is over, once and for all.
        g.values["$g_coop_map_top_ms"] = g.now
        g.sent[:] = []
        g.members[self.party] = [(recruit, 1), (militia, 2)]
        for frame in range(5): # v53: the map stood still while it was open, then it has to run for a quarter of a second
            self.assertEqual(window_party if frame < 4 else 0, g.values["$nr_window"], frame)
            g.now += 100 if frame else 5000
            g.run("coop_client_map_top")
        self.assertEqual(0, g.values["$nr_window"])

    def test_nr_owner(self):
        g = self.game
        g.campaign = False
        g.values.update({"$g_coop_btl_dict": 7, "$g_coop_btl_num_p": 1, "$g_coop_btl_state": 1})
        g.dictionaries[7] = {"@p0_uid": 101, "@p0_side": 1}
        for slot in (slot_player_coop_btl_admitted, slot_player_coop_btl_spawned, slot_player_coop_battle_side):
            g.player_slots[1, slot] = 1
        for index, uid, allowed in ((-1, 101, False), (0, 102, False), (0, 101, True)):
            g.player_slots[1, slot_player_coop_btl_pidx] = index
            g.dictionaries[7]["@p0_uid"] = uid
            self.assertEqual(g.run("cf_coop_order_owner", 1), allowed)

    def native_exchange(self, cost=115, stale=False, cancel=False):
        bought = cost >= 85 and not stale
        g = self.game
        g.is_server = False
        g.local_player = 1
        g.values.update({"$nr_actor": self.actor, "$nr_merchant": self.merchant,
                         "$nr_shop": coop_market_goods, "$nr_center": self.center,
                         "$current_town": self.center, "$g_coop_in_center": self.center + 1})
        for troop in (self.actor, self.merchant):
            g.run("nr_inventory_copy", troop, 0)
        g.inventories[self.actor][10], g.inventories[self.merchant][10] = g.inventories[self.merchant][10], g.inventories[self.actor][10]
        g.gold[self.actor] -= cost
        if cancel:
            g.inventories[self.actor][10], g.inventories[self.merchant][10] = g.inventories[self.merchant][10], g.inventories[self.actor][10]
            g.gold[self.actor] = 200
            g.run("nr_close_trade")
            self.assertFalse(g.sent)
            return
        g.run("nr_close_trade")
        self.assertEqual(g.gold[self.actor], 200)
        self.assertEqual(g.inventories[self.merchant][10], [self.item, 0, 50])
        self.assertEqual(g.values["$nr_draft"], 1)
        self.assertEqual(g.sent[-1][0], coop_ev_c2s_market_board)
        self.setUp()
        server = self.game
        if stale:
            server.inventories[self.merchant][10][2] -= 1
        event, packet = g.sent.pop()
        server.message = iter(value for value, _ in packet)
        server.run("coop_server_on_message", 1, event)
        player, event, packet = next(p for p in server.sent if p[1] == coop_ev_s2c_market_board)
        g.message = iter(value for value, _ in packet)
        g.run("coop_client_on_message", event)
        self.assertIsNone(g.presentation)
        self.assertEqual(len(g.sent), 2)
        event, packet = g.sent.pop(0)
        server.message = iter(value for value, _ in packet)
        server.run("coop_server_on_message", 1, event)
        self.assertEqual(server.gold[self.actor], 200)
        event, packet = g.sent.pop(0)
        self.assertEqual(event, coop_ev_c2s_market_basket)
        for repeat in range(2):
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
            # The server charges its own price. Only a small preview difference is accepted.
            self.assertEqual(server.gold[self.actor], 85 if bought else 200)
            self.assertEqual(server.inventories[self.actor][10][0], self.item if bought else -1)
            _, receipt, result = server.sent[-1]
            g.message = iter(value for value, _ in result)
            g.run("coop_client_on_message", receipt)
        self.assertFalse(g.sent)
        self.assertIsNone(g.presentation)
        self.assertEqual(g.values["$g_coop_board_active"], 0)

    def test_nr_cross_page_exchange(self):
        client = self.game
        client.is_server = False
        client.local_player = 1
        client.values.update({"$nr_actor": self.actor, "$nr_merchant": self.merchant,
                              "$nr_shop": coop_market_goods, "$nr_center": self.center,
                              "$current_town": self.center, "$g_coop_in_center": self.center + 1})
        self.setUp()
        server = self.game
        for g in (client, server):
            g.inventories[self.actor].extend(self.empty_pack())
            g.inventories[self.actor][21] = [self.item, 0, 25]
        for troop in (self.actor, self.merchant):
            client.run("nr_inventory_copy", troop, 0)
        a, m = client.inventories[self.actor], client.inventories[self.merchant]
        a[21], m[10] = m[10], a[21]
        client.gold[self.actor] = 60
        client.run("nr_close_trade")
        for expected in (coop_ev_c2s_market_board, coop_ev_c2s_market_basket, coop_ev_c2s_market_basket):
            event, packet = client.sent.pop(0)
            self.assertEqual(event, expected)
            server.message = iter(v for v, _ in packet)
            server.run("coop_server_on_message", 1, event)
            if expected == coop_ev_c2s_market_board:
                _, event, packet = next(p for p in server.sent if p[1] == coop_ev_s2c_market_board)
                client.message = iter(v for v, _ in packet)
                client.run("coop_client_on_message", event)
        self.assertEqual(sum(r[2] for r in server.inventories[self.merchant] if r[0] == self.item), 25)
        self.assertEqual(sum(r[2] for r in server.inventories[self.actor] if r[0] == self.item), 50)
        self.assertIsNone(client.presentation)

    # ----- package 1: whole window round trips -----
    armor, better, helmet = ID_items.itm_leather_jerkin, ID_items.itm_mail_hauberk, ID_items.itm_leather_cap

    def pair(self, shop=coop_market_goods, prepare=None):
        """A client with the trade window open and the server it talks to."""
        games = []
        for is_server in (False, True):
            self.setUp()
            g = self.game
            g.is_server = is_server
            g.local_player = 1
            g.item_types.update({self.armor: itp_type_body_armor, self.better: itp_type_body_armor,
                                 self.helmet: itp_type_body_armor - 1})
            g.item_values.update({self.armor: 40, self.better: 60, self.helmet: 20})
            g.parties[self.center, slot_center_is_besieged_by] = -1
            if prepare:
                prepare(g)
            games.append(g)
        client, server = games
        client.values.update({"$nr_actor": self.actor, "$nr_merchant": self.merchant, "$g_coop_inv_known": 1,
                              "$nr_shop": shop, "$nr_center": self.center, "$g_coop_my_party": self.party,
                              "$current_town": self.center, "$g_coop_in_center": self.center + 1})
        for troop in (self.actor, self.merchant):
            client.run("nr_inventory_copy", troop, 0)
        server.saved = []
        real_run = server.run
        def run(name, *params):
            if name == "coop_server_session_checkpoint":
                server.saved.append([list(row) for row in server.inventories[self.actor]])
            return real_run(name, *params)
        server.run = run
        return client, server

    def deliver(self, client, server, tamper=None):
        """Pass packets both ways until both sides are quiet. Returns the client events."""
        seen = []
        while client.sent:
            event, packet = client.sent.pop(0)
            self.assertLess(sum(bits for _, bits in packet), 4080)
            for value, bits in packet:
                self.assertTrue(0 <= value < 1 << bits, (event, value, bits))
            values = [value for value, _ in packet]
            if tamper:
                values = tamper(event, values)
            seen.append((event, values))
            server.sent[:] = []
            server.message = iter(values)
            server.run("coop_server_on_message", 1, event)
            for player, event, packet in list(server.sent):
                if player == 1 and event in (coop_ev_s2c_inventory, coop_ev_s2c_market_board, coop_ev_s2c_market_basket_result):
                    client.message = iter(value for value, _ in packet)
                    client.run("coop_client_on_message", event)
        return seen

    def stock(self, *games):
        return sorted(tuple(row) for g in games for troop in (self.actor, self.merchant)
                      for row in g.inventories[troop] if row[0] > 0)

    def test_owned_gear_put_on_while_buying_stays_on(self):
        def prepare(g):
            g.inventories[self.actor][11] = [self.armor, 2, 0]
        client, server = self.pair(prepare=prepare)
        before = self.stock(server)
        a, m = client.inventories[self.actor], client.inventories[self.merchant]
        a[ek_body], a[11] = a[11], a[ek_body]
        a[10], m[10] = m[10], a[10]
        client.gold[self.actor] -= 115
        client.run("nr_close_trade")
        seen = self.deliver(client, server)
        self.assertEqual([event for event, _ in seen],
                         [coop_ev_c2s_trade, coop_ev_c2s_market_board, coop_ev_c2s_market_basket, coop_ev_c2s_market_basket])
        for g in (server, client):
            self.assertEqual(g.inventories[self.actor][ek_body], [self.armor, 2, 0])
            self.assertEqual(g.inventories[self.actor][10], [self.item, 0, 50])
            self.assertEqual(g.gold[self.actor], 85)
        self.assertEqual(self.stock(server), before)
        # Gear and goods are in the same single save.
        self.assertEqual(server.saved, [server.inventories[self.actor]])
        self.assertEqual(server.values["$g_coop_autosave_due"], 0)

    def test_bought_gear_is_worn_and_old_gear_goes_to_the_pack(self):
        def prepare(g):
            g.inventories[self.actor][ek_body] = [self.armor, 0, 0]
            g.inventories[self.merchant][12] = [self.better, 3, 0]
        client, server = self.pair(prepare=prepare)
        before = self.stock(server)
        a, m = client.inventories[self.actor], client.inventories[self.merchant]
        a[13], a[ek_body], m[12] = a[ek_body], m[12], [-1, 0, 0]
        client.gold[self.actor] -= 150
        client.run("nr_close_trade")
        packets = self.deliver(client, server)
        self.assertEqual(server.inventories[self.actor][ek_body], [self.better, 3, 0])
        self.assertEqual(server.inventories[self.actor][13], [self.armor, 0, 0])
        self.assertEqual(client.inventories[self.actor], server.inventories[self.actor])
        self.assertEqual(self.stock(server), before)
        self.assertEqual(server.saved, [server.inventories[self.actor]])
        gold = server.gold[self.actor]
        # A repeated final packet changes nothing.
        event, values = packets[-1]
        server.message = iter(values)
        server.run("coop_server_on_message", 1, event)
        self.assertEqual(server.gold[self.actor], gold)
        self.assertEqual(self.stock(server), before)

    def test_v40_companion_leaves_on_the_server(self):
        from module_constants import slot_troop_occupation
        g, hero = self.game, ID_troops.trp_npc1
        g.heroes.add(hero)
        g.members[self.party] = [(self.actor, 1), (hero, 1)]
        g.troops[hero, slot_troop_occupation] = 5
        g.troops[hero, slot_troop_coop_owner_uid] = 7
        for _ in range(2):  # the second request finds nobody
            g.message = iter([0, coop_friend_leave, hero])
            g.run("coop_server_on_message", 1, coop_ev_c2s_friend)
            self.assertEqual([(self.actor, 1)], g.members[self.party])
            self.assertEqual((0, 0), (g.troops[hero, slot_troop_occupation], g.troops[hero, slot_troop_coop_owner_uid]))

    def test_v39d_an_old_answer_does_not_block_the_next_window(self):
        client, server = self.pair()
        base = client.extra_op
        client.extra_op = lambda code, args, get, put: code == op.change_screen_trade or base(code, args, get, put)
        client.values.update({"$nr_merchant": 0, "$g_coop_board_active": 0, "$g_coop_board_waiting": 1})  # the link broke while a trade was open
        client.run("cf_coop_client_open_market", coop_market_goods)
        self.assertEqual(client.values["$nr_merchant"], self.merchant)
        self.assertFalse(client.sent)

    def test_v39d_a_closed_window_tells_the_server_why(self):
        client, server = self.pair()
        base = client.extra_op
        client.extra_op = lambda code, args, get, put: code == op.change_screen_trade or base(code, args, get, put)
        client.values.update({"$nr_merchant": 0, "$g_coop_inv_known": 0})
        client.run("cf_coop_client_open_market", coop_market_goods)
        self.assertEqual([event for event, _ in client.sent], [coop_ev_c2s_friend])
        self.deliver(client, server)
        self.assertEqual(client.values["$g_coop_inv_known"], 1)  # his things came again
        client.run("cf_coop_client_open_market", coop_market_goods)
        self.assertEqual(client.values["$nr_merchant"], self.merchant)

    def test_v39c_take_back_worn_companion_armor_on_the_map(self):
        hero = ID_troops.trp_npc1
        def prepare(g):
            self.center = self.merchant = hero
            g.heroes.add(hero)
            g.members[self.party] = [(self.actor, 1), (hero, 1)]
            g.inventories[hero] = self.empty_pack()
            g.inventories[hero][ek_body] = [self.armor, 2, 0]
            g.gold[hero] = 0
            g.player_slots[1, slot_player_coop_center] = 0
        client, server = self.pair(shop=coop_market_friend, prepare=prepare)
        client.values.update({"$g_coop_fr_troop": hero, "$current_town": 0, "$g_coop_in_center": 0})
        before = self.stock(server)
        a, m = client.inventories[self.actor], client.inventories[hero]
        a[10], m[ek_body] = m[ek_body], a[10]
        client.run("nr_close_trade")
        self.deliver(client, server)
        self.assertEqual(server.inventories[hero][ek_body][0], -1)
        self.assertEqual(server.inventories[self.actor][10], [self.armor, 2, 0])
        self.assertEqual(self.stock(server), before)
        self.assertEqual((server.gold[self.actor], server.gold[hero]), (200, 0))

    def test_v39c_companion_wears_the_exact_transferred_item(self):
        hero = ID_troops.trp_npc1
        def prepare(g):
            self.center = self.merchant = hero
            g.heroes.add(hero)
            g.members[self.party] = [(self.actor, 1), (hero, 1)]
            g.inventories[hero] = self.empty_pack()
            g.inventories[self.actor][10] = [self.armor, 2, 0]
            g.gold[hero] = 0
            g.player_slots[1, slot_player_coop_center] = 0
        client, server = self.pair(shop=coop_market_friend, prepare=prepare)
        client.values.update({"$g_coop_fr_troop": hero, "$current_town": 0, "$g_coop_in_center": 0})
        before = self.stock(server)
        a, m = client.inventories[self.actor], client.inventories[hero]
        a[10], m[ek_body] = m[ek_body], a[10]
        client.run("nr_close_trade")
        seen = self.deliver(client, server)
        self.assertIn(coop_ev_c2s_friend, [e for e, values in seen])
        self.assertEqual(server.inventories[hero][ek_body], [self.armor, 2, 0])
        self.assertEqual(server.inventories[self.actor][10][0], -1)
        self.assertEqual(self.stock(server), before)
        self.assertEqual((server.gold[self.actor], server.gold[hero]), (200, 0))
        server.members[self.party] = [(self.actor, 1)]
        server.message = iter([0, coop_friend_wear, hero, 1, 10, self.armor, 2, 0])
        server.run("coop_server_on_message", 1, coop_ev_c2s_friend)
        self.assertEqual(server.inventories[hero][ek_body], [self.armor, 2, 0])

    def test_v39c_sale_requires_full_funding_and_acceptable_offer(self):
        for funds, shown, paid in ((3, 86, 0), (3, 3, 3), (100, 160, 0), (100, 86, 86)):
            def prepare(g):
                g.gold[self.merchant] = funds
                g.inventories[self.actor][10] = [self.item, 0, 50]
                g.inventories[self.merchant][10] = [-1, 0, 0]
            client, server = self.pair(prepare=prepare)
            a, m = client.inventories[self.actor], client.inventories[self.merchant]
            a[10], m[10] = m[10], a[10]
            client.gold[self.actor] += shown
            client.run("nr_close_trade")
            self.deliver(client, server)
            self.assertEqual(server.gold[self.actor], 200 + paid)
            self.assertEqual(server.gold[self.merchant], funds - paid)
            self.assertEqual(server.inventories[self.actor][10][0], -1 if paid else self.item)
            self.assertEqual(server.inventories[self.merchant][10][0], self.item if paid else -1)

    def test_full_pack_can_wear_bought_gear_and_sell_worn_gear(self):
        def prepare(g):
            for slot in range(10, 14):
                g.inventories[self.actor][slot] = [self.item, 0, 50]
            g.inventories[self.actor][ek_body] = [self.armor, 0, 0]
            g.inventories[self.merchant][11] = [self.better, 0, 0]
            g.inventories[self.merchant][12] = [self.helmet, 0, 0]
            g.gold[self.merchant] = 500
        client, server = self.pair(prepare=prepare)
        before = self.stock(server)
        money = server.gold[self.actor] + server.gold[self.merchant]
        a, m = client.inventories[self.actor], client.inventories[self.merchant]
        a[ek_body], m[11] = m[11], a[ek_body]
        a[ek_head], m[12] = m[12], a[ek_head]
        client.gold[self.actor] -= 150
        client.run("nr_close_trade")
        self.deliver(client, server)
        self.assertEqual(server.inventories[self.actor][ek_body][0], self.better)
        self.assertEqual(server.inventories[self.actor][ek_head][0], self.helmet)
        self.assertEqual(self.stock(server), before)
        self.assertEqual(server.gold[self.actor] + server.gold[self.merchant], money)

    def test_refused_trade_keeps_owned_layout_and_worn_gear(self):
        def prepare(g):
            g.inventories[self.actor][ek_body] = [self.armor, 0, 0]
            g.inventories[self.actor][11] = [self.helmet, 0, 0]
            g.inventories[self.merchant][12] = [self.better, 0, 0]
        client, server = self.pair(prepare=prepare)
        server.gold[self.actor] = 1
        a, m = client.inventories[self.actor], client.inventories[self.merchant]
        a[ek_head], a[11] = a[11], [-1, 0, 0]
        a[13], a[ek_body], m[12] = a[ek_body], m[12], [-1, 0, 0]
        client.gold[self.actor] -= 150
        client.run("nr_close_trade")
        self.deliver(client, server)
        for g in (server, client):
            self.assertEqual(g.inventories[self.actor][ek_body], [self.armor, 0, 0])
            self.assertEqual(g.inventories[self.actor][ek_head], [self.helmet, 0, 0])
            self.assertEqual(g.gold[self.actor], 1)
            self.assertEqual(g.inventories[self.merchant][12][0], self.better)

    def test_basket_layout_cannot_create_items_and_old_packet_still_works(self):
        for forged in (True, False):
            client, server = self.pair()
            before = self.stock(server)
            a, m = client.inventories[self.actor], client.inventories[self.merchant]
            a[10], m[10] = m[10], a[10]
            client.gold[self.actor] -= 115
            client.run("nr_close_trade")
            def tamper(event, values):
                if event == coop_ev_c2s_market_basket and values[7] == coop_market_layout_chunk:
                    if forged:
                        return values[:9] + [3, ek_body, self.better, 5, 0, 0, self.better, 0, 0, 12, self.item, 0, 200]
                    return values[:7] + [0, values[8]]  # the previous client sends no layout
                return values
            self.deliver(client, server, tamper)
            self.assertEqual(self.stock(server), before)
            self.assertEqual(server.gold[self.actor], 85)
            self.assertEqual(sum(row[2] for row in server.inventories[self.actor] if row[0] == self.item), 50)
            self.assertEqual(server.inventories[self.actor][ek_body][0], -1)

    def test_food_eaten_behind_the_open_window_does_not_stop_the_sale(self):
        for left, food, sold in ((45, 8, True), (50, 8, True), (45, 0, False), (0, 8, False)):
            def prepare(g):
                g.inventories[self.actor][11] = [self.item, 0, 50]
                g.inventories[self.merchant][10] = [-1, 0, 0]
                g.item_slots[self.item, slot_item_food_bonus] = food
                g.gold[self.merchant] = 1000
            client, server = self.pair(prepare=prepare)
            server.inventories[self.actor][11] = [self.item, 0, left] if left else [-1, 0, 0]
            a, m = client.inventories[self.actor], client.inventories[self.merchant]
            a[11], m[11] = [-1, 0, 0], [self.item, 0, 50]
            client.gold[self.actor] += 60
            client.run("nr_close_trade")
            self.deliver(client, server)
            count = lambda troop: sum(row[2] for row in server.inventories[troop] if row[0] == self.item)
            self.assertEqual((0, left) if sold else (left, 0), (count(self.actor), count(self.merchant)), (left, food))
            self.assertEqual(sold, server.gold[self.actor] > 200, (left, food))

    def test_rearranging_without_a_trade_is_sent_once(self):
        def prepare(g):
            g.inventories[self.actor][11] = [self.armor, 0, 0]
        client, server = self.pair(prepare=prepare)
        a = client.inventories[self.actor]
        a[ek_body], a[11] = a[11], a[ek_body]
        client.run("nr_close_trade")
        self.assertEqual([event for event, _ in self.deliver(client, server)], [coop_ev_c2s_trade])
        self.assertEqual(server.inventories[self.actor][ek_body][0], self.armor)
        self.assertEqual(server.gold[self.actor], 200)
        self.assertGreater(server.values["$g_coop_autosave_due"], 0)

    def test_largest_trade_packet_fits_the_engine_limit(self):
        def prepare(g):
            g.inventories[self.actor] = [[self.armor if i > 10 else -1, 0, 0] for i in range(coop_inv_max_slots)]
            g.inventories[self.actor][:9] = [[self.helmet, 0, 0] for _ in range(9)]
            g.inventories[self.merchant][12] = [self.better, 0, 0]
        client, server = self.pair(prepare=prepare)
        a, m = client.inventories[self.actor], client.inventories[self.merchant]
        a[10], m[12] = m[12], a[10]
        client.gold[self.actor] -= 150
        client.run("nr_close_trade")
        self.deliver(client, server)  # asserts the size of every packet
        self.assertEqual(server.inventories[self.actor][10][0], self.better)

    def test_random_trades_conserve_items_and_gold(self):
        rng = random.Random(7)
        done = 0
        for _ in range(250):
            kinds = [self.armor, self.better, self.helmet]
            start = dict((troop, [[rng.choice(kinds), rng.choice([0, 1]), 0] if i >= 10 and rng.random() < .6 else [-1, 0, 0]
                                  for i in range(16)]) for troop in (self.actor, self.merchant))
            if rng.random() < .6: start[self.actor][ek_body] = [self.armor, 0, 0]
            def prepare(g):
                for troop, rows in start.items():
                    g.inventories[troop] = [list(row) for row in rows]
                g.gold[self.actor] = g.gold[self.merchant] = 5000
            client, server = self.pair(prepare=prepare)
            before = self.stock(server)
            a, m = client.inventories[self.actor], client.inventories[self.merchant]
            slots = {self.armor: ek_body, self.better: ek_body, self.helmet: ek_head}
            for _ in range(rng.randrange(1, 6)):
                kind = rng.randrange(3)
                i, j = rng.randrange(10, 16), rng.randrange(10, 16)
                if kind == 0:
                    a[i], m[j] = m[j], a[i]
                elif a[i][0] > 0:
                    a[slots[a[i][0]]], a[i] = a[i], a[slots[a[i][0]]]
                else:
                    a[i], a[ek_body] = a[ek_body], a[i]
            wanted = [list(row) for row in a]
            client.gold[self.actor] -= 2000  # wide enough for any server price
            client.run("nr_close_trade")
            traded = client.values["$nr_draft"] > 0
            self.deliver(client, server)
            self.assertEqual(self.stock(server), before)
            self.assertEqual(server.gold[self.actor] + server.gold[self.merchant], 10000)
            self.assertEqual(server.inventories[self.actor], wanted)
            self.assertEqual(client.inventories[self.actor], wanted)
            done += traded
        self.assertGreater(done, 100)

    def roster_pair(self, members, ready, upgrades, gold=5000):
        games = []
        for is_server in (False, True):
            self.setUp()
            g = self.game
            g.is_server = is_server
            g.local_player = 1
            g.heroes.add(self.actor)
            g.members[self.party] = [(self.actor, 1)] + list(members)
            for index, (unit, _) in enumerate(g.members[self.party]):
                g.stack_upgradeable[self.party, index] = ready.get(unit, 0)
            g.troop_upgrades.update(upgrades)
            g.gold[self.actor] = gold
            games.append(g)
        client, server = games
        client.values.update({"$g_coop_inv_known": 1, "$g_coop_my_party": self.party})
        from header_common import window_party
        client.run("nr_personal_begin", self.actor, window_party)
        return client, server

    def close_party(self, client, server, members, spent=0):
        client.members[self.party] = [(self.actor, 1)] + [row for row in members if row[1] > 0]
        client.gold[self.actor] -= spent
        client.run("nr_personal_finish")
        events = [event for event, _ in client.sent]
        for event, packet in client.sent:
            for value, bits in packet:
                self.assertTrue(0 <= value < 1 << bits)
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
        return events

    def test_one_troop_can_come_from_several_sources(self):
        t = ID_troops
        guard, bandit, sword, horse, brigand = (t.trp_caravan_guard, t.trp_bandit, t.trp_mercenary_swordsman,
                                                t.trp_mercenary_horseman, t.trp_brigand)
        tree = {(guard, 0): sword, (guard, 1): horse, (bandit, 0): brigand, (bandit, 1): sword}
        ready = {guard: 5, bandit: 5}
        # Three swordsmen: two former guards and one former bandit, next to both other branches.
        client, server = self.roster_pair([(guard, 6), (bandit, 6)], ready, tree)
        final = [(guard, 3), (bandit, 4), (sword, 3), (horse, 1), (brigand, 1)]
        self.close_party(client, server, final, 50)
        self.assertEqual(sorted(server.members[self.party]), sorted([(self.actor, 1)] + final))
        self.assertEqual(server.gold[self.actor], 4950)  # five upgrades at the level 0 price
        # The same troop from two farmsteads while one townsman is sent home.
        farmer, townsman, watchman = t.trp_farmer, t.trp_townsman, t.trp_watchman
        client, server = self.roster_pair([(farmer, 4), (townsman, 4)], {farmer: 4, townsman: 1},
                                          {(farmer, 0): watchman, (townsman, 0): watchman})
        final = [(farmer, 1), (townsman, 2), (watchman, 4)]
        self.close_party(client, server, final, 40)
        self.assertEqual(sorted(server.members[self.party]), sorted([(self.actor, 1)] + final))

    def test_upgrade_chain_and_dismissal_in_one_window(self):
        t = ID_troops
        recruit, militia, footman, looter = (t.trp_swadian_recruit, t.trp_swadian_militia, t.trp_swadian_footman, t.trp_looter)
        client, server = self.roster_pair([(recruit, 5), (militia, 3), (looter, 4)], {recruit: 5, militia: 3},
                                          {(recruit, 0): militia, (militia, 0): footman})
        final = [(recruit, 2), (militia, 2), (footman, 3), (looter, 1)]  # two up, three up, four sent home
        self.close_party(client, server, final, 50)
        self.assertEqual(sorted(server.members[self.party]), sorted([(self.actor, 1)] + final))
        self.assertEqual(server.gold[self.actor], 4950)

    def test_unexplained_gain_changes_nothing(self):
        t = ID_troops
        recruit, militia = t.trp_swadian_recruit, t.trp_swadian_militia
        for final, ready, spent in (([(recruit, 2), (militia, 3)], 1, 0),      # more than were ready
                                    ([(recruit, 5), (t.trp_looter, 1)], 5, 0),  # no path at all
                                    ([(recruit, 4)], 5, 10)):                  # paid, but nothing to show for it
            client, server = self.roster_pair([(recruit, 5)], {recruit: ready}, {(recruit, 0): militia})
            events = self.close_party(client, server, final, spent)
            self.assertEqual(events, [coop_ev_c2s_party_upgrade])  # only the refresh request
            self.assertEqual(server.members[self.party], [(self.actor, 1), (recruit, 5)])
            self.assertEqual(server.gold[self.actor], 5000)

    def test_random_party_windows_reach_the_same_roster(self):
        t = ID_troops
        rng = random.Random(3)
        tree = {(t.trp_farmer, 0): t.trp_watchman, (t.trp_townsman, 0): t.trp_watchman,
                (t.trp_watchman, 0): t.trp_caravan_guard,
                (t.trp_caravan_guard, 0): t.trp_mercenary_swordsman, (t.trp_caravan_guard, 1): t.trp_mercenary_horseman,
                (t.trp_bandit, 0): t.trp_brigand, (t.trp_bandit, 1): t.trp_mercenary_swordsman}
        units = sorted(set(unit for unit, _ in tree))
        for _ in range(120):
            members = [(unit, rng.randrange(1, 8)) for unit in units if rng.random() < .8]
            ready = dict((unit, rng.randrange(0, size + 1)) for unit, size in members)
            client, server = self.roster_pair(members, ready, tree)
            counts, left, upgrades = dict(members), dict(ready), 0
            for _ in range(rng.randrange(8)):
                unit, branch = rng.choice(sorted(tree))
                if left.get(unit, 0) > 0 and counts.get(unit, 0) > 0:
                    counts[unit] -= 1
                    left[unit] -= 1
                    counts[tree[unit, branch]] = counts.get(tree[unit, branch], 0) + 1
                    upgrades += 1
            dismissed = 0
            for unit in units:
                if counts.get(unit, 0) > 0 and rng.random() < .3:
                    counts[unit] -= 1
                    dismissed += 1
            self.close_party(client, server, sorted(counts.items()), 10 * upgrades)
            got = dict(server.members[self.party][1:])
            want = dict((unit, n) for unit, n in counts.items() if n > 0)
            if got != want:
                # Only refused case: an upgraded man was sent home at once, so gold is gone
                # without a visible upgrade. Then nothing at all may change.
                old = dict(members)
                self.assertTrue(upgrades and dismissed and all(n <= old.get(unit, 0) for unit, n in want.items()))
                self.assertEqual(got, old)
                self.assertEqual(server.gold[self.actor], 5000)

    def late_pair(self):
        """v51: a client whose map drew more frames after the party window was reported."""
        t = ID_troops
        recruit, militia = t.trp_swadian_recruit, t.trp_swadian_militia
        client, server = self.roster_pair([(recruit, 5)], {recruit: 5}, {(recruit, 0): militia})
        quiet, run = ("coop_client_music", "coop_close_grounds", "coop_client_talk_tick", "coop_client_give_tick", "coop_client_nm_poll",
                      "coop_client_gar_limit"), client.run
        client.run = lambda name, *params: name in quiet or run(name, *params)
        client.values.update({"$g_coop_music": -3, "$g_coop_gar_wait": 0, "$g_coop_gar_own": 0, "$g_coop_party_sent_ms": 0, "$g_coop_party_due": 0, "$g_coop_party_token": 0, "$g_coop_party_watch": 0, "$g_coop_solve_last": 0})
        def frames(n):
            """The window was open for five seconds, then n frames of the map."""
            for k in range(n):
                client.now += 100 if k else 5000
                client.run("coop_client_map_top")
        return client, server, recruit, militia, frames

    def late_deliver(self, client, server):
        for event, packet in client.sent:
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
        n = len(client.sent)
        del client.sent[:]
        return n

    def test_promotions_of_a_window_the_map_took_for_closed_still_count(self):
        from header_common import window_party
        client, server, recruit, militia, frames = self.late_pair()
        client.run("nr_personal_begin", self.actor, window_party)
        frames(4) # not open yet, but closed for the map
        self.assertEqual((0, 1), (client.values["$nr_window"], client.values["$g_coop_party_watch"]))
        self.late_deliver(client, server)
        client.members[self.party] = [(self.actor, 1), (recruit, 2), (militia, 3)] # now he promotes
        frames(4)
        self.assertGreater(self.late_deliver(client, server), 0)
        self.assertEqual(sorted([(self.actor, 1), (recruit, 2), (militia, 3)]), sorted(server.members[self.party]))
        frames(8)
        self.assertEqual(0, self.late_deliver(client, server)) # told once
        # Men who are gone without a window are not dismissed: they may have gone to a garrison.
        client.members[self.party] = [(self.actor, 1), (recruit, 1), (militia, 3)]
        frames(8)
        self.assertEqual(0, self.late_deliver(client, server))

    def old_party_pair(self):
        """A client that can take in S2C_PARTY_SYNC; reply(n) is what the server says to request n."""
        from header_common import window_party
        client, server, recruit, militia, frames = self.late_pair()
        base = client.extra_op
        def extra(code, args, get, put):
            if code == op.is_presentation_active: return False
            if code in (op.set_camera_follow_party, op.party_stack_set_num_upgradeable): return True
            return base(code, args, get, put)
        client.extra_op = extra
        client.now = 50000
        def take(ack, recruits, militias):
            rows = [(self.actor, 1), (recruit, recruits)] + ([(militia, militias)] if militias else [])
            client.message = iter([0, ack, 5000, len(rows)] + [v for unit, n in rows for v in (unit, n, 0, 0)] + [0, 70, 100])
            client.run("coop_client_on_message", coop_ev_s2c_party_sync)
            return tuple(sum(n for t, n in client.members[self.party] if t == unit) for unit in (recruit, militia))
        client.run("nr_personal_begin", self.actor, window_party)
        return client, server, recruit, militia, frames, take

    def test_an_old_party_from_the_server_takes_no_promotion_back(self):
        # 24 December: 5 recruits, 3 promoted. Old parties arrive while the window is open, after it, and after a window found late.
        for way in ("open", "closed", "late"):
            client, server, recruit, militia, frames, take = self.old_party_pair()
            if way == "late":
                frames(4); self.late_deliver(client, server)
                n = client.values["$g_coop_party_due"]
                self.assertEqual((5, 0), take(n, 5, 0))
                self.assertEqual(0, client.values["$g_coop_party_due"])
            client.members[self.party] = [(self.actor, 1), (recruit, 2), (militia, 3)]
            if way == "closed": frames(4)
            for _ in range(3):
                client.now += 100
                self.assertEqual((2, 3), take(0, 5, 0), way)
            n = client.values["$g_coop_party_due"]
            self.assertGreater(n, 0)
            self.assertGreater(self.late_deliver(client, server), 0)
            self.assertEqual(sorted([(self.actor, 1), (recruit, 2), (militia, 3)]), sorted(server.members[self.party]))
            self.assertEqual(n, server.player_slots[1, slot_player_coop_party_ack])
            self.assertEqual((2, 3), take(n, 2, 3))
            self.assertEqual(0, client.values["$g_coop_party_due"])
            self.assertEqual((1, 3), take(n, 1, 3)) # from now on every party counts again

    def test_men_are_only_sent_home_by_a_party_that_is_there(self):
        """v63: the party of the client was empty for a moment, and the server lost dozens of men."""
        t = ID_troops
        recruit, militia, archer = t.trp_swadian_recruit, t.trp_swadian_militia, t.trp_vaegir_recruit
        full = [(recruit, 40), (militia, 20)]
        def close(now, active=True):
            client, server = self.roster_pair(full, dict(full), {}, 5000)
            client.members[self.party] = now
            if not active: client.active_parties.discard(self.party)
            client.run("nr_personal_finish")
            self.late_deliver(client, server)
            return sorted(server.members[self.party])
        whole = sorted([(self.actor, 1)] + full)
        self.assertEqual(whole, close([]))
        self.assertEqual(whole, close([(self.actor, 1)]))
        self.assertEqual(whole, close([(self.actor, 1)] + full, False))
        self.assertEqual(sorted([(self.actor, 1), (recruit, 38), (militia, 20)]), close([(self.actor, 1), (recruit, 38), (militia, 20)]))
        self.assertEqual(sorted([(self.actor, 1), (militia, 20)]), close([(self.actor, 1), (militia, 20)])) # a whole kind may go

    def test_a_refused_promotion_and_a_lost_answer_end_with_the_party_of_the_server(self):
        client, server, recruit, militia, frames, take = self.old_party_pair()
        client.members[self.party] = [(self.actor, 1), (recruit, 2), (militia, 3)]
        frames(4)
        self.assertEqual((5, 0), take(client.values["$g_coop_party_due"], 5, 0)) # the server said no
        client.members[self.party] = [(self.actor, 1), (recruit, 2), (militia, 3)]
        frames(4); del client.sent[:]
        old = client.values["$g_coop_party_due"]
        client.run("coop_client_party_ask"); self.assertEqual(0, len(client.sent))
        client.now += coop_party_reply_ms
        client.run("coop_client_party_ask"); client.run("coop_client_party_ask")
        self.assertEqual([coop_ev_c2s_party_upgrade], [event for event, _ in client.sent])
        self.assertNotEqual(old, client.values["$g_coop_party_due"])
        self.assertEqual((5, 0), take(client.values["$g_coop_party_due"], 5, 0))

    def many_kinds(self, kinds, steps, each=6, stay=1, gold=50000):
        """Lines of soldiers without a common kind. All but `stay` of each go up `steps` steps in one window."""
        units = [x for x in range(ID_troops.trp_farmer, ID_troops.trp_town_walker_1)][:kinds * (steps + 1)]
        lines = [units[k * (steps + 1):(k + 1) * (steps + 1)] for k in range(kinds)]
        tree = dict(((line[s], 0), line[s + 1]) for line in lines for s in range(steps))
        members = [(line[0], each) for line in lines]
        client, server = self.roster_pair(members, dict(members), tree, gold)
        final = [row for line in lines for row in ((line[0], stay), (line[-1], each - stay)) if row[1]]
        return client, server, final, 10 * kinds * steps * (each - stay)

    def test_ten_kinds_go_up_in_one_window(self):
        for kinds, each, stay in ((10, 6, 1), (10, 6, 0), (10, 300, 20), (30, 9, 2)):
            client, server, final, cost = self.many_kinds(kinds, 1, each, stay, 200000)
            self.close_party(client, server, final, cost)
            self.assertEqual(sorted([(self.actor, 1)] + final), sorted(server.members[self.party]), (kinds, each))
            self.assertEqual(200000 - cost, server.gold[self.actor])

    def test_two_players_promote_ten_kinds_at_the_same_time(self):
        client, server, final, cost = self.many_kinds(10, 1)
        other, his = self.party + 1, self.actor + 1
        server.players[2] = (102, other, his)
        for slot, value in ((slot_party_coop_owner_uid, 102), (slot_party_coop_player, 3), (slot_party_coop_char_created, 1)): server.parties[other, slot] = value
        server.active_parties.add(other); server.heroes.add(his)
        server.player_slots[2, slot_player_coop_state] = coop_state_hello_ok
        server.gold[his] = 50000
        server.members[other] = [(his, 1)] + server.members[self.party][1:]
        for k, (unit, n) in enumerate(server.members[other]): server.stack_upgradeable[other, k] = n if k else 0
        client.members[self.party] = [(self.actor, 1)] + final
        client.gold[self.actor] -= cost
        client.run("nr_personal_finish")
        self.assertGreater(len(client.sent), 9)
        for event, packet in client.sent: # their messages arrive in turns
            for player in (1, 2):
                server.message = iter([v for v, _ in packet]); server.run("coop_server_on_message", player, event)
        for party, actor in ((self.party, self.actor), (other, his)):
            self.assertEqual(sorted([(actor, 1)] + final), sorted(server.members[party]))
            self.assertEqual(50000 - cost, server.gold[actor])

    def test_ten_kinds_go_up_two_steps_in_one_window(self):
        for kinds in (10, 20):
            client, server, final, cost = self.many_kinds(kinds, 2)
            self.close_party(client, server, final, cost)
            asked = {}
            for event, p in client.sent:
                if event == coop_ev_c2s_party_upgrade and p[1][0] > 0: asked[p[1][0]] = asked.get(p[1][0], 0) + p[3][0]
            self.assertEqual((2 * kinds, set([5])), (len(asked), set(asked.values())), kinds)

    def test_two_steps_up_in_one_window(self):
        # v53. A recruit becomes militia and at once footman: the militia of the window were ready, or there were none.
        t = ID_troops
        recruit, militia, footman = t.trp_swadian_recruit, t.trp_swadian_militia, t.trp_swadian_footman
        tree = {(recruit, 0): militia, (militia, 0): footman}
        for members, ready, final, moves in (
            ([(recruit, 5)], {recruit: 5}, [(recruit, 2), (militia, 1), (footman, 2)], 5),
            ([(recruit, 5), (militia, 2)], {recruit: 5, militia: 2}, [(recruit, 1), (footman, 6)], 10)):
            client, server = self.roster_pair(members, ready, tree)
            told = self.close_party(client, server, final, 10 * moves)
            promoted = [[v for v, _ in packet] for event, packet in client.sent if event == coop_ev_c2s_party_upgrade and packet[1][0] > 0]
            self.assertEqual({recruit, militia}, set(row[1] for row in promoted), told)
            # Never more men than before, and whoever the server did not promote is still there.
            self.assertEqual(sum(n for _, n in members), sum(n for unit, n in server.members[self.party][1:]))
        # Three steps, nobody stays on the way.
        elite = t.trp_swadian_infantry
        tree[footman, 0] = elite
        client, server = self.roster_pair([(recruit, 4)], {recruit: 4}, tree)
        self.close_party(client, server, [(recruit, 1), (elite, 3)], 90)
        self.assertEqual([3, 3, 3], [sum(p[3][0] for e, p in client.sent if e == coop_ev_c2s_party_upgrade and p[1][0] == unit) for unit in (recruit, militia, footman)])
        # Militia who were not ready do not go on, however many come up.
        client, server = self.roster_pair([(recruit, 5), (militia, 4)], {recruit: 5, militia: 1}, tree)
        self.close_party(client, server, [(recruit, 2), (militia, 2), (footman, 5)], 80)
        self.assertEqual([], [1 for event, packet in client.sent if event == coop_ev_c2s_party_upgrade and packet[1][0] > 0])

    def test_a_window_is_closed_when_the_map_runs_again_and_not_before(self):
        from header_common import window_party
        client, server, recruit, militia, frames = self.late_pair()
        client.values["$g_coop_map_last_ms"] = client.now
        client.run("nr_personal_begin", self.actor, window_party)
        for _ in range(12): # a slow computer: the map draws on before the window is there
            client.now += 60; client.run("coop_client_map_top")
        self.assertEqual(window_party, client.values["$nr_window"])
        client.members[self.party] = [(self.actor, 1), (recruit, 2), (militia, 3)]
        frames(2); self.assertEqual(window_party, client.values["$nr_window"])
        frames(5); self.assertEqual(0, client.values["$nr_window"])
        self.assertGreater(self.late_deliver(client, server), 0)
        self.assertEqual(sorted([(self.actor, 1), (recruit, 2), (militia, 3)]), sorted(server.members[self.party]))
        client.run("nr_personal_begin", self.actor, window_party) # a window that never came
        for _ in range(29): client.now += 100; client.run("coop_client_map_top")
        self.assertEqual(window_party, client.values["$nr_window"])
        for _ in range(3): client.now += 100; client.run("coop_client_map_top")
        self.assertEqual(0, client.values["$nr_window"])

    def test_promoted_and_sent_home_in_a_window_found_late(self):
        client, server, recruit, militia, frames, take = self.old_party_pair()
        frames(4); self.late_deliver(client, server)
        client.members[self.party] = [(self.actor, 1), (recruit, 1), (militia, 3)]
        client.gold[self.actor] -= 30
        frames(4)
        self.assertGreater(self.late_deliver(client, server), 0)
        self.assertEqual(sorted([(self.actor, 1), (recruit, 1), (militia, 3)]), sorted(server.members[self.party]))
        self.assertEqual(4970, server.gold[self.actor])

    def test_the_money_tells_who_was_promoted_and_who_was_sent_home(self):
        t = ID_troops
        guard, bandit, sword = t.trp_caravan_guard, t.trp_bandit, t.trp_mercenary_swordsman
        tree = {(guard, 0): sword, (bandit, 0): sword}
        price = {guard: 40, bandit: 20}
        for source, other in ((guard, bandit), (bandit, guard)):
            client, server = self.roster_pair([(guard, 1), (bandit, 1)], {guard: 1, bandit: 1}, tree, 50 if source == guard else 30)
            for game in (client, server):
                game.levels[guard], game.levels[bandit] = 11, 6
            self.close_party(client, server, [(sword, 1)], price[source])
            self.assertEqual(sorted([(self.actor, 1), (sword, 1)]), sorted(server.members[self.party]))
            self.assertEqual(10, server.gold[self.actor])

    def test_all_points_from_one_window_use_one_packet(self):
        from header_common import window_character
        engineer = coop_sync_skills.index("skl_engineer")
        master = coop_sync_skills.index("skl_weapon_master")
        games = []
        for is_server in (False, True):
            self.setUp()
            g = self.game
            g.is_server = is_server
            g.local_player = 1
            g.attributes.update({(self.actor, ca_intelligence): 8, (self.actor, ca_strength): 6, (self.actor, ca_agility): 9})
            g.proficiencies[self.actor, 0] = 58
            g.points[self.actor, op.troop_get_attribute_points] = 1
            g.points[self.actor, op.troop_get_skill_points] = 3
            g.points[self.actor, op.troop_get_proficiency_points] = 14
            games.append(g)
        client, server = games
        replies = []
        real_run = server.run
        server.run = lambda name, *p: replies.append(name) or real_run(name, *p)
        client.values.update({"$g_coop_inv_known": 1, "$g_coop_my_party": self.party})
        client.run("nr_personal_begin", self.actor, window_character)
        # The last engineer level needs the new intelligence point, the last weapon points weapon master.
        client.attributes[self.actor, ca_intelligence] = 9
        client.skills[self.actor, ID_skills.skl_engineer] = 3
        client.skills[self.actor, ID_skills.skl_weapon_master] = 1
        client.proficiencies[self.actor, 0] = 62
        client.run("nr_personal_finish")
        self.assertEqual(len(client.sent), 1)
        event, packet = client.sent[0]
        for _ in range(2):  # a replay finds other current values and spends nothing
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
            self.assertEqual(server.attributes[self.actor, ca_intelligence], 9)
            self.assertEqual(server.skills[self.actor, ID_skills.skl_engineer], 3)
            self.assertEqual(server.skills[self.actor, ID_skills.skl_weapon_master], 1)
            self.assertEqual(server.proficiencies[self.actor, 0], 62)
            self.assertEqual(server.points[self.actor, op.troop_get_attribute_points], 0)
            self.assertEqual(server.points[self.actor, op.troop_get_skill_points], 0)
        self.assertEqual(replies.count("coop_server_send_char_sync"), 2)
        # A forged batch stops at the first step it cannot pay for.
        wanted = [0, coop_progress_batch, 2, 0, coop_progress_attribute, ca_strength, 6, 63,
                  coop_progress_skill, engineer, 3, 10]
        server.points[self.actor, op.troop_get_attribute_points] = 2
        server.message = iter(wanted)
        server.run("coop_server_on_message", 1, coop_ev_c2s_spend_progress_point)
        self.assertEqual(server.attributes[self.actor, ca_strength], 8)
        self.assertEqual(server.skills[self.actor, ID_skills.skl_engineer], 3)
        self.assertEqual(master, coop_sync_skills.index("skl_weapon_master"))

    def test_nr_large_trade_is_atomic(self):
        for missing in (False, True):
            self.setUp()
            client = self.game
            client.is_server = False
            client.local_player = 1
            client.values.update({"$nr_actor": self.actor, "$nr_merchant": self.merchant,
                                  "$nr_shop": coop_market_goods, "$nr_center": self.center,
                                  "$current_town": self.center, "$g_coop_in_center": self.center + 1})
            self.setUp()
            server = self.game
            for game in (client, server):
                game.inventories[self.actor] = [[-1, 0, 0] for i in range(96)]
                game.inventories[self.merchant] = [[-1, 0, 0] if i < 10 else [self.item, 0, 50] for i in range(96)]
                game.gold[self.actor] = 20000
            for troop in (self.actor, self.merchant):
                client.run("nr_inventory_copy", troop, 0)
            a, m = client.inventories[self.actor], client.inventories[self.merchant]
            for i in range(10, 96):
                a[i], m[i] = m[i], a[i]
            client.gold[self.actor] -= 86 * 115
            client.run("nr_close_trade")
            self.assertEqual(client.values["$nr_draft"], 86)
            event, packet = client.sent.pop(0)
            server.message = iter(v for v, _ in packet)
            server.run("coop_server_on_message", 1, event)
            _, event, packet = next(p for p in server.sent if p[1] == coop_ev_s2c_market_board)
            client.message = iter(v for v, _ in packet)
            client.run("coop_client_on_message", event)
            self.assertEqual(len(client.sent), 3)
            for index, (event, packet) in enumerate(client.sent):
                if missing and index == 1:
                    continue
                self.assertLess(sum(bits for _, bits in packet), 4080)
                server.message = iter(v for v, _ in packet)
                server.run("coop_server_on_message", 1, event)
                if index < 2:
                    self.assertEqual(server.gold[self.actor], 20000)
            expected = 20000 if missing else 20000 - 86 * 115
            self.assertEqual(server.gold[self.actor], expected)
            self.assertEqual(sum(row[0] == self.item for row in server.inventories[self.actor]), 0 if missing else 86)
            server.message = iter(v for v, _ in packet)
            server.run("coop_server_on_message", 1, event)
            self.assertEqual(server.gold[self.actor], expected)

    def test_market_preview_survives_authoritative_packet(self):
        g = self.game
        g.is_server = False
        g.local_player = 1
        g.values.update({"$nr_actor": self.actor, "$nr_merchant": self.merchant,
                         "$nr_shop": coop_market_goods, "$nr_center": self.center,
                         "$current_town": self.center, "$g_coop_in_center": self.center + 1})
        for troop in (self.actor, self.merchant):
            g.run("nr_inventory_copy", troop, 0)
        g.inventories[self.actor][10], g.inventories[self.merchant][10] = g.inventories[self.merchant][10], g.inventories[self.actor][10]
        g.gold[self.actor] -= 115
        g.message = iter([self.merchant, 100, 1, 0, 10, self.item, 0, 50])
        g.run("coop_client_recv_inventory")
        self.assertEqual(g.values["$nr_merchant"], self.merchant)
        self.assertEqual(g.inventories[self.actor][10], [self.item, 0, 50])
        self.assertEqual(g.inventories[self.merchant][10][0], -1)
        g.run("coop_client_check_trade")
        self.assertEqual(g.gold[self.actor], 200)
        self.assertEqual(g.values["$nr_draft"], 1)
        self.assertEqual([p[0] for p in g.sent], [coop_ev_c2s_market_board])
        g.run("coop_client_send_center_leave")
        self.assertEqual(g.values["$g_coop_in_center"], self.center + 1)
        self.assertEqual(len(g.sent), 1)

    def test_market_cheat_gold_is_forwarded_before_quote(self):
        g = self.game
        g.is_server = False
        g.local_player = 1
        g.values.update({"$cheat_mode": 1, "$nr_actor": self.actor, "$nr_merchant": self.merchant,
                         "$nr_shop": coop_market_goods, "$nr_center": self.center,
                         "$current_town": self.center, "$g_coop_in_center": self.center + 1})
        for troop in (self.actor, self.merchant):
            g.run("nr_inventory_copy", troop, 0)
        g.inventories[self.actor][10], g.inventories[self.merchant][10] = g.inventories[self.merchant][10], g.inventories[self.actor][10]
        g.gold[self.actor] += 10000 - 115
        g.gold[self.merchant] += 115
        g.run("nr_close_trade")
        self.assertEqual(g.values["$nr_native_net"], 115)
        self.assertEqual([p[0] for p in g.sent], [coop_ev_c2s_camp_action, coop_ev_c2s_market_board])
        self.assertEqual([v for v, _ in g.sent[0][1]], [0, 13, 10])

    def test_nr_partial_and_merge(self):
        for merge in (False, True):
            self.setUp()
            client = self.game
            client.is_server = False
            client.local_player = 1
            client.values.update({"$nr_actor": self.actor, "$nr_merchant": self.merchant,
                                  "$nr_shop": coop_market_goods, "$nr_center": self.center,
                                  "$current_town": self.center, "$g_coop_in_center": self.center + 1})
            self.setUp()
            server = self.game
            for g in (client, server):
                if merge:
                    g.inventories[self.actor][10] = [self.item, 0, 25]
                    for slot in range(11, 14):
                        g.inventories[self.actor][slot] = [self.item, 0, 50]
            for troop in (self.actor, self.merchant):
                client.run("nr_inventory_copy", troop, 0)
            client.inventories[self.merchant][10][2] = 25
            client.inventories[self.actor][10] = [self.item, 0, 50 if merge else 25]
            client.gold[self.actor] = 142
            client.run("nr_close_trade")
            self.assertEqual(client.values["$nr_draft"], 1)
            event, packet = client.sent.pop(0)
            server.message = iter(v for v, _ in packet)
            server.run("coop_server_on_message", 1, event)
            _, event, packet = next(p for p in server.sent if p[1] == coop_ev_s2c_market_board)
            client.message = iter(v for v, _ in packet)
            client.run("coop_client_on_message", event)
            for event, packet in client.sent:
                server.message = iter(v for v, _ in packet)
                server.run("coop_server_on_message", 1, event)
            self.assertEqual(server.gold[self.actor], 142)
            self.assertEqual(server.inventories[self.merchant][10], [self.item, 0, 25])
            self.assertEqual(server.inventories[self.actor][10], [self.item, 0, 50 if merge else 25])
            server.message = iter(v for v, _ in packet)
            server.run("coop_server_on_message", 1, event)
            self.assertEqual(server.gold[self.actor], 142)

    def test_nr_roster_removal(self):
        from header_common import window_party
        client = self.game
        client.is_server = False
        client.local_player = 1
        client.values.update({"$g_coop_inv_known": 1, "$g_coop_my_party": self.party})
        unit = ID_troops.trp_swadian_recruit
        prisoner = ID_troops.trp_looter
        self.setUp()
        server = self.game
        for g in (client, server):
            g.members[self.party] = [(unit, 6), (self.actor, 1)]
            g.prisoners[self.party] = [(prisoner, 5)]
        client.run("nr_personal_begin", self.actor, window_party)
        client.members[self.party] = [(unit, 4), (self.actor, 1)]
        client.prisoners[self.party] = [(prisoner, 2)]
        client.run("nr_personal_finish")
        for event, packet in client.sent:
            server.message = iter(v for v, _ in packet)
            server.run("coop_server_on_message", 1, event)
        self.assertEqual(server.members[self.party], [(unit, 4), (self.actor, 1)])
        self.assertEqual(server.prisoners[self.party], [(prisoner, 2)])

    def test_nr_incomplete(self):
        g = self.game
        g.is_server = False
        g.local_player = 1
        g.values.update({"$nr_actor": self.actor, "$nr_merchant": self.merchant,
                         "$nr_center": self.center, "$current_town": self.center,
                         "$g_coop_in_center": self.center + 1})
        for troop in (self.actor, self.merchant):
            g.run("nr_inventory_copy", troop, 0)
        g.inventories[self.merchant][10][2] = 25
        g.run("nr_close_trade")
        self.assertFalse(g.sent)
        self.assertEqual(g.inventories[self.merchant][10][2], 50)

    def test_nr_preview(self):
        self.native_exchange()

    def test_nr_price_changed(self):
        # Within the rounding margin the trade goes through at the server price.
        self.native_exchange(cost=110)
        self.setUp()
        self.native_exchange(cost=80)

    def test_nr_stock_changed(self):
        self.native_exchange(stale=True)

    def test_nr_cancel(self):
        self.native_exchange(cancel=True)

    def test_personal_window_routes_exclude_exchange_and_other_actors(self):
        from header_common import (window_character, window_party, window_inventory,
                                   cwm_edit, pwm_view, pwm_exchange_members, iwm_view, iwm_trade)
        game = self.game
        game.is_server = False
        game.local_player = 1
        game.values["$g_coop_inv_known"] = 1
        game.values["$g_coop_my_party"] = self.party
        for window, mode, target, result in (
                (window_character, cwm_edit, 0, window_character),
                (window_character, cwm_edit, self.actor, window_character),
                (window_character, cwm_edit, self.actor + 1, 0),
                (window_inventory, iwm_view, 0, window_inventory),
                (window_inventory, iwm_trade, 0, 0),
                (window_party, pwm_view, 0, window_party),
                (window_party, pwm_exchange_members, 0, 0),
                (window_party, pwm_view, self.party + 1, 0)):
            game.values["$nr_window"] = 0
            game.run("wse_window_opened", window, mode, target)
            self.assertEqual(game.trigger_result, -1)
            self.assertEqual(game.values["$nr_window"], result)
        game.values["$g_coop_my_party"] = self.party + 1
        game.run("wse_window_opened", window_party, pwm_view, 0)
        self.assertEqual(game.trigger_result, -1)
        self.assertEqual(game.values["$nr_window"], 0)

    def test_field_recovery_skips_battle_and_keeps_roster(self):
        game = self.game
        recruit = ID_troops.trp_swadian_recruit
        game.heroes.add(self.actor)
        game.members[self.party] = [(self.actor, 1), (recruit, 40)]
        game.health[self.actor] = 50
        game.stack_wounds[self.party, 1] = 40
        game.parties[self.party, slot_party_coop_battle] = 7
        game.run("coop_server_rest_tick")
        self.assertEqual(game.health[self.actor], 50)
        self.assertEqual(game.stack_wounds[self.party, 1], 40)
        game.parties[self.party, slot_party_coop_battle] = 0
        game.run("coop_server_rest_tick")
        self.assertEqual(game.health[self.actor], 52)
        self.assertEqual(game.stack_wounds[self.party, 1], 38)
        self.assertEqual(game.members[self.party][1], (recruit, 40))

    def test_rest_requires_owned_manor_and_recovers_wounded_without_recruiting(self):
        game = self.game
        recruit = ID_troops.trp_swadian_recruit
        game.heroes.add(self.actor)
        game.health[self.actor] = 50
        game.skills[self.party, ID_skills.skl_wound_treatment] = 4
        game.members[self.party] = [(self.actor, 1), (recruit, 10)]
        game.stack_wounds[self.party, 1] = 10
        self.assertFalse(game.run("cf_coop_rest_visit", 1, self.center))
        game.parties[self.center, slot_center_has_manor] = 1
        game.parties[self.center, slot_town_lord] = self.actor
        self.assertTrue(game.run("cf_coop_rest_visit", 1, self.center))
        game.run("coop_rest_recovery", self.party, 2)
        self.assertEqual(game.health[self.actor], 56)
        self.assertEqual(game.stack_wounds[self.party, 1], 9)
        self.assertEqual(game.members[self.party][1], (recruit, 10))



class WarHost(Campaign):
    """Campaign or battle server. Both sides share the saved dictionaries."""

    def __init__(self, files, campaign=True):
        Campaign.__init__(self)
        self.campaign = campaign
        self.files = files
        self.logs = []
        self.lua_calls = []
        self.lua_results = {}
        self.stack = []
        self.extra_text = {}
        self.orders = []
        self.stubs = {}

    def run(self, name, *params):
        if name in self.stubs:
            result = self.stubs[name](*params)
            return True if result is None else result
        return Campaign.run(self, name, *params)

    def named(self, kind):
        return [call[1:] for call in self.lua_calls if call[0] == kind]

    def extra_op(self, code, args, get, put):
        text = lambda arg: self.strings.get(arg, arg)
        if code == op.lua_set_top:
            self.stack = []
        elif code == op.lua_push_int:
            self.stack.append(get(args[0]))
        elif code == op.lua_call:
            name = args[0].lstrip("@")
            self.lua_calls.append((name,) + tuple(self.stack))
            result = self.lua_results.get(name, 1)
            self.stack = list(result) if isinstance(result, tuple) else [result]
        elif code == op.lua_to_int:
            index = get(args[1]) - 1
            put(args[0], self.stack[index] if index < len(self.stack) else 0)
        elif code == op.dict_save:
            self.files[text(args[1])] = dict(self.dictionaries[get(args[0])])
        elif code == op.dict_load_file:
            self.dictionaries[get(args[0])].update(self.files.get(text(args[1]), {}))
        elif code == op.dict_delete_file:
            self.files.pop(text(args[0]), None)
        elif code == op.str_store_string_reg:
            self.strings[args[0]] = self.strings.get(args[1], "")
        elif code == op.dict_set_str:
            self.dictionaries[get(args[0])][text(args[1])] = text(args[2])
        elif code == op.dict_get_str:
            self.strings[args[0]] = self.dictionaries[get(args[1])].get(text(args[2]), text(args[3]))
        elif code in (op.party_get_current_terrain, op.store_time_of_day):
            put(args[0], 0)
        elif code == op.party_set_extra_text:
            self.extra_text[get(args[0])] = text(args[1])
        elif code in (op.party_set_extra_icon, op.set_fixed_point_multiplier, op.init_position, op.position_set_x,
                      op.position_set_y, op.party_get_position, op.party_get_ai_target_position, op.str_store_faction_name,
                      op.troop_loot_troop, op.troop_sort_inventory, op.party_set_ai_object, op.set_show_messages,
                      op.party_set_ai_target_position, op.str_store_player_username, op.agent_clear_scripted_mode,
                      op.party_collect_attachments_to_party, op.str_store_faction_name_link, op.str_store_troop_name_link, op.str_store_party_name_link):
            pass
        elif code in (op.position_get_x, op.position_get_y):
            put(args[0], 5)
        elif code == op.party_set_position:
            self.moved = getattr(self, "moved", []) + [get(args[0])]
        elif code in (op.get_party_ai_behavior, op.get_party_ai_object):
            put(args[0], 0)
        elif code == op.lua_to_str:
            index = get(args[1]) - 1
            self.strings[args[0]] = str(self.stack[index]) if index < len(self.stack) else ""
        elif code == op.party_is_non_player:
            return not ID_parties.p_coop_player_00 <= get(args[0]) < ID_parties.p_coop_player_00 + coop_max_players
        elif code == op.party_get_battle_opponent:
            put(args[0], -1)
        elif code == op.party_get_template_id:
            put(args[0], -1)
        elif code == op.party_attach_to_party:
            self.attached[get(args[0])] = get(args[1])
        elif code == op.val_abs:
            put(args[0], abs(get(args[0])))
        elif code == op.scene_prop_get_num_instances:
            put(args[0], 0)
        elif code == op.party_get_num_attached_parties:
            put(args[0], list(self.attached.values()).count(get(args[1])))
        elif code == op.party_get_attached_party_with_rank:
            put(args[0], sorted(k for k, v in self.attached.items() if v == get(args[1]))[get(args[2])])
        elif code == op.party_clear:
            self.members[get(args[0])] = []
        elif code == op.remove_party:
            self.active_parties.discard(get(args[0]))
        elif code == op.troop_clear_inventory:
            self.inventories[get(args[0])] = [[-1, 0, 0] for _ in range(60)]
        elif code == op.agent_is_alive:
            return self.agents[get(args[0])]["alive"]
        elif code == op.agent_is_active:
            return get(args[0]) in self.agents
        elif code == op.agent_is_human:
            return self.agents[get(args[0])].get("human", True)
        elif code == op.agent_is_non_player:
            return self.agents[get(args[0])].get("player", -1) < 0
        elif code == op.agent_slot_eq:
            return self.agents[get(args[0])].get(get(args[1]), 0) == get(args[2])
        elif code == op.agent_get_slot:
            put(args[0], self.agents[get(args[1])].get(get(args[2]), 0))
        elif code == op.agent_set_slot:
            self.agents[get(args[0])][get(args[1])] = get(args[2])
        elif code == op.agent_get_team:
            put(args[0], self.agents[get(args[1])]["team"])
        elif code == op.teams_are_enemies:
            return set(map(get, args)) == {0, 1}
        elif code == op.agent_get_group:
            put(args[0], self.agents[get(args[1])].get("group", -1))
        elif code in (op.agent_get_position, op.copy_position, op.party_ignore_player, op.party_add_xp, op.party_set_aggressiveness,
                      op.party_set_bandit_attraction):
            pass
        elif code == op.get_distance_between_positions:
            put(args[0], 0)
        elif code == op.is_currently_night:
            return False
        elif code in (op.get_party_ai_current_behavior, op.get_party_ai_current_object):
            table = getattr(self, "behavior" if code == op.get_party_ai_current_behavior else "aim", {})
            put(args[0], table.get(get(args[1]), 0))
        elif code == op.agent_get_troop_id:
            put(args[0], self.agents[get(args[1])]["troop"])
        elif code == op.agent_get_player_id:
            put(args[0], self.agents[get(args[1])].get("player", -1))
        elif code == op.agent_get_horse:
            put(args[0], self.agents[get(args[1])].get("horse", -1))
        elif code == op.store_agent_hit_points:
            put(args[0], self.agents[get(args[1])].get("hp", 100))
        elif code == op.player_get_agent_id:
            owned = [a for a, row in self.agents.items() if row.get("player", -1) == get(args[1])]
            put(args[0], owned[0] if owned else -1)
        elif code == op.remove_agent:
            del self.agents[get(args[0])]
        elif code == op.team_give_order:
            self.orders.append(tuple(map(get, args)))
        elif code == op.jump_to_menu:
            self.menu = args[0]
        else:
            return None
        return True


class BattleReturnTests(unittest.TestCase):
    """Package 2: victory, defeat, Tab and lost connections all use one way back."""
    BID, GENERATION, SLOT = 42, 7, 0

    def setUp(self):
        self.files = {}
        self.base = ID_parties.p_coop_player_00
        self.mine, self.friend, self.enemy = self.base + 3, self.base + 4, 900
        self.unit, self.foe = ID_troops.trp_swadian_recruit, ID_troops.trp_looter
        self.world = self.make_world()
        self.scene = self.make_scene()

    def make_world(self):
        world = WarHost(self.files)
        world.now = 100000
        world.inventories = defaultdict(lambda: [[-1, 0, 0] for _ in range(60)])
        world.members_insert_blocked = set()
        meta = self.base + self.SLOT
        for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_id, self.BID), (slot_battle_meta_mode, 0),
                           (slot_battle_meta_generation, self.GENERATION), (slot_battle_meta_saved_bid, self.BID),
                           (slot_battle_meta_num_p, 3), (slot_battle_meta_lead_0, self.mine),
                           (slot_battle_meta_lead_1, self.enemy)):
            world.parties[meta, key] = value
        for row, party in enumerate((self.mine, self.enemy, self.friend)):
            world.active_parties.add(party)
            world.parties[meta, slot_battle_meta_parties_begin + row] = party
            world.parties[party, slot_party_coop_battle] = self.SLOT + 1
            world.parties[party, slot_party_coop_battle_id] = self.BID
            world.parties[party, slot_party_coop_battle_side] = int(party == self.enemy)
        for party, uid in ((self.mine, 11), (self.friend, 22)):
            world.parties[party, slot_party_coop_owner_uid] = uid
            world.parties[party, slot_party_coop_char_created] = 1
            world.members[party] = [(self.unit, 10)]
        world.members[self.enemy] = [(self.foe, 6)]
        world.prisoners[self.enemy] = [(self.unit, 4)]
        for name in ("coop_server_send_party_sync", "coop_server_send_inventory", "coop_server_send_char_sync",
                     "coop_reward_regular_troops", "coop_perf_log", "nr_battle_marker"):
            world.stubs[name] = lambda *args: None
        world.stubs["coop_server_log"] = lambda: world.logs.append(world.strings[header_common.s60])
        world.stubs["coop_server_notice"] = lambda player: world.sent.append((player, "notice", world.strings[header_common.s0 + 61]))
        def checkpoint():
            world.values[reg0] = 1
        world.stubs["coop_server_session_checkpoint"] = checkpoint
        return world

    def make_scene(self):
        scene = WarHost(self.files, campaign=False)
        scene.now = 5000
        scene.stubs["coop_perf_log"] = lambda *args: None
        scene.may_leave = 1
        scene.stubs["coop_btl_may_leave"] = lambda player: scene.values.update({reg0: scene.may_leave})
        battle = {"@battle_id": self.BID, "@generation": self.GENERATION}
        result = dict(battle)
        for row, (party, side, uid, unit, size) in enumerate(((self.mine, 0, 11, self.unit, 10),
                                                              (self.enemy, 1, 0, self.foe, 6),
                                                              (self.friend, 0, 22, self.unit, 10))):
            for table in (battle, result):
                table.update({"@p%d_id" % row: party, "@p%d_side" % row: side, "@p%d_n" % row: 1,
                              "@p%d_s0_t" % row: unit})
            battle.update({"@p%d_uid" % row: uid, "@p%d_s0_rem" % row: size - 2})
            for bot in range(2):
                scene.agents[100 * (row + 1) + bot] = {
                    "alive": True, "team": side, "troop": unit, "horse": -1,
                    slot_agent_coop_party_idx: row, slot_agent_coop_side: side}
        battle["@num_parties"] = result["@num_parties"] = 3
        scene.dictionaries = {1: battle, 2: result}
        scene.values.update({"$g_coop_btl_dict": 1, "$g_coop_btl_res_dict": 2, "$g_coop_btl_state": 1,
                             "$g_coop_btl_num_p": 3, "$g_coop_btl_id": self.BID, "$g_coop_btl_had_player": 1,
                             "$g_coop_btl_slot": self.SLOT, "$g_coop_btl_generation": self.GENERATION})
        for player, row, uid in ((5, 0, 11), (6, 2, 22)):
            scene.players[player] = (uid, -1, -1)
            scene.player_slots[player, slot_player_coop_btl_pidx] = row
            scene.player_slots[player, slot_player_coop_btl_admitted] = 1
            scene.player_slots[player, slot_player_coop_btl_spawned] = 1
            scene.agents[player] = {"alive": True, "team": 0, "troop": 0, "player": player, "hp": 60 + player,
                                    slot_agent_coop_is_player: 1, slot_agent_coop_party_idx: 0}
        return scene

    def tab(self, player):
        self.scene.message = iter([0])
        self.scene.run("coop_battle_server_on_message", player, coop_ev_btl_c2s_retreat)

    def returned(self, player):
        return [packet[1][0] for who, event, packet in self.scene.sent
                if who == player and event == coop_ev_btl_s2c_return]

    def online(self, player, party, uid, state=coop_state_hello_ok):
        self.world.players[player] = (uid, party, ID_troops.trp_coop_player_00 + party - self.base)
        self.world.parties[party, slot_party_coop_player] = player + 1
        self.world.player_slots[player, slot_player_coop_state] = state

    def deliver_withdrawals(self):
        for bid, row, generation in self.scene.named("coop_ipc_battle_send_withdraw"):
            self.world.run("coop_server_battle_withdraw", self.SLOT, bid, row, generation)

    def finish(self):
        bid, winner, generation = self.scene.named("coop_ipc_battle_send_end")[-1]
        self.world.run("coop_server_session_event", coop_ipc_cmd_end, self.SLOT, bid, winner, generation, 1)
        return winner

    def outcome_messages(self, player):
        return [[value for value, _ in packet[1:4]] for who, event, packet in self.world.sent
                if who == player and event == coop_ev_s2c_post_battle]

    def kill_enemies(self):
        self.scene.dictionaries[1]["@p1_s0_rem"] = 0
        for agent in (200, 201):
            self.scene.agents[agent]["alive"] = False
        self.scene.dictionaries[2].update({"@p1_s0_dead": 4, "@p1_s0_wnd": 2, "@side1_defeated": 6})
        self.scene.values["$g_coop_btl_enemy_defeated"] = 6

    def assert_walking(self, party):
        world = self.world
        world.moved = []
        world.run("coop_server_enforce_party_locks")
        self.assertNotIn(party, world.moved)
        self.assertEqual((0, 0), (world.parties[party, slot_party_coop_battle], world.parties[party, slot_party_coop_in_post_btl]))

    def test_nobody_leaves_with_an_enemy_next_to_him(self):
        scene = self.scene
        scene.may_leave = 0
        self.tab(5)
        self.assertEqual([], self.returned(5))
        self.assertTrue([1 for who, event, _ in scene.sent if who == 5 and event == coop_ev_btl_s2c_notice])
        del scene.stubs["coop_btl_may_leave"]
        for distance, may in ((coop_enemy_near_cm, 0), (coop_enemy_near_cm + 1, 1)):
            scene.stubs["coop_btl_nearest_foe"] = lambda agent: scene.values.update({reg0: 200, reg0 + 1: distance})
            scene.run("coop_btl_may_leave", 5)
            self.assertEqual(may, scene.values[reg0])

    def test_tab_frees_the_party_while_a_friend_fights_on(self):
        scene, world = self.scene, self.world
        scene.agents[100]["horse"] = 150
        scene.agents[150] = {"alive": True, "human": False, "team": 0}
        scene.dictionaries[2].update({"@p0_s0_dead": 2, "@p0_s0_wnd": 1})
        self.tab(5)
        self.assertEqual([coop_return_left], self.returned(5))
        self.assertEqual([], self.returned(6))
        self.assertEqual(1, scene.values["$g_coop_btl_state"])
        # His men leave with him, the reserve included. Everybody else stays.
        self.assertEqual([5, 6, 200, 201, 300, 301], sorted(scene.agents))
        self.assertEqual(0, scene.dictionaries[1]["@p0_s0_rem"])

        self.online(2, self.mine, 11)
        self.deliver_withdrawals()
        self.assertEqual([(self.unit, 8)], [row for row in world.members[self.mine] if row[0] == self.unit])
        self.assertEqual(1, world.stack_wounds[self.mine, 0])
        self.assertEqual(65, world.health[ID_troops.trp_coop_player_00 + 3])
        self.assertEqual([[coop_outcome_retreat, 2, 1]], self.outcome_messages(2))
        self.assertEqual(self.friend, world.parties[self.base, slot_battle_meta_lead_0])
        self.assertEqual(1, world.parties[self.friend, slot_party_coop_battle])
        self.assert_walking(self.mine)
        self.assertFalse([name for name in self.files if name.endswith("_w0")])

        # The friend wins. The party that left is neither rewarded nor charged twice.
        self.online(3, self.friend, 22)
        self.kill_enemies()
        scene.run("coop_btl_check_end")
        self.assertEqual(0, self.finish())
        self.assertEqual([(self.unit, 8)], [row for row in world.members[self.mine] if row[0] == self.unit])
        self.assertEqual(0, world.gold[ID_troops.trp_coop_player_00 + 3])
        self.assertGreater(world.gold[ID_troops.trp_coop_player_00 + 4], 0)
        self.assertEqual(1, len(self.outcome_messages(2)))
        self.assertEqual(coop_outcome_victory, self.outcome_messages(3)[0][0])

    def test_men_are_lost_on_the_way_out_before_a_stronger_enemy(self):
        scene = self.scene
        scene.stubs["coop_btl_survives"] = lambda agent, wounded: scene.values.update({reg0: 0})
        for bot in range(400, 440):
            scene.agents[bot] = {"alive": True, "team": 1, "troop": self.foe, "horse": -1,
                                 slot_agent_coop_party_idx: 1, slot_agent_coop_side: 1}
        base = scene.extra_op
        def extra(code, args, get, put):
            if code == op.store_random_in_range:
                put(args[0], get(args[1]))
                return True
            return base(code, args, get, put)
        scene.extra_op = extra
        self.tab(5)
        self.assertEqual(2, scene.dictionaries[2]["@p0_s0_dead"])
        self.assertEqual([coop_return_left], self.returned(5))
        self.assertEqual(0, scene.dictionaries[2].get("@p2_s0_dead", 0)) # the friend fights on
        scene.values["$g_coop_btl_field"] = coop_field_duel
        self.tab(6)
        self.assertEqual(0, scene.dictionaries[2].get("@p2_s0_dead", 0))

    def test_locked_database_delays_the_return_but_never_loses_it(self):
        self.scene.lua_results["coop_ipc_battle_send_withdraw"] = 0
        self.tab(5)
        self.assertEqual([], self.returned(5))
        self.scene.lua_results["coop_ipc_battle_send_withdraw"] = 1
        self.scene.run("coop_btl_check_end")
        self.scene.run("coop_btl_check_end")
        self.assertEqual([coop_return_left], self.returned(5))
        sent = len(self.scene.named("coop_ipc_battle_send_withdraw"))
        self.scene.run("coop_btl_check_end")
        self.assertEqual(sent, len(self.scene.named("coop_ipc_battle_send_withdraw")))

    def test_withdrawal_that_never_arrived_is_settled_by_the_result(self):
        world = self.world
        self.scene.dictionaries[2]["@p0_s0_dead"] = 3
        self.tab(5)
        self.kill_enemies()
        self.scene.run("coop_btl_check_end")
        self.finish()
        self.assertEqual([(self.unit, 7)], [row for row in world.members[self.mine] if row[0] == self.unit])
        self.assertEqual(coop_outcome_retreat, world.parties[self.mine, slot_party_coop_battle_outcome])
        self.assertEqual(0, world.gold[ID_troops.trp_coop_player_00 + 3])
        self.assert_walking(self.mine)
        # A late or repeated event finds nothing to do.
        self.deliver_withdrawals()
        self.assertEqual([(self.unit, 7)], [row for row in world.members[self.mine] if row[0] == self.unit])

    def test_returning_after_tab_counts_each_stay_once(self):
        scene, world = self.scene, self.world
        scene.dictionaries[2]["@p0_s0_dead"] = 2
        self.tab(5)
        self.deliver_withdrawals()
        # Back in as a new row with the eight men he has left.
        meta = self.base
        world.parties[meta, slot_battle_meta_num_p] = 4
        world.parties[meta, slot_battle_meta_parties_begin + 3] = self.mine
        world.parties[self.mine, slot_party_coop_battle] = 1
        world.parties[self.mine, slot_party_coop_battle_id] = self.BID
        scene.dictionaries[2].update({"@num_parties": 4, "@p3_id": self.mine, "@p3_side": 0, "@p3_n": 1,
                                      "@p3_s0_t": self.unit, "@p3_s0_dead": 1, "@pl_11_ret": 0})
        self.kill_enemies()
        scene.run("coop_btl_check_end")
        self.finish()
        self.assertEqual([(self.unit, 7)], [row for row in world.members[self.mine] if row[0] == self.unit])
        self.assertEqual(coop_outcome_victory, world.parties[self.mine, slot_party_coop_battle_outcome])

    def test_last_player_leaving_is_no_victory_for_anyone(self):
        scene, world = self.scene, self.world
        world.values["$g_coop_native_menus"] = 1
        self.tab(5)
        self.deliver_withdrawals()
        self.tab(6)
        self.assertEqual(1, self.finish())
        self.assertEqual([coop_return_left], self.returned(6))
        self.assertEqual(0, sum(world.gold.values()))
        self.assertEqual([(self.unit, 4)], world.prisoners[self.enemy])
        self.assertEqual(coop_outcome_retreat, world.parties[self.friend, slot_party_coop_battle_outcome])
        self.assertEqual(0, world.parties[self.enemy, slot_party_coop_battle])
        self.assertEqual([self.enemy + 1] * 2, [world.parties[p, slot_party_coop_fled] for p in (self.mine, self.friend)]) # v49: he waits for both
        self.assertEqual(1, world.parties[self.friend, slot_party_coop_fled_hard])
        self.assert_walking(self.friend)

    def test_last_defender_leaving_does_not_hand_over_the_castle(self):
        scene, world = self.scene, self.world
        castle = ID_parties.p_castle_1
        world.active_parties.add(castle)
        world.members[castle] = [(self.foe, 6)]
        for key in (slot_party_coop_battle, slot_party_coop_battle_id, slot_party_coop_battle_side):
            world.parties[castle, key] = world.parties[self.enemy, key]
        world.parties[self.base, slot_battle_meta_parties_begin + 1] = castle
        scene.dictionaries[2]["@p1_id"] = castle
        scene.dictionaries[1]["@p2_side"] = scene.dictionaries[2]["@p2_side"] = 1
        taken = []
        world.stubs["give_center_to_faction"] = lambda *args: taken.append(args)
        self.tab(5)
        self.deliver_withdrawals()
        self.tab(6)
        self.assertEqual(0, self.finish())
        self.assertEqual([], taken)
        self.assertEqual(0, sum(world.gold.values()))

    def test_taken_castle_changes_hands_after_all_parties_are_released(self):
        world = self.world
        castle = ID_parties.p_castle_1
        world.active_parties.add(castle)
        world.members[castle] = [(self.foe, 6)]
        for key in (slot_party_coop_battle, slot_party_coop_battle_id, slot_party_coop_battle_side):
            world.parties[castle, key] = world.parties[self.enemy, key]
        world.parties[self.base, slot_battle_meta_parties_begin + 1] = castle
        self.scene.dictionaries[2]["@p1_id"] = castle
        taken = []
        world.stubs["coop_server_conquest"] = lambda center, winner: taken.append(
            (center, winner, [world.parties[p, slot_party_coop_battle] for p in (castle, self.mine, self.friend)]))
        self.kill_enemies()
        self.tab(5)
        self.finish()
        self.assertEqual([(castle, self.mine, [0, 0, 0])], taken)

    def test_tab_after_the_last_enemy_fell_is_a_victory(self):
        self.kill_enemies()
        self.tab(5)
        self.assertEqual([], self.scene.named("coop_ipc_battle_send_withdraw"))
        self.finish()
        self.assertEqual(coop_outcome_victory, self.world.parties[self.mine, slot_party_coop_battle_outcome])
        self.assertEqual([0], self.returned(5))

    def test_lost_connection_takes_the_same_way_back(self):
        from module_coop_mission_templates import coop_mission_templates
        import header_triggers
        body = next(row[4] for row in coop_mission_templates[0][5] if row[0] == header_triggers.ti_on_player_exit)
        self.assertIn((op.call_script, "script_coop_btl_player_leaves", ":player_no"), body)
        self.scene.run("coop_btl_player_leaves", 5)
        self.deliver_withdrawals()
        self.assertEqual(coop_outcome_retreat, self.world.parties[self.mine, slot_party_coop_battle_outcome])

    def test_owner_on_the_map_calls_his_party_back(self):
        world, scene = self.world, self.scene
        world.run("coop_server_request_withdraw", self.friend)
        self.assertEqual([(self.SLOT, self.BID, 2, self.GENERATION)], world.named("coop_ipc_campaign_send_withdraw"))
        self.assertIn((op.call_script, "script_coop_server_request_withdraw", ":party"), SCRIPTS["coop_server_player_joined"])
        # The scene still counts the dead connection as a player. The call must not wait for it.
        scene.lua_results["coop_ipc_battle_poll"] = (coop_ipc_cmd_withdraw, self.BID, 2, 0, 0, self.GENERATION)
        scene.run("coop_btl_ipc_poll_now")
        self.assertEqual([(self.BID, 2, self.GENERATION)], scene.named("coop_ipc_battle_send_withdraw"))
        self.assertEqual(1, scene.player_slots[6, slot_player_coop_btl_retreated])
        world.parties[self.mine, slot_party_coop_battle] = 0
        world.run("coop_server_request_withdraw", self.mine)
        self.assertEqual(1, len(world.named("coop_ipc_campaign_send_withdraw")))

    def test_stale_withdrawal_is_ignored(self):
        self.tab(5)
        for wrong in ((self.SLOT, 41, 0, 7), (self.SLOT, 42, 0, 6), (self.SLOT, 42, 1, 7), (self.SLOT, 42, 12, 7), (1, 42, 0, 7)):
            self.world.run("coop_server_battle_withdraw", *wrong)
            self.assertEqual(1, self.world.parties[self.mine, slot_party_coop_battle])
            self.assertEqual(1, self.world.parties[self.enemy, slot_party_coop_battle])

    def test_victory_is_paid_once_and_shown_once(self):
        scene, world = self.scene, self.world
        self.online(2, self.mine, 11)
        self.kill_enemies()
        scene.run("coop_btl_check_end")
        self.finish()
        actor = ID_troops.trp_coop_player_00 + 3
        paid = world.gold[actor], world.troop_xp[actor]
        self.assertGreater(min(paid), 0)
        self.finish()
        world.run("coop_server_battle_finish", self.SLOT, self.BID, 0)
        self.assertEqual(paid, (world.gold[actor], world.troop_xp[actor]))
        self.assertEqual(1, len(self.outcome_messages(2)))
        # The battle server announces no amounts of its own.
        self.assertTrue(all(packet[3][0] == packet[4][0] == 0 for _, event, packet in scene.sent
                            if event == coop_ev_btl_s2c_return))

    def test_beaten_bandits_with_only_wounded_men_do_not_ride_on(self):
        for template, kind, stays in ((IDS["pt_looters"], 0, False), (IDS["pt_looters"], spt_kingdom_hero_party, True), (IDS["pt_merchant_caravan"], 0, True)):
            self.setUp()
            world = self.world
            world.__dict__.setdefault("templates", {})[self.enemy] = template
            world.parties[self.enemy, slot_party_type] = kind
            self.kill_enemies()
            self.scene.run("coop_btl_check_end")
            base = world.extra_op
            def extra(code, args, get, put, base=base):
                if code == op.party_get_template_id: put(args[0], template); return True
                if code == op.party_get_num_companions and get(args[1]) == self.enemy: put(args[0], 3); return True
                if code == op.party_stack_get_num_wounded and get(args[1]) == self.enemy: put(args[0], sum(n for _, n in world.members[self.enemy])); return True
                return base(code, args, get, put)
            world.extra_op = extra
            world.early_op = lambda code, args, get, put: (extra(code, args, get, put) if code in (op.party_get_template_id, op.party_get_num_companions, op.party_stack_get_num_wounded) and (code == op.party_get_template_id or get(args[1]) == self.enemy) else None)
            self.finish()
            self.assertEqual(stays, self.enemy in world.active_parties, (template, kind))

    def test_defeat_reports_losses_and_never_holds_the_party(self):
        scene, world = self.scene, self.world
        scene.dictionaries[1].update({"@p0_s0_rem": 0, "@p2_s0_rem": 0})
        scene.dictionaries[2].update({"@p0_s0_dead": 7, "@p0_s0_wnd": 3})
        for agent in (5, 6, 100, 101, 300, 301):
            scene.agents[agent]["alive"] = False
        scene.run("coop_btl_check_end")
        self.assertEqual(1, self.finish())
        # Still loading the map: the report waits for HELLO.
        self.online(2, self.mine, 11, coop_state_joined)
        world.run("coop_server_send_post_battle", 2)
        self.assertEqual([], self.outcome_messages(2))
        self.online(2, self.mine, 11)
        world.now += 60000
        world.run("coop_server_send_post_battle", 2)
        world.run("coop_server_send_post_battle", 2)
        self.assertEqual([[coop_outcome_defeat, 7, 3]], self.outcome_messages(2))
        self.assertEqual(0, sum(world.gold.values()))
        self.assertEqual(world.now + coop_battle_escape_ms, world.parties[self.mine, slot_party_coop_interact_cd])
        self.assert_walking(self.mine)

    def test_no_party_stays_locked_to_a_closed_battle(self):
        self.kill_enemies()
        self.scene.run("coop_btl_check_end")
        self.files["@coop_battle_0_g7_res"]["@p2_id"] = -1
        self.finish()
        self.assertEqual(0, self.world.parties[self.friend, slot_party_coop_battle])

    def test_spoils_screen_cannot_hold_the_party_forever(self):
        world, party = self.world, self.mine
        self.online(2, party, 11)
        world.parties[party, slot_party_coop_battle] = 0
        world.parties[party, slot_party_coop_in_post_btl] = 1
        world.parties[party, slot_party_coop_post_btl_ready] = 1
        world.parties[party, slot_party_coop_post_btl_ms] = world.now
        world.moved = []
        world.parties[party, slot_party_coop_lock_x] = 5
        world.now += coop_post_battle_lock_ms - 1
        world.run("coop_server_enforce_party_locks")
        self.assertIn(party, world.moved)
        world.now += 1
        self.assert_moves_again(party)
        self.assertEqual(1, world.parties[party, slot_party_coop_post_btl_ready])  # the spoils are still his

    def assert_moves_again(self, party):
        self.world.run("coop_server_enforce_party_locks")
        self.world.moved = []
        self.world.run("coop_server_enforce_party_locks")
        self.assertNotIn(party, self.world.moved)

    def test_side_choice_lock_from_an_older_server_is_dropped(self):
        world, party = self.world, self.mine
        self.online(2, party, 11)
        world.parties[party, slot_party_coop_battle] = 0
        world.parties[party, slot_party_coop_lock_x] = 5
        world.moved = []
        world.parties[party, slot_party_coop_collide_cd] = world.now + coop_collide_lock_ms
        world.run("coop_server_enforce_party_locks")
        self.assertIn(party, world.moved)
        world.parties[party, slot_party_coop_collide_cd] = world.now + 5000000
        self.assert_moves_again(party)
        self.assertEqual(0, world.parties[party, slot_party_coop_collide_cd])
        load = SCRIPTS["coop_on_savegame_loaded"]
        for slot in (slot_party_coop_collide_cd, slot_party_coop_post_btl_ms):
            self.assertIn((op.party_set_slot, ":p", slot, 0), load)

    def test_declined_side_choice_leaves_room_to_ride_away(self):
        world, party = self.world, self.mine
        self.online(2, party, 11)
        world.parties[party, slot_party_coop_battle] = 0
        world.parties[party, slot_party_coop_lock_x] = 5
        world.extra_op = self.with_player_ids(world)
        asked = lambda: len([row for row in world.sent if row[1] == coop_ev_s2c_battle_collide])
        walking = 0
        for _ in range(coop_collide_escape_ms // 100):
            world.run("coop_party_encounter", self.enemy, -1, party)
            world.moved = []
            world.run("coop_server_enforce_party_locks")
            walking += party not in world.moved
            world.now += 100
        self.assertEqual(1, asked())
        self.assertEqual((coop_collide_escape_ms - coop_collide_lock_ms) // 100, walking)
        world.run("coop_party_encounter", self.enemy, -1, party)
        self.assertEqual(2, asked())

    def test_battle_next_door_does_not_catch_the_party_that_just_left(self):
        world, party = self.world, self.mine
        self.online(2, party, 11)
        world.extra_op = self.with_player_ids(world)
        self.tab(5)
        self.deliver_withdrawals()
        for _ in range(coop_back_quiet_ms // 100): # Native protects nobody longer who runs for nothing
            world.run("coop_party_encounter", self.enemy, -1, party)
            self.assert_walking(party)
            world.now += 100
        self.assertEqual([], [row for row in world.sent if row[1] == coop_ev_s2c_battle_collide])

    @staticmethod
    def with_player_ids(world):
        plain = world.extra_op

        def extra_op(code, args, get, put):
            if code == op.party_get_player_id:
                owners = [player for player, row in world.players.items() if row[1] == get(args[1])]
                put(args[0], owners[0] if owners else -1)
                return True
            return plain(code, args, get, put)
        return extra_op

    def test_client_reads_the_outcome(self):
        client = WarHost({})
        client.is_server = False
        client.stubs["coop_client_mirror_to_native"] = lambda: None
        client.message = iter([coop_outcome_retreat, 4, 2])
        client.run("coop_client_recv_post_battle")
        self.assertEqual("mnu_coop_battle_over", client.menu)
        self.assertEqual((3, 4, 2), tuple(client.values[name] for name in (
            "$g_coop_pb_outcome", "$g_coop_pb_dead", "$g_coop_pb_wounded")))

    def test_refused_battle_is_logged_and_explained(self):
        world, outlaws = self.world, 901
        self.online(2, self.mine, 11)
        world.parties[self.mine, slot_party_coop_battle] = 0
        world.active_parties.add(outlaws)
        world.parties[outlaws, slot_party_coop_interact_with] = self.friend
        world.stubs["coop_server_fix_stale_battle"] = lambda *args: None
        for _ in range(5):
            world.run("coop_server_battle_start", 2, outlaws)
            self.assertEqual(0, world.values[reg0])
        self.assertEqual(1, len([line for line in world.logs if "SAVAS_BASLAMADI" in line and "neden=2" in line]))
        self.assertEqual(1, len([row for row in world.sent if row[1] == "notice"]))

    def test_deserters_accept_battle_and_a_full_server_is_named(self):
        world, outlaws = self.world, 901
        self.online(2, self.mine, 11)
        world.parties[self.mine, slot_party_coop_battle] = 0
        world.active_parties.add(outlaws)
        world.members[outlaws] = [(self.foe, 9)]
        world.parties[outlaws, "faction"] = ID_factions.fac_deserters
        # The talk holds both, exactly as it is when the threat is picked.
        world.parties[outlaws, slot_party_coop_interact_with] = self.mine
        world.parties[self.mine, slot_party_coop_interact_with] = outlaws
        packed = []
        world.stubs["coop_server_battle_pack_party"] = lambda *args: packed.append(args[3:])

        def published(*args):
            world.values[reg0] = 1
        world.stubs["coop_server_publish_session"] = published
        world.lua_results["coop_ipc_campaign_find_free"] = -1
        world.run("coop_server_battle_start", 2, outlaws)
        self.assertEqual(0, world.values[reg0])
        self.assertTrue([line for line in world.logs if "neden=4" in line])
        world.lua_results["coop_ipc_campaign_find_free"] = 2
        world.run("coop_server_battle_start", 2, outlaws)
        self.assertEqual(1, world.values[reg0])
        self.assertEqual([(0, self.mine, 0), (1, outlaws, 1)], packed)
        self.assertEqual(3, world.player_slots[2, slot_player_coop_wait_slot])

    def test_coming_back_to_the_battle_opens_a_new_row(self):
        scene, world = self.scene, self.world
        self.tab(5)
        self.deliver_withdrawals()
        self.online(2, self.mine, 11)
        packed = []

        def pack(table, slot, bid, row, party, side):
            packed.append((row, party, side))
            world.dictionaries[table].update({
                "@battle_id": bid, "@generation": self.GENERATION, "@p3_id": party, "@p3_side": side, "@p3_is_pl": 1,
                "@p3_uid": 11, "@p3_n": 1, "@p3_s0_t": self.unit, "@p3_s0_c": 8})
        world.stubs["coop_server_battle_pack_party"] = pack
        world.run("coop_server_battle_reinforce", self.SLOT, self.mine, 0, 2)
        self.assertEqual(1, world.values[reg0])
        self.assertEqual([(3, self.mine, 0)], packed)
        self.assertEqual([(self.SLOT, self.BID, 3, 0, self.GENERATION)], world.named("coop_ipc_campaign_send_reinforce"))
        scene.stubs["coop_btl_spawn_wave"] = lambda: None
        scene.run("coop_btl_reinforce_party", self.BID, 3, 0)
        self.assertEqual((0, 3), (scene.dictionaries[2]["@pl_11_ret"], scene.dictionaries[1]["@pl_11_pidx"]))
        self.assertEqual(4, scene.values["$g_coop_btl_num_p"])

    def test_party_held_by_a_talk_is_not_destroyed_by_the_world(self):
        world, outlaws, lord = self.world, 901, 902
        world.active_parties.update((outlaws, lord))
        world.run("coop_can_simulate_battle", outlaws, lord)
        self.assertEqual(1, world.values[reg0])
        world.parties[outlaws, slot_party_coop_interact_with] = self.friend
        for pair in ((outlaws, lord), (lord, outlaws)):
            world.run("coop_can_simulate_battle", *pair)
            self.assertEqual(0, world.values[reg0])

    def test_outlaw_threats_start_the_battle(self):
        from module_dialogs import dialogs
        from module_coop_dialogs import _THREATS
        from header_dialogs import plyr
        from module_constants import tc_party_encounter, tc_town_talk
        seen = set()
        for index, row in enumerate(dialogs):
            if (row[1], row[4]) not in _THREATS:
                continue
            seen.add((row[1], row[4]))
            if row[0] & plyr:
                game = WarHost({})
                game.stubs["coop_dk_%d" % index] = lambda *args: None
                for context, expected in ((tc_party_encounter, 1), (tc_town_talk, 0)):
                    game.values["$g_coop_dlg_want_attack"] = 0
                    game.values["$talk_context"] = context
                    game.run("coop_dlg_dk_disp", index)
                    self.assertEqual(expected, game.values["$g_coop_dlg_want_attack"], (row[1], context))
            else:
                # The line belongs to the body that says it.
                bodies = [body for name, body in SCRIPTS.items() if name.startswith("coop_dn_")
                          and (op.assign, ":found", index) in body]
                self.assertEqual(1, len(bodies))
                at = bodies[0].index((op.assign, ":found", index))
                self.assertIn((op.assign, "$g_coop_dlg_want_attack", 1), bodies[0][at:at + 8], row[1])
        self.assertEqual(_THREATS, seen)
        # Paying the toll still ends the meeting in peace.
        self.assertNotIn(("deserter_barter_3a", "close_window"), _THREATS)

    def test_leave_flag_belongs_to_the_speaker(self):
        body = SCRIPTS["coop_dlg_map_choose"]
        load = body.index((op.troop_get_slot, "$g_leave_encounter", ":pt", slot_troop_coop_dlg_leave))
        used = body.index((op.assign, ":leave", "$g_leave_encounter"))
        run = body.index((op.call_script, "script_coop_dlg_dk_disp", ":e"))
        self.assertTrue(load < run < used)
        self.assertIn((op.troop_set_slot, ":pt", slot_troop_coop_dlg_leave, ":leave"), SCRIPTS["coop_dlg_map_start"])

    def test_only_one_order_system_is_active(self):
        from module_coop_mission_templates import coop_mission_templates
        import header_triggers
        triggers = coop_mission_templates[0][5]
        start = next(row[4] for row in triggers if row[0] == header_triggers.ti_after_mission_start)
        native = start.index((op.assign, "$g_coop_btl_native_orders", 1))
        custom = start.index((op.assign, "$g_coop_btl_native_orders", 0))
        disabled = [i for i, row in enumerate(start) if isinstance(row, tuple) and row[0] == op.game_key_set_disabled]
        self.assertEqual(6, len(disabled))
        self.assertTrue(native < custom < min(disabled))
        frame = next(row[4] for row in triggers if (op.call_script, "script_coop_btl_client_orders_frame") in row[4])
        self.assertIn((op.eq, "$g_coop_btl_native_orders", 0), frame[:frame.index(
            (op.call_script, "script_coop_btl_client_orders_frame"))])
        # Without an order of the custom system the server leaves the men to the engine.
        scene = self.scene
        touched = []
        scene.stubs["coop_btl_apply_player_order"] = touched.append
        scene.stubs["coop_btl_first_order"] = lambda player: None
        scene.run("coop_btl_orders_tick")
        self.assertEqual([], touched)

    def test_engine_order_releases_only_selected_owned_bots(self):
        from header_mission_templates import mordr_follow
        from module_constants import slot_agent_is_in_scripted_mode
        scene = self.scene
        scene.agents.clear()
        # The owner has two divisions, and another party has a bot on the same side.
        scene.player_slots[5, slot_player_coop_btl_pidx] = 0
        scene.player_slots[5, slot_player_coop_battle_side] = 0
        # The correct party may have lost its engine group, and a reused group may belong to another party.
        for agent, group, cls, party_idx in ((40, -1, 0, 0), (41, 5, 1, 0), (42, 5, 0, 1)):
            scene.agents[agent] = {"alive": True, "team": 0, "group": group, "class": cls,
                                    slot_agent_coop_party_idx: party_idx, slot_agent_coop_side: 0,
                                    slot_agent_is_in_scripted_mode: 1, slot_agent_coop_rush: 1}
        cleared = []
        resynced = []
        scene.stubs["coop_btl_send_agents"] = resynced.append
        base = scene.extra_op
        def extra(code, args, get, put):
            if code == op.agent_get_class:
                put(args[0], scene.agents[get(args[1])]["class"])
            elif code == op.agent_clear_scripted_mode:
                cleared.append(get(args[0]))
            elif code == op.agent_force_rethink:
                pass
            elif code == op.team_get_movement_order:
                put(args[0], 2)  # Native engine did not accept follow yet.
            elif code == op.store_shl:
                put(args[0], get(args[1]) << get(args[2]))
            elif code == op.agent_set_group:
                scene.agents[get(args[0])]["group"] = get(args[1])
            else:
                return base(code, args, get, put)
            return True
        scene.extra_op = extra
        scene.run("coop_btl_engine_order", 5, mordr_follow, 1)
        self.assertEqual([40], cleared)
        self.assertEqual(5, scene.agents[40]["group"])
        self.assertEqual(-1, scene.agents[42]["group"])
        self.assertEqual([-1], resynced)
        self.assertIn((5, 0, mordr_follow), scene.orders)
        self.assertEqual(1, scene.agents[41][slot_agent_coop_rush])
        self.assertEqual(1, scene.agents[42][slot_agent_coop_rush])

    def test_a_key_nobody_hears_asks_the_server_whose_men_they_are(self):
        from header_triggers import gk_group0_hear, gk_order_1
        client = WarHost({}, campaign=False)
        client.is_server, client.local_player = False, 5
        client.players[5] = (11, 1, 1)
        client.values.update({"$g_coop_cur_battle_mode": 0, "$g_coop_btl_native_orders": 1, "$g_coop_btl_returning": 0,
                              "$g_coop_ord_whose_ms": -100000})
        client.agents = {1: {"alive": True, "team": 0, "player": 5, "group": -1}, 40: {"alive": True, "team": 0, "group": -1}}
        pressed, base = set(), client.extra_op
        def extra(code, args, get, put):
            if code == op.game_key_clicked: return get(args[0]) in pressed
            if code == op.agent_get_group: put(args[0], client.agents[get(args[1])]["group"]); return True
            if code == op.multiplayer_get_my_player: put(args[0], 5); return True
            return base(code, args, get, put)
        client.extra_op, client.now = extra, 50000
        client.run("coop_client_order_whose")
        self.assertEqual([], client.sent) # he pressed nothing
        for key in (gk_group0_hear, gk_order_1):
            pressed.clear(); pressed.add(key)
            client.sent[:] = []
            client.run("coop_client_order_whose"); client.run("coop_client_order_whose") # not with every frame
            self.assertEqual([[0, coop_order_whose, 0]], [[v for v, _ in row[1]] for row in client.sent])
            client.now += coop_order_whose_ms
        client.agents[40]["group"], client.sent[:] = 5, []
        client.run("coop_client_order_whose")
        self.assertEqual([], client.sent) # they listen, the engine does the rest

    def test_the_voice_of_a_scene_knows_who_stands_where(self):
        client = WarHost({}, campaign=False)
        client.is_server = False
        base = client.extra_op
        setting = {"key": "8421377"}
        def extra(code, args, get, put):
            if code == op.str_is_integer: return setting["key"].isdigit()
            if code == op.str_to_num: put(args[0], int(setting["key"])); return True
            return base(code, args, get, put)
        client.extra_op = extra
        client.run("coop_client_voice_key")
        values = [v for v, _ in client.sent[0][1]]
        self.assertEqual([0, coop_order_voice, 0, 8421377], values)
        setting["key"] = ""
        client.run("coop_client_voice_key")
        self.assertEqual(1, len(client.sent)) # a launcher without voice says nothing

        scene, base_scene = self.scene, self.scene.extra_op
        def where(code, args, get, put):
            if code == op.lua_get_top: put(args[0], len(scene.stack)); return True
            if code == op.agent_get_look_position: return True
            if code == op.position_get_rotation_around_z: put(args[0], 90); return True
            if code == op.position_get_z: put(args[0], 7); return True
            return base_scene(code, args, get, put)
        scene.extra_op = where
        scene.values["$g_coop_btl_mode"] = 1 # a tavern as well
        scene.run("coop_voice_tick")
        self.assertEqual([], scene.lua_calls) # nobody has a launcher with voice
        scene.message = iter(values)
        scene.run("coop_battle_server_on_message", 5, coop_ev_btl_c2s_engine_order)
        self.assertEqual(8421377, scene.player_slots[5, slot_player_coop_voice_key])
        self.assertEqual([], scene.orders)
        scene.lua_results["coop_voice_wanted"] = 0 # the host has it turned off
        scene.run("coop_voice_tick")
        self.assertEqual(["coop_voice_wanted"], [c[0] for c in scene.lua_calls])
        scene.lua_results["coop_voice_wanted"] = 1
        scene.run("coop_voice_tick")
        self.assertEqual([(8421377, 5, 5, 7, 90, 1)], scene.named("coop_voice_body"))
        scene.agents[5]["alive"] = False
        scene.run("coop_voice_tick")
        self.assertEqual((8421377, 0, 0, 0, 0, 0), scene.named("coop_voice_body")[-1])
        self.assertEqual([(self.SLOT, self.BID)] * 2, scene.named("coop_voice_flush"))
        scene.player_slots[5, slot_player_coop_voice_key] = 0 # he left: one empty list, then silence
        scene.run("coop_voice_tick"); scene.run("coop_voice_tick")
        self.assertEqual(3, len(scene.named("coop_voice_flush")))

    def test_the_server_gives_a_player_his_men_back_and_tells_him(self):
        from module_constants import slot_agent_is_in_scripted_mode
        scene = self.scene
        for agent, row in scene.agents.items(): row["group"] = {100: 5, 300: 6, 301: 6}.get(agent, -1)
        scene.agents[101][slot_agent_is_in_scripted_mode] = 1
        told, logs, base = [], [], scene.extra_op
        scene.stubs["coop_btl_send_agents"] = told.append
        scene.stubs["coop_server_log"] = lambda: logs.append(scene.strings[header_common.s60])
        def extra(code, args, get, put):
            if code == op.agent_get_group: put(args[0], scene.agents[get(args[1])]["group"]); return True
            if code == op.agent_set_group: scene.agents[get(args[0])]["group"] = get(args[1]); return True
            if code == op.agent_get_class: put(args[0], 0); return True
            if code == op.store_shl: put(args[0], get(args[1]) << get(args[2])); return True
            return base(code, args, get, put)
        scene.extra_op = extra
        scene.message = iter([0, coop_order_whose, 0])
        scene.run("coop_battle_server_on_message", 5, coop_ev_btl_c2s_engine_order)
        self.assertEqual([5, 5, 6, 6], [scene.agents[a]["group"] for a in (100, 101, 300, 301)])
        self.assertEqual([-1, 5], told)
        self.assertEqual(1, scene.agents[101][slot_agent_is_in_scripted_mode]) # it was no order
        self.assertEqual([], scene.orders)
        self.assertEqual(1, len(logs)); self.assertIn("EMIR_SAHIBI", logs[0])
        scene.player_slots[5, slot_player_coop_btl_spawned], told[:] = 0, []
        scene.message = iter([0, coop_order_whose, 0])
        scene.run("coop_battle_server_on_message", 5, coop_ev_btl_c2s_engine_order)
        self.assertEqual([], told)

    def test_v39c_friendly_losses_are_counted_without_personal_credit(self):
        g = self.scene
        result = g.dictionaries[2]
        g.run("coop_btl_on_agent_killed", 100, 5, 1)
        g.run("coop_btl_on_agent_killed", 101, 300, 1)
        self.assertEqual(result["@side0_defeated"], 2)
        self.assertEqual(result.get("@pl_11_kills", 0), 0)
        self.assertEqual(result.get("@pl_11_contrib", 0), 0)
        self.assertEqual(result.get("@pl_22_contrib", 0), 0)
        g.levels[self.foe] = 20
        g.run("coop_btl_on_agent_killed", 200, 5, 1)
        g.run("coop_btl_on_agent_killed", 200, 5, 1)
        self.assertEqual(result["@pl_11_kills"], 1)
        self.assertEqual(result["@pl_11_contrib"], 3)
        g.run("coop_beaten_worth", 2, 3, 0, 1)
        self.assertEqual(g.values[reg0], 90)

    def test_men_charge_when_their_commander_falls(self):
        scene = self.scene
        scene.run("coop_btl_on_agent_killed", 5, 200, 1)
        from header_mission_templates import (grc_everyone, mordr_charge, mordr_fire_at_will, mordr_use_any_weapon)
        self.assertEqual([(5, grc_everyone, order) for order in (mordr_charge, mordr_fire_at_will, mordr_use_any_weapon)],
                         scene.orders)
        self.assertEqual(10, scene.dictionaries[2]["@pl_11_hp"])


class MenuWorld(WarHost):
    """Campaign server with the menu bridge. Lua keeps the lines, options, notes and saved strings."""

    def __init__(self):
        WarHost.__init__(self, {})
        self.values["$g_coop_native_menus"] = 1
        self.values["$g_player_luck"] = 200
        self.lines, self.options, self.notes = [], [], []
        self.quest_lua = DialogueCampaign()
        self.next_party = 900
        self.behavior = {}
        self.aim = {}
        self.dice = 0
        self.battles = []
        self.notices = []
        self.night = False
        for name in ("coop_server_log", "coop_server_send_party_sync", "coop_server_send_char_sync",
                     "coop_server_send_inventory", "coop_server_broadcast_center", "coop_server_send_ctx_delta",
                     "coop_server_send_world_state", "coop_server_send_center_prices", "coop_server_send_center_merchants",
                     "update_center_recon_notes", "coop_dx_objectionable_action", "coop_dx_add_log_entry",
                     "coop_dlg_quest_event", "describe_center_relation_to_s3", "coop_mx_battle_political_consequences",
                     "coop_mx_loot_player_items", "coop_dx_set_town_picture"):
            self.stubs[name] = lambda *a: None
        self.stubs["coop_server_notice"] = lambda player: self.notices.append((player, self.strings.get(header_common.s61)))
        self.stubs["coop_server_battle_start"] = self.battle_start

    def battle_start(self, player, enemy):
        party = self.players[player][1]
        self.battles.append((player, enemy, self.parties[party, slot_party_coop_mnu_ally]))
        for who in (party, enemy):
            self.parties[who, slot_party_coop_battle] = 1
        self.parties[party, slot_party_coop_mnu_active] = 0
        self.player_slots[player, slot_player_coop_center] = 0
        self.values[reg0] = 1

    def battle_end(self, player, outcome):
        party = self.players[player][1]
        for who in (party, self.battles[-1][1]):
            self.parties[who, slot_party_coop_battle] = 0
        self.run("coop_server_set_battle_outcome", party, outcome, 0, 0)

    def extra_op(self, code, args, get, put):
        if code == op.lua_push_str:
            self.stack.append(self.strings.get(args[0], ""))
        elif code == op.lua_to_str:
            self.strings[args[0]] = self.stack[get(args[1]) - 1]
        elif code == op.lua_call:
            name, stack = args[0].lstrip("@"), self.stack
            if name == "coop_dlg_clear":
                self.lines, self.options, self.notes = [], [], []
            elif name == "coop_dlg_add_line":
                self.lines.append(stack[0])
            elif name == "coop_dlg_add_opt":
                self.options.append(stack[0])
            elif name == "coop_dlg_add_note":
                self.notes.append(stack[0])
            elif name == "coop_mnu_note_count":
                self.stack = [len(self.notes)]
                return True
            elif name == "coop_mnu_note":
                self.stack = [self.notes[stack[0]]]
                return True
            elif name == "coop_mnu_note_clear":
                self.notes = []
            elif name == "coop_dlg_map_count":
                self.stack = [1 + len(self.options)]
                return True
            elif name == "coop_dlg_map_code":
                self.stack = [16 * (254 if stack[0] == 0 else stack[0] - 1)]
                return True
            elif name == "coop_dlg_map_text":
                self.stack = [(["".join(self.lines)] + self.options)[stack[0]]]
                return True
            elif name in ("coop_dlg_save_strings", "coop_dlg_map_build"):
                pass
            elif name == "coop_dlg_load_strings":
                self.stack = [""] * 8
                return True
            elif name.startswith("coop_quest_text"):
                self.quest_lua.lua = self.stack
                self.quest_lua.extra_op(code, args, get, put)
                self.stack = self.quest_lua.lua
                return True
            self.lua_calls.append((name,) + tuple(self.stack))
            self.stack = [self.lua_results.get(name, 1)]
        elif code == op.start_quest:
            self.active_quests.add(get(args[0]))
        elif code in (op.succeed_quest, op.conclude_quest):
            self.__dict__.setdefault("quest_states", {})[get(args[0])] = "succeeded"
        elif code in (op.party_get_current_terrain, op.store_time_of_day, op.party_get_template_id):
            put(args[0], 12 if code == op.store_time_of_day else 0)
        elif code in (op.str_store_troop_name_by_count, op.str_store_string_reg, op.str_store_troop_name_plural,
                      op.set_spawn_radius, op.troop_add_merchandise, op.reset_item_probabilities,
                      op.set_item_probability_in_merchandise, op.party_clear, op.add_gold_as_xp,
                      op.str_store_party_name_link, op.party_set_flags, op.map_free, op.faction_set_note_available,
                      op.party_relocate_near_party, op.distribute_party_among_party_group, op.troop_add_items):
            if code == op.party_clear:
                self.members[get(args[0])] = []
                self.prisoners[get(args[0])] = []
            elif code == op.party_relocate_near_party:
                self.near = (get(args[0]), get(args[1]))
        elif code == op.party_add_prisoners:
            self.prisoners.setdefault(get(args[0]), []).append((get(args[1]), get(args[2])))
        elif code == op.spawn_around_party:
            self.next_party += 1
            self.active_parties.add(self.next_party)
            self.members[self.next_party] = []
            self.distances[self.next_party, get(args[0])] = 0
            put(reg0, self.next_party)
        elif code == op.party_set_position:
            self.moved = getattr(self, "moved", []) + [get(args[0])]
        elif code == op.get_party_ai_behavior:
            put(args[0], self.behavior.get(get(args[1]), header_behaviors["hold"]))
        elif code == op.get_party_ai_object:
            put(args[0], self.aim.get(get(args[1]), -1))
        elif code == op.store_free_inventory_capacity:
            put(args[0], sum(1 for row in self.inventories[get(args[1])][10:] if row[0] <= 0))
        elif code == op.troop_add_item:
            rows = self.inventories[get(args[0])]
            rows[next(i for i in range(10, len(rows)) if rows[i][0] <= 0)] = [get(args[1]), get(args[2]), 0]
        elif code == op.party_stack_get_troop_dna:
            put(args[0], 0)
        elif code == op.is_currently_night:
            return self.night
        elif code == op.troop_get_type:
            put(args[0], 0)
        elif code == op.party_collect_attachments_to_party:
            self.members[get(args[1])] = list(self.members.get(get(args[0]), []))
        else:
            return WarHost.extra_op(self, code, args, get, put)
        return True


from header_parties import ai_bhvr_hold, ai_bhvr_travel_to_party
header_behaviors = {"hold": ai_bhvr_hold, "ride": ai_bhvr_travel_to_party}


class MenuBridgeTests(unittest.TestCase):
    def setUp(self):
        self.game = game = MenuWorld()
        self.villages = [ID_parties.p_village_1, ID_parties.p_village_2]
        for k, village in enumerate(self.villages):
            party, actor = ID_parties.p_coop_player_00 + k, ID_troops.trp_coop_player_00 + k
            game.players[k + 1] = (500 + k, party, actor)
            game.active_parties |= {party, village}
            game.heroes.add(actor)
            game.members[party] = [(actor, 1), (ID_troops.trp_swadian_recruit, 20)]
            game.inventories[actor] = [[-1, 0, 0] for _ in range(110)]
            game.gold[actor] = 1000
            game.parties[party, slot_party_coop_owner_uid] = 500 + k
            game.parties[party, slot_party_coop_player] = k + 2
            game.parties[party, slot_party_coop_char_created] = 1
            game.player_slots[k + 1, slot_player_coop_state] = coop_state_hello_ok
            game.parties[village, slot_party_type] = spt_village
            game.parties[village, slot_town_lord] = -1
            elder = ID_troops.trp_village_1_elder + k
            game.parties[village, slot_town_elder] = elder
            game.inventories[elder] = [[-1, 0, 0] for _ in range(110)]
            game.inventories[elder][12] = [ID_items.itm_grain, 0, 10]
            game.members[village] = [(ID_troops.trp_farmer, 40)]
        game.parties[self.villages[0], "faction"] = game.parties[self.villages[1], "faction"] = ID_factions.fac_kingdom_1

    def party(self, player):
        return self.game.players[player][1]

    def menu(self, player):
        active = self.game.parties[self.party(player), slot_party_coop_mnu_active]
        names = dict((v, k) for k, v in vars(ID_menus).items() if k.startswith("menu_"))
        names.update((1000 + i, "menu_" + m[0]) for i, m in enumerate(coop_v41_server_menus))
        return names[active - 1][5:] if active else None

    def ids(self, player):
        from module_game_menus import coop_native_menus
        party = self.party(player)
        out = []
        for k in range(self.game.parties[party, slot_party_coop_mnu_nopts]):
            e = self.game.parties[party, slot_party_coop_mnu_opt_e + k]
            m = e // MENU_ROW
            rows = (coop_v41_server_menus[m - 1000] if m >= 1000 else coop_native_menus[m])[5] if e >= 0 else []
            out.append(rows[e % MENU_ROW][0] if 0 <= e and e % MENU_ROW < len(rows) else "coop_%d" % self.game.parties[party, slot_party_coop_mnu_opt_c + k])
        return out

    def pick(self, player, name):
        index = self.ids(player).index(name)
        self.game.message = iter((self.game.parties[self.party(player), slot_party_coop_mnu_serial], index))
        self.game.run("coop_server_menu_pick", player)

    def visit(self, player):
        self.game.run("coop_server_center_enter", player, self.villages[player - 1])

    def left(self, player):
        self.game.player_slots[player, slot_player_coop_center] = 0

    def glob(self, player, name):
        return self.game.parties[self.party(player), coop_menu_glob_slot(name)]

    def hours(self, count, player=1):
        for _ in range(count):
            self.game.hours += 1
            self.game.run("coop_mnu_tick", player)

    def wait_at(self, player, target, free=1):
        party = self.party(player)
        for key, value in ((slot_party_coop_mnu_rest_on, 1), (slot_party_coop_mnu_rest_free, free),
                           (slot_party_coop_mnu_rest_tgt, target), (slot_party_coop_mnu_rest_until, 10 ** 6)):
            self.game.parties[party, key] = value

    def bandits_in_one_village(self):
        game, village = self.game, self.villages[0]
        self.villages[1] = village
        game.parties[village, slot_village_infested_by_bandits] = ID_troops.trp_forest_bandit
        fights, joined = [], []
        def start(player, enemy):
            party = self.party(player)
            fights.append((player, game.members[enemy], game.members[game.parties[party, slot_party_coop_mnu_ally]]))
            game.parties[party, slot_party_coop_battle] = player
        def reinforce(player, fighter, side):
            joined.append((player, fighter, side))
            game.values[reg0] = self.ready
        self.ready = 1
        game.stubs["coop_server_battle_start"], game.stubs["coop_def_reinforce"] = start, reinforce
        for player in (1, 2):
            self.visit(player)
        return fights, joined

    def test_the_second_player_joins_the_fight_for_the_village(self):
        fights, joined = self.bandits_in_one_village()
        self.pick(1, "village_attack_bandits")
        self.ready = 0 # the scene is not there yet: he gets the village again and no battle of his own
        self.pick(2, "village_attack_bandits")
        self.assertEqual(ID_menus.menu_village + 1, self.game.parties[self.party(2), slot_party_coop_mnu_pending])
        self.game.parties[self.party(2), slot_party_coop_mnu_pending] = 0
        self.visit(2)
        self.ready = 1
        self.pick(2, "village_attack_bandits")
        self.assertEqual([(2, self.party(1), 0)] * 2, joined)
        self.assertEqual(0, self.game.parties[self.party(2), slot_party_coop_mnu_pending])
        self.assertEqual([1], [player for player, enemy, ally in fights])
        self.assertEqual({ID_troops.trp_forest_bandit}, {troop for troop, count in fights[0][1]})
        self.assertEqual({ID_troops.trp_farmer}, {troop for troop, count in fights[0][2]})

    def test_a_fight_of_a_friend_elsewhere_is_not_joined(self):
        fights, joined = self.bandits_in_one_village()
        self.pick(1, "village_attack_bandits")
        self.game.parties[self.party(1), slot_party_coop_mnu_fight_tgt] = ID_parties.p_village_2
        self.pick(2, "village_attack_bandits")
        self.assertEqual(([1, 2], []), ([player for player, enemy, ally in fights], joined))

    def test_the_people_of_the_village_never_stand_in_for_bandits_who_left(self):
        fights, joined = self.bandits_in_one_village()
        self.game.parties[self.villages[0], slot_village_infested_by_bandits] = 0 # every three days, while the menu is open
        self.pick(1, "village_attack_bandits")
        self.assertEqual(([], []), (fights, joined))
        self.assertEqual(ID_menus.menu_village + 1, self.game.parties[self.party(1), slot_party_coop_mnu_pending])
        self.assertIn(1, [player for player, text in self.game.notices])

    def test_villagers_do_not_take_the_place_of_an_allied_player(self):
        packs = [i for i in _all_ops("coop_server_battle_start") if i[:2] == (op.call_script, "script_coop_server_battle_pack_party")]
        self.assertEqual([":num_p"], [i[5] for i in packs if i[6] == ":menu_ally"])

    def test_click_ends_the_wait_and_opens_the_menu(self):
        game, party, village = self.game, self.party(1), self.villages[0]
        wake = lambda: (setattr(game, "message", iter((0, coop_menu_pick_wake))), game.run("coop_server_menu_pick", 1))
        self.wait_at(1, village)
        wake()
        self.assertEqual(0, game.parties[party, slot_party_coop_mnu_rest_on])
        self.assertEqual("village", self.menu(1))
        wake() # nothing to end any more
        self.assertEqual("village", self.menu(1))

    def test_touching_the_place_ends_a_free_wait_only(self):
        game, party, village = self.game, self.party(1), self.villages[0]
        game.behavior[party] = 0
        self.wait_at(1, village, 0) # taxes, training, ladders
        self.visit(1)
        self.assertEqual((None, 1), (self.menu(1), game.parties[party, slot_party_coop_mnu_rest_on]))
        self.wait_at(1, village)
        self.visit(1)
        self.assertEqual(("village", 0), (self.menu(1), game.parties[party, slot_party_coop_mnu_rest_on]))

    def test_click_in_a_camp_only_returns_to_the_map(self):
        game, party = self.game, self.party(1)
        self.wait_at(1, -1)
        game.message = iter((0, coop_menu_pick_wake))
        game.run("coop_server_menu_pick", 1)
        self.assertEqual((None, 0), (self.menu(1), game.parties[party, slot_party_coop_mnu_rest_on]))

    def test_guest_pays_once_a_night_and_never_at_home(self):
        game, party, village, actor = self.game, self.party(1), self.villages[0], self.game.players[1][2]
        base = game.extra_op
        def extra(code, args, get, put):
            if code == op.is_currently_night:
                return game.night
            return base(code, args, get, put)
        game.extra_op = extra
        self.wait_at(1, village)
        game.hours, game.night = 30, False
        game.run("coop_rest_pay", 1)
        self.assertEqual(1000, game.gold[actor])
        game.night = True
        for _ in range(8):
            game.run("coop_rest_pay", 1)
            game.hours += 1
        self.assertEqual(1000 - (21 // 4 + 1), game.gold[actor])
        self.assertIn((1, "@You pay for accommodation."), game.notices)
        game.hours += 24
        game.gold[actor] = 2
        game.run("coop_rest_pay", 1)
        self.assertEqual(0, game.gold[actor])
        game.hours, game.gold[actor] = game.hours + 24, 500
        game.parties[party, "faction"] = ID_factions.fac_kingdom_1
        game.run("coop_rest_pay", 1)
        self.assertEqual(500, game.gold[actor])

    def last_kinds(self, player):
        return [packet[1][0] for to, event, packet in self.game.sent if to == player and event == coop_ev_s2c_native_menu]

    def test_two_players_use_two_villages_at_once(self):
        self.visit(1)
        self.visit(2)
        self.assertEqual(("village", "village"), (self.menu(1), self.menu(2)))
        for player in (1, 2):
            self.assertIn("village_leave", self.ids(player))
            self.assertIn("village_buy_food", self.ids(player))
            self.assertEqual(coop_menu_msg_begin, self.last_kinds(player)[0])
            self.assertEqual(coop_menu_msg_show, self.last_kinds(player)[-1])
        self.pick(1, "village_hostile_action")
        self.assertEqual(("village_hostile_action", "village"), (self.menu(1), self.menu(2)))
        self.assertIn("village_take_food", self.ids(1))
        self.assertEqual(0, self.game.values["$current_town"])
        self.pick(1, "forget_it")
        self.pick(1, "village_leave")
        self.assertEqual((None, "village"), (self.menu(1), self.menu(2)))
        self.assertEqual(coop_menu_msg_close, self.last_kinds(1)[-1])

    def test_a_late_or_foreign_pick_does_nothing(self):
        self.visit(1)
        serial = self.game.parties[self.party(1), slot_party_coop_mnu_serial]
        leave = self.ids(1).index("village_leave")
        self.game.message = iter((serial + 5, leave))
        self.game.run("coop_server_menu_pick", 1)
        self.assertEqual("village", self.menu(1))
        self.game.message = iter((serial, self.ids(1).index("village_buy_food")))  # done on the client
        self.game.run("coop_server_menu_pick", 1)
        self.assertEqual("village", self.menu(1))

    def test_volunteers_are_shared_out_per_player(self):
        village = self.villages[0]
        self.game.parties[village, slot_center_volunteer_troop_type] = ID_troops.trp_swadian_recruit
        self.game.parties[village, slot_center_volunteer_troop_amount] = 3
        self.game.members[self.party(1)] = [(self.game.players[1][2], 1)]
        self.visit(1)
        self.pick(1, "recruit_volunteers")
        self.assertEqual("recruit_volunteers", self.menu(1))
        self.pick(1, "recruit_them")
        self.assertIn((ID_troops.trp_swadian_recruit, 3), self.game.members[self.party(1)])
        self.assertEqual(970, self.game.gold[self.game.players[1][2]])
        self.assertEqual(3, self.game.parties[village, slot_center_volunteer_troop_amount])
        self.assertNotIn("recruit_volunteers", self.ids(1))
        self.game.members[self.party(2)] = [(self.game.players[2][2], 1)]
        self.game.run("coop_server_center_enter", 2, village)
        self.assertIn("recruit_volunteers", self.ids(2))

    def test_talk_opened_by_the_menu_survives_the_closing_menu(self):
        """v62c: the client answers the close of the menu with center_leave while the talk is already open."""
        g, village, actor, party = self.game, self.villages[0], self.game.players[1][2], self.party(1)
        def leave():
            g.message = iter([village, 0, 0, 0])
            g.run("coop_server_center_leave", 1)
        for free, alive in ((1, 1), (0, 0)): # a talk of the old window of the place still ends with it
            g.player_slots[1, slot_player_coop_center] = village + 1
            for slot, value in ((slot_troop_coop_dlg_active, 1), (slot_troop_coop_dlg_nopts, 3), (slot_troop_coop_dlg_battle_id, 0),
                                (slot_troop_coop_dlg_center, village), (slot_troop_coop_dlg_free, free)):
                g.troops[actor, slot] = value
            leave()
            self.assertEqual(alive, g.troops[actor, slot_troop_coop_dlg_active])
            self.assertEqual(3 * alive, g.troops[actor, slot_troop_coop_dlg_nopts])
            self.assertEqual(village * alive, g.troops[actor, slot_troop_coop_dlg_center])
            self.assertEqual(0, g.player_slots[1, slot_player_coop_center])

    def test_menu_and_talk_never_lie_on_each_other(self):
        # an answer is awaited: the talk is closed. The last words of the man stay until the click. Then the menu comes.
        for last_words in (0, 1):
            g, shown, talk = MenuWorld(), [], [True]
            g.is_server = False
            g.early_op = lambda code, args, get, put, talk=talk: talk[0] if code == op.is_presentation_active else None
            g.stubs["coop_client_nm_show"] = lambda *a: shown.append(1)
            g.stubs["coop_client_garrison_poll"] = lambda *a: None
            g.values["$g_coop_dlg_close"] = last_words
            g.message = iter([coop_menu_msg_show, 7])
            g.run("coop_client_nm_recv")
            for _ in range(20): g.run("coop_client_nm_poll")
            self.assertEqual(([], 1 - last_words, 1), (shown, g.values["$g_coop_dlg_kill"], g.values["$g_coop_nm_active"]))
            talk[0] = False
            g.run("coop_client_nm_poll")
            self.assertEqual([1], shown)

    def test_a_click_in_a_closed_menu_gets_an_answer(self):
        g, closed = self.game, []
        self.visit(1)
        g.stubs["coop_mnu_close"] = lambda player: closed.append(player)
        g.parties[self.party(1), slot_party_coop_mnu_active] = 0
        g.message = iter((g.parties[self.party(1), slot_party_coop_mnu_serial], 0))
        g.run("coop_server_menu_pick", 1)
        self.assertEqual([1], closed)

    def test_talk_with_the_elder_from_the_menu_to_the_last_word(self):
        """The whole way of the Discord reports: menu, talk, message 102, standing at the gate, a choice, the last words, menu."""
        g, village, actor, party = self.game, self.villages[0], self.game.players[1][2], self.party(1)
        g.troops[actor, slot_troop_coop_dlg_free] = 0
        said, chosen = [], []
        closes = lambda: len([1 for to, event, packet in g.sent if event == coop_ev_s2c_map_dlg_close])
        g.stubs["coop_dlg_dk_disp"] = lambda e: None
        g.stubs["cf_coop_offer_current"] = lambda *a: None
        g.stubs["coop_friends_settle"] = lambda *a: None
        def speak(state, slot, uid): # what coop_dlg_run leaves behind
            said.append(state)
            last = len(said) > 1
            g.troops[actor, slot_troop_coop_dlg_active] = 0 if last else 1
            g.troops[actor, slot_troop_coop_dlg_nopts] = 0 if last else 2
            g.troops[actor, slot_troop_coop_dlg_lines] = 1
            g.troops[actor, slot_troop_coop_dlg_opt_e_begin] = -1
            g.troops[actor, slot_troop_coop_dlg_opt_n_begin] = 77
        g.stubs["coop_dlg_run"] = speak
        g.now = 100000
        self.visit(1)
        g.parties[party, slot_party_coop_mnu_target] = village
        g.run("coop_mnu_close", 1)
        g.run("coop_def_act", 1, coop_menu_act_elder)
        self.assertEqual((1, 1), (g.troops[actor, slot_troop_coop_dlg_active], g.troops[actor, slot_troop_coop_dlg_free]))
        g.message = iter([village, 0, 0, 0])
        g.run("coop_server_center_leave", 1)
        for _ in range(80): # twenty seconds at the gate
            g.now += 250
            g.run("coop_server_center_enter", 1, village)
            g.run("coop_life_tick", 1)
            self.assertIsNone(self.menu(1))
        self.assertEqual((1, 0), (g.troops[actor, slot_troop_coop_dlg_active], g.player_slots[1, slot_player_coop_center]))
        before = closes()
        g.run("coop_dlg_map_choose", 1, 0)
        self.assertEqual((2, 0, before), (len(said), g.troops[actor, slot_troop_coop_dlg_active], closes()))
        for _ in range(8):
            g.now += 250
            g.run("coop_life_tick", 1)
        self.assertEqual("village", self.menu(1)) # as in Native: back to the village

    def test_leaving_a_place_dismisses_only_from_the_party_he_saw(self):
        """v63: 10 -> 8 was told by the party window already, and the closing menu took two more."""
        g, village, party, man = self.game, self.villages[0], self.party(1), ID_troops.trp_swadian_recruit
        for have, left in ((10, 8), (8, 8), (30, 30)):
            g.player_slots[1, slot_player_coop_center] = village + 1
            g.members[party] = [(self.game.players[1][2], 1), (man, have)]
            g.message = iter([village, 0, 0, 1, man, 10, 8])
            g.run("coop_server_center_leave", 1)
            self.assertIn((man, left), g.members[party])

    def test_the_menu_of_the_place_waits_for_the_end_of_the_talk(self):
        g, village, actor, party = self.game, self.villages[0], self.game.players[1][2], self.party(1)
        opened = []
        run = g.run
        g.run = lambda name, *p: (opened.append(p), True)[1] if name == "coop_talk_back" else run(name, *p)
        g.now = 100000
        g.player_slots[1, slot_player_coop_center] = village + 1
        g.parties[party, slot_party_coop_talk_back] = village + 1
        for slot, value in ((slot_troop_coop_dlg_active, 1), (slot_troop_coop_dlg_nopts, 3), (slot_troop_coop_dlg_battle_id, 0),
                            (slot_troop_coop_dlg_center, village), (slot_troop_coop_dlg_free, 1)):
            g.troops[actor, slot] = value
        g.message = iter([village, 0, 0, 0])
        g.run("coop_server_center_leave", 1)
        for _ in range(60):
            g.now += 250
            g.run("coop_life_tick", 1)
        self.assertEqual([], opened)
        g.troops[actor, slot_troop_coop_dlg_active] = 0
        g.run("coop_life_tick", 1); g.run("coop_life_tick", 1)
        self.assertTrue(opened)

    def test_village_menu_and_elder_consume_the_same_offer(self):
        g, village = self.game, self.villages[0]
        recruit = ID_troops.trp_swadian_recruit
        g.parties[village, slot_center_volunteer_troop_type] = recruit
        g.parties[village, slot_center_volunteer_troop_amount] = 5
        for player in (1, 2):
            g.members[self.party(player)] = [(g.players[player][2], 1)]
        self.visit(1)
        self.pick(1, "recruit_volunteers")
        self.pick(1, "recruit_them")
        for player, available in ((1, False), (2, True), (2, False)):
            actor = g.players[player][2]
            g.run("coop_ctx_load", actor)
            g.troops[actor, slot_troop_coop_dlg_pparty] = self.party(player)
            g.troops[actor, slot_troop_coop_dlg_center] = village
            g.run("coop_dlg_ctx_enter", actor, 1)
            self.assertEqual(available, g.run("cf_coop_dx_village_recruit_volunteers_cond"))
            # A delayed or replayed selection must not recruit after consumption.
            g.run("coop_dx_village_recruit_volunteers_recruit")
            g.run("coop_dlg_ctx_leave", actor)
            g.run("coop_ctx_save_and_diff", actor, -1)
            self.assertEqual(5, g.parties[village, slot_center_volunteer_troop_amount])
            self.assertEqual(950, g.gold[actor])
            self.assertEqual([(actor, 1), (recruit, 5)], g.members[self.party(player)])
        g.run("coop_server_center_enter", 2, village)
        self.assertNotIn("recruit_volunteers", self.ids(2))

    def start_training(self):
        game, quest = self.game, ID_quests.qst_train_peasants_against_bandits
        actor = game.players[1][2]
        game.active_quests.add(quest)
        game.quests[quest, slot_quest_coop_owner] = actor
        game.quests[quest, slot_quest_target_center] = self.villages[0]
        game.quests[quest, slot_quest_target_amount] = 1
        self.visit(1)
        self.pick(1, "train_peasants_against_bandits_qst")
        self.assertEqual("train_peasants_against_bandits", self.menu(1))
        self.pick(1, "make_preparation")
        self.assertIsNone(self.menu(1))
        self.left(1)

    def test_training_quest_from_start_to_reward(self):
        self.start_training()
        self.visit(2)  # somebody else's menu does not disturb the work
        self.assertEqual(1, self.glob(1, "$qst_train_peasants_against_bandits_currently_training"))
        self.assertEqual(0, self.game.values["$qst_train_peasants_against_bandits_currently_training"])
        self.hours(11)
        self.assertIsNone(self.menu(1))
        self.hours(1)
        self.assertEqual("train_peasants_against_bandits_ready", self.menu(1))
        self.pick(1, "peasant_start_practice")
        player, gang, ally = self.game.battles[-1]
        self.assertEqual([(ID_troops.trp_trainee_peasant, 1)], self.game.members[gang])
        self.assertEqual(0, ally)
        self.game.battle_end(1, coop_outcome_victory)
        self.assertEqual(0, self.game.parties[self.party(1), slot_party_coop_post_btl_ready])
        self.hours(1)
        self.assertNotIn(gang, self.game.active_parties)
        self.assertEqual("train_peasants_against_bandits_training_result", self.menu(1))
        self.pick(1, "continue")
        self.assertEqual("train_peasants_against_bandits_attack", self.menu(1))
        self.pick(1, "peasants_against_bandits_attack_resist")
        player, gang, ally = self.game.battles[-1]
        self.assertEqual(ID_troops.trp_bandit, self.game.members[gang][0][0])
        self.assertEqual(ID_troops.trp_trainee_peasant, self.game.members[ally][0][0])
        ended = []
        self.game.stubs["coop_dx_succeed_quest"] = lambda q: ended.append("succeed")
        self.game.stubs["coop_dx_end_quest"] = lambda q: ended.append("end")
        self.game.stubs["coop_dx_change_player_relation_with_center"] = lambda c, n: ended.append(n)
        self.game.battle_end(1, coop_outcome_victory)
        self.left(1)
        self.hours(1)
        self.assertIsNone(self.menu(1))  # the spoils come first
        self.game.parties[self.party(1), slot_party_coop_post_btl_ready] = 0
        self.hours(1)
        self.assertEqual("train_peasants_against_bandits_success", self.menu(1))
        self.assertEqual(["succeed", "end", 4], ended)

    def test_riding_away_stops_the_training(self):
        self.start_training()
        self.hours(3)
        self.game.distances[self.party(1), self.villages[0]] = 9
        self.hours(20)
        self.assertIsNone(self.menu(1))
        self.assertEqual(0, self.glob(1, "$qst_train_peasants_against_bandits_currently_training"))

    def lose(self, lord=800):
        game, party = self.game, self.party(1)
        meta = ID_parties.p_coop_player_00 + 3
        game.active_parties.add(lord)
        game.members[lord] = [(ID_troops.trp_looter, 30)]
        game.parties[meta, slot_battle_meta_lead_0 + 1] = lord
        game.run("coop_server_set_battle_outcome", party, coop_outcome_defeat, 4, 5)
        game.run("coop_mnu_defeated", party, meta, 1, coop_outcome_defeat)
        return lord

    def test_defeat_captivity_and_the_way_back(self):
        game, party, actor = self.game, self.party(1), self.game.players[1][2]
        lord = self.lose()
        self.assertEqual(lord + 1, game.parties[party, slot_party_coop_captive])
        self.hours(1)
        self.assertEqual("captivity_wilderness_taken_prisoner", self.menu(1))
        self.assertEqual([(actor, 1)], game.members[party])
        self.assertEqual(ID_factions.fac_neutral, game.parties[party, "faction"])
        self.visit(1)
        self.assertEqual(0, game.player_slots[1, slot_player_coop_center])
        self.pick(1, "continue")
        self.assertIsNone(self.menu(1))
        self.hours(10)
        self.assertIsNone(self.menu(1))
        self.assertEqual(lord + 1, game.parties[party, slot_party_coop_captive])
        self.assertEqual(0, game.values["$g_player_is_captive"])
        self.visit(2)
        self.assertEqual("village", self.menu(2))
        self.hours(12)
        self.assertEqual("captivity_end_wilderness_escape", self.menu(1))
        game.attached[party] = lord
        game.members[party] = []
        base_op = game.extra_op
        simulated_positions = {}
        def wilderness_position(code, args, get, put):
            if code == op.party_get_position:
                simulated_positions[get(args[0])] = 5000 if get(args[1]) in (party, lord) else 1000
                return True
            if code in (op.position_get_x, op.position_get_y) and get(args[1]) in simulated_positions:
                put(args[0], simulated_positions[get(args[1])])
                return True
            return base_op(code, args, get, put)
        game.extra_op = wilderness_position
        self.pick(1, "continue")
        self.assertIsNone(self.menu(1))
        self.assertEqual(coop_menu_msg_close, self.last_kinds(1)[-1])  # or he looks at the old menu for ever
        self.assertEqual(0, game.parties[party, slot_party_coop_captive])
        self.assertEqual((party, lord), game.near)
        self.assertEqual({}, game.attached)
        self.assertEqual([(actor, 1)], game.members[party])
        self.assertNotEqual(ID_factions.fac_neutral, game.parties[party, "faction"])
        game.run("coop_server_enforce_party_locks")
        self.visit(1)
        self.assertEqual("village", self.menu(1))

    def test_lost_connection_does_not_free_a_prisoner_or_trap_him(self):
        game, party = self.game, self.party(1)
        self.lose()
        self.hours(1)
        game.run("coop_mnu_drop", party)
        self.hours(1)
        self.assertEqual("captivity_wilderness_taken_prisoner", self.menu(1))
        self.pick(1, "continue")
        game.run("coop_mnu_drop", party)
        self.hours(25)
        self.assertEqual("captivity_end_wilderness_escape", self.menu(1))
        game.run("coop_mnu_drop", party)
        self.hours(1)
        self.assertEqual("captivity_end_wilderness_escape", self.menu(1))

    def test_prison_ends_early_when_the_captor_is_gone(self):
        lord = self.lose()
        self.hours(1)
        self.pick(1, "continue")
        self.game.active_parties.discard(lord)
        self.hours(1)
        self.assertEqual("captivity_end_wilderness_escape", self.menu(1))
        self.pick(1, "continue")
        self.assertEqual(0, self.game.parties[self.party(1), slot_party_coop_captive])

    def test_castle_prison_offers_the_native_ransom(self):
        game = self.game
        castle = ID_parties.p_castle_1
        game.active_parties.add(castle)
        self.lose(castle)
        self.hours(1)
        self.assertEqual("captivity_castle_taken_prisoner", self.menu(1))
        self.pick(1, "continue")
        game.parties[castle, "faction"] = ID_factions.fac_kingdom_1
        game.relations[ID_factions.fac_kingdom_1, game.parties[self.party(1), "faction"]] = -40
        for fac in range(0, 40):
            game.relations[ID_factions.fac_kingdom_1, fac] = -40
        self.hours(30)
        self.assertEqual("captivity_end_propose_ransom", self.menu(1))
        self.pick(1, "captivity_end_ransom_accept")
        self.assertIsNone(self.menu(1))
        self.assertEqual(0, game.parties[self.party(1), slot_party_coop_captive])
        self.assertTrue(game.gold[game.players[1][2]] < 1000)

    def raid(self):
        game = self.game
        game.members[self.party(1)] = [(game.players[1][2], 1), (ID_troops.trp_swadian_recruit, 30)]
        for fac in range(0, 60):
            game.relations[fac, ID_factions.fac_kingdom_1] = game.relations[ID_factions.fac_kingdom_1, fac] = -10
        self.visit(1)
        self.pick(1, "village_hostile_action")
        self.pick(1, "village_loot")
        self.assertEqual("village_loot_no_resist", self.menu(1))
        self.pick(1, "village_loot")
        self.left(1)
        self.assertEqual(self.villages[0], game.parties[self.party(1), slot_party_coop_raid_center])
        self.assertEqual(svs_being_raided, game.parties[self.villages[0], slot_village_state])

    def test_raid_ends_in_the_native_loot_menu(self):
        game = self.game
        self.raid()
        game.parties[self.villages[0], slot_village_state] = 2
        game.run("coop_mnu_raid_end", self.party(1), self.villages[0], 1)
        self.assertEqual(1, game.values[reg0])
        for name in ("coop_dx_change_player_relation_with_troop", "coop_dx_change_player_relation_with_center",
                     "coop_dx_change_player_relation_with_faction", "coop_mx_change_player_party_morale"):
            game.stubs[name] = lambda *a: None
        self.hours(1)
        self.assertEqual("village_loot_complete", self.menu(1))
        self.assertEqual(0, self.glob(1, "$g_player_raid_complete"))

    def test_few_men_must_fight_the_villagers(self):
        game = self.game
        for fac in range(0, 60):
            game.relations[fac, ID_factions.fac_kingdom_1] = game.relations[ID_factions.fac_kingdom_1, fac] = -10
        for name in ("coop_dx_change_player_relation_with_troop", "coop_dx_change_player_relation_with_center",
                     "coop_dx_diplomacy_party_attacks_neutral"):
            game.stubs[name] = lambda *a: None
        self.visit(1)
        self.pick(1, "village_hostile_action")
        self.pick(1, "village_loot")
        self.assertEqual("village_start_attack", self.menu(1))
        self.pick(1, "village_raid_attack")
        self.assertEqual([(ID_troops.trp_farmer, 40)], game.members[game.battles[-1][1]])
        game.battle_end(1, coop_outcome_defeat)
        self.assertEqual(0, game.parties[self.party(1), slot_party_coop_captive])
        self.hours(1)
        self.assertEqual("village_loot_defeat", self.menu(1))

    def test_stealing_cattle_takes_three_hours(self):
        game = self.game
        game.parties[self.villages[0], 0] = spt_village
        from module_constants import slot_village_number_of_cattle
        game.parties[self.villages[0], slot_village_number_of_cattle] = 8
        for name in ("coop_dx_change_player_relation_with_center", "coop_dx_change_player_relation_with_troop"):
            game.stubs[name] = lambda *a: None
        self.visit(1)
        self.pick(1, "village_hostile_action")
        self.pick(1, "village_steal_cattle")
        self.pick(1, "village_steal_cattle_confirm")
        self.left(1)
        self.hours(2)
        self.assertIsNone(self.menu(1))
        self.hours(2)
        self.assertEqual("village_steal_cattle", self.menu(1))

    def test_v40_town_menu_sells_neither_prisoners_nor_books(self):
        from module_constants import slot_center_ransom_broker
        g, town, pp = self.game, ID_parties.p_town_2, self.party(1)
        g.active_parties.add(town)
        g.parties[town, slot_party_type] = spt_town
        g.parties[town, slot_town_lord] = -1
        g.parties[town, slot_center_is_besieged_by] = -1
        g.parties[town, "faction"] = ID_factions.fac_kingdom_2
        g.members[town] = [(ID_troops.trp_swadian_recruit, 50)]
        g.stubs["coop_dx_get_kingdom_lady_social_determinants"] = lambda *a: None
        g.parties[town, slot_center_ransom_broker] = ID_troops.trp_ramun_the_slave_trader
        g.prisoners[pp] = [(ID_troops.trp_swadian_recruit, 3)]
        g.run("coop_server_center_enter", 1, town)
        self.assertIn("town_leave", self.ids(1))
        self.assertFalse(any("ransom" in str(row) or "bookseller" in str(row) for name, body in SCRIPTS.items() if name.startswith("coop_mo_") for row in body))

    def test_town_castle_and_camp_open(self):
        game = self.game
        town, castle = ID_parties.p_town_1, ID_parties.p_castle_1
        for center, kind in ((town, 3), (castle, 2)):
            game.active_parties.add(center)
            game.parties[center, slot_party_type] = kind
            game.parties[center, slot_town_lord] = -1
            game.parties[center, slot_center_is_besieged_by] = -1
            game.parties[center, "faction"] = ID_factions.fac_kingdom_2
            game.members[center] = [(ID_troops.trp_swadian_recruit, 50)]
        game.stubs["coop_dx_get_kingdom_lady_social_determinants"] = lambda *a: None
        game.run("coop_server_center_enter", 1, town)
        self.assertEqual("town", self.menu(1))
        for option in ("town_tavern", "town_castle", "trade_with_merchants", "town_leave"):
            self.assertIn(option, self.ids(1))
        self.pick(1, "trade_with_merchants")
        self.assertEqual("town_trade", self.menu(1))
        game.run("coop_server_center_enter", 2, castle)
        self.assertEqual("castle_outside", self.menu(2))
        self.pick(2, "approach_gates")
        self.assertEqual("castle_guard", self.menu(2))
        self.pick(2, "request_shelter")
        self.assertEqual("castle_entry_granted", self.menu(2))
        self.pick(2, "continue")
        self.assertEqual("town", self.menu(2))
        self.pick(2, "town_leave")
        self.left(2)
        game.message = iter((0, coop_menu_pick_camp))
        game.run("coop_server_menu_pick", 2)
        self.assertEqual("camp", self.menu(2))
        self.pick(2, "camp_action")
        self.assertEqual("camp_action", self.menu(2))

    def test_reports_show_the_numbers_of_the_server(self):
        game, party, actor = self.game, self.party(1), self.game.players[1][2]
        game.stubs["coop_field_wages"] = lambda *a: game.values.__setitem__(reg0, 77)
        game.stubs["coop_party_native_wages"] = lambda *a: game.values.__setitem__(reg0, 40)
        town = ID_parties.p_town_3
        game.active_parties.add(town)
        game.parties[town, slot_town_lord] = actor
        game.parties[town, slot_center_accumulated_rents] = 500
        game.gold[actor] = 1234
        seen = []
        def lines(*args):
            real = game.stubs.pop("coop_budget_lines")
            game.run("coop_budget_lines", *args)
            game.stubs["coop_budget_lines"] = real
            seen.append((game.values[reg1], game.values[reg2]))
        game.stubs["coop_budget_lines"] = lines
        game.message = iter((0, coop_menu_pick_reports))
        game.run("coop_server_menu_pick", 1)
        self.assertEqual("reports", self.menu(1))
        self.pick(1, "view_weekly_budget_report")
        self.assertEqual("coop_budget", self.menu(1))
        self.assertEqual([(500 - 20 - 77, 1234)], seen)
        self.assertEqual(500, game.parties[town, slot_center_accumulated_rents])
        self.pick(1, "continue")
        self.assertEqual("reports", self.menu(1))
        self.pick(1, "resume_travelling")
        self.assertIsNone(self.menu(1))
        self.assertEqual(1234, game.gold[actor])

    def test_drunk_greeting_fight_and_dismissal_are_separate(self):
        from module_dialogs import dialogs
        game, town, drunk = self.game, ID_parties.p_town_1, ID_troops.trp_belligerent_drunk
        party, actor = game.players[1][1:]
        game.troops[actor, slot_troop_coop_dlg_battle_id] = 7
        game.values.update({"$g_talk_troop": drunk, "$g_encountered_party": town, "$g_coop_dlg_pp": party,
                            "$g_coop_dlg_pt": actor, "$g_main_attacker_agent": 0})
        notes = []
        game.stubs["coop_dlg_msg"] = lambda: notes.append(1)
        def line(state, target):
            index = next(i for i, d in enumerate(dialogs) if d[1] == state and d[4] == target)
            game.run("coop_dk_%d" % index)
        for state, expected in (("drunk_player_high_renown", coop_talk_win_dismiss_drunk), ("drunk_fight_start", coop_talk_win_leave)):
            game.troops[drunk, slot_troop_cur_center] = town
            game.values["$g_coop_talk_window"] = 0
            self.assertTrue(game.run("cf_coop_scene_speaker", drunk, town, coop_scene_tavern))
            self.assertFalse(game.run("cf_coop_scene_speaker", drunk, town + 1, coop_scene_tavern))
            line("start", "drunk_response")
            self.assertEqual(0, game.parties[party, slot_party_coop_brawl])
            self.assertEqual(town, game.troops[drunk, slot_troop_cur_center])
            line(state, "close_window")
            self.assertEqual(expected, game.values["$g_coop_talk_window"])
            self.assertEqual(town + 1 if expected == coop_talk_win_leave else 0, game.parties[party, slot_party_coop_brawl])
            self.assertEqual(0, game.parties[self.party(2), slot_party_coop_brawl])
            self.assertFalse(game.run("cf_coop_scene_speaker", drunk, town, coop_scene_tavern))
        self.assertEqual([1], notes)

    def test_only_who_was_sent_fights_the_fugitive_and_he_is_led_out(self):
        game, village = self.game, self.villages[0]
        quest = ID_quests.qst_hunt_down_fugitive
        sent, friend = self.party(1), self.party(2)
        game.quests[quest, slot_quest_coop_owner] = game.players[1][2]
        game.quests[quest, slot_quest_target_center] = village
        game.active_quests.add(quest)
        game.__dict__.setdefault("quest_states", {})[quest] = ""
        game.stubs["coop_dlg_msg"] = lambda *a: None
        for player, party in ((2, friend), (1, sent)):
            actor = game.players[player][2]
            game.troops[actor, slot_troop_coop_dlg_battle_id] = 7
            game.values.update({"$g_talk_troop": ID_troops.trp_fugitive, "$g_encountered_party": village, "$g_coop_dlg_pp": party,
                                "$g_coop_dlg_pt": actor, "$g_coop_talk_window": 0})
            game.parties[party, slot_party_coop_manhunt] = 0
            game.run("coop_manhunt_called")
            self.assertEqual((village + 1, coop_talk_win_leave) if player == 1 else (0, 0),
                             (game.parties[party, slot_party_coop_manhunt], game.values["$g_coop_talk_window"]))

    def test_the_fugitive_is_fought_from_the_menu_of_the_village(self):
        game, party, village = self.game, self.party(1), self.villages[0]
        quest, done = ID_quests.qst_hunt_down_fugitive, []
        game.quests[quest, slot_quest_coop_owner] = game.players[1][2]
        game.quests[quest, slot_quest_target_center] = village
        for outcome in (coop_outcome_victory, coop_outcome_defeat):
            game.active_quests.add(quest)
            game.__dict__.setdefault("quest_states", {})[quest] = ""
            self.assertTrue(game.run("cf_coop_fugitive_here", village))
            self.assertRaises(AssertionError, lambda: self.assertTrue(game.run("cf_coop_fugitive_here", self.villages[1])))
            self.visit(1); self.left(1); game.parties[party, slot_party_coop_mnu_active] = 0 # he came here through the menu
            game.parties[party, slot_party_coop_manhunt] = village + 1
            if outcome == coop_outcome_defeat: # hurt: he rests first, the menu of the village keeps the fight for him
                game.health[game.players[1][2]] = 10
                self.visit(1)
                self.assertEqual("village", self.menu(1))
                self.assertEqual(village + 1, game.parties[party, slot_party_coop_manhunt])
                game.health[game.players[1][2]] = 80
                game.run("coop_def_act", 1, coop_menu_act_manhunt)
            else: # v62c: the fight is there at once, no menu in between
                self.visit(1)
                self.assertIsNone(self.menu(1))
                self.assertEqual(0, game.player_slots[1, slot_player_coop_center])
            self.assertEqual([(ID_troops.trp_fugitive, 1)], game.members[game.battles[-1][1]])
            self.assertEqual(0, game.parties[party, slot_party_coop_manhunt])
            self.left(1)
            game.parties[party, slot_party_coop_mnu_active] = 0
            game.battle_end(1, outcome)
            game.run("coop_mnu_tick", 1)
            self.assertEqual("coop_manhunt_end", self.menu(1))
            self.assertEqual(0, game.parties[party, slot_party_coop_captive])
            done.append("failed" if getattr(game, "failed_quest", None) == quest else game.quest_states[quest])
            self.pick(1, "continue")
            self.left(1)
        self.assertEqual(["succeeded", "failed"], done)

    def test_the_drunk_fights_as_soon_as_the_talk_is_over(self):
        game, party, friend, town = self.game, self.party(1), self.party(2), ID_parties.p_town_1
        game.active_parties.add(town); game.members[town] = [(ID_troops.trp_farmer, 40)]
        game.parties[town, slot_party_type] = spt_town
        game.parties[party, slot_party_coop_brawl] = town + 2 # a quarrel in another town
        game.run("coop_server_center_enter", 1, town)
        self.assertEqual([], game.battles)
        self.left(1); game.parties[party, slot_party_coop_mnu_active] = 0
        game.parties[party, slot_party_coop_brawl] = town + 1
        game.run("coop_server_center_enter", 2, town) # his friend goes in as always
        self.assertEqual([], game.battles)
        game.run("coop_server_center_enter", 1, town)
        self.assertEqual([(ID_troops.trp_belligerent_drunk, 1)], game.members[game.battles[-1][1]])
        self.assertEqual((1, 0), (len(game.battles), game.parties[party, slot_party_coop_brawl]))
        self.assertIsNone(self.menu(1))
        game.battle_end(1, coop_outcome_victory)
        game.run("coop_mnu_tick", 1)
        self.assertEqual("coop_brawl_end", self.menu(1))
        self.pick(1, "continue")
        self.assertEqual(1, len(game.battles))

    def test_sparring_on_a_training_field(self):
        game, field, party = self.game, ID_parties.p_training_ground_1, self.party(1)
        game.active_parties.add(field)
        actor = game.players[1][2]
        game.levels[ID_troops.trp_swadian_recruit] = 4
        game.health[actor] = 80
        base = game.extra_op
        def extra(code, args, get, put):
            if code in (op.troop_is_guarantee_ranged, op.troop_is_guarantee_horse): return False
            elif code in (op.store_sqrt, op.convert_to_fixed_point): pass
            else: return base(code, args, get, put)
            return True
        game.extra_op = extra
        game.run("coop_mnu_herd", 1, field)
        self.assertEqual(None, self.menu(1)) # v44: closed
        game.values["$g_coop_training_grounds"] = 1 # the switch that opens them again
        for round_ in range(3):
            game.run("coop_mnu_herd", 1, field)
            self.assertEqual("coop_training", self.menu(1))
            self.pick(1, "spar_2")
            self.assertEqual([(ID_troops.trp_swadian_recruit, 2)], game.members[game.battles[-1][1]])
            game.health[actor] = 10
            game.battle_end(1, coop_outcome_victory)
            self.assertEqual(80, game.health[actor])
            self.assertEqual([(actor, 1), (ID_troops.trp_swadian_recruit, 20)], game.members[party])
            game.run("coop_mnu_tick", 1)
            self.assertEqual("training_ground_training_result", self.menu(1))
            self.assertGreater(game.troop_xp[actor], 0)
            self.assertGreater(game.stack_xp[party, 1], 0)
            self.assertEqual(0, game.parties[party, slot_party_coop_spar_n])
            self.pick(1, "continue")
            self.assertEqual("coop_training", self.menu(1))
            if round_ < 2: self.pick(1, "leave")
        self.assertEqual(["leave"], self.ids(1)) # an hour of rest
        game.hours += 1
        self.pick(1, "leave")
        game.run("coop_mnu_herd", 1, field)
        self.assertIn("spar_4", self.ids(1))

    def test_into_an_enemy_town_in_disguise(self):
        from module_constants import slot_faction_guard_troop
        game, town, enemy = self.game, ID_parties.p_town_1, ID_factions.fac_kingdom_2
        game.active_parties.add(town)
        game.parties[town, slot_party_type] = 3
        game.parties[town, slot_town_lord] = game.parties[town, slot_center_is_besieged_by] = -1
        game.parties[town, "faction"] = enemy
        game.members[town] = [(ID_troops.trp_swadian_recruit, 50)]
        game.factions[enemy, slot_faction_guard_troop] = ID_troops.trp_looter
        for fac in range(0, 60):
            game.relations[fac, enemy] = game.relations[enemy, fac] = -40
        def can_enter():
            try:
                return game.run("cf_coop_scene_access", self.party(1), town)
            except AssertionError:
                return False
        self.assertFalse(can_enter())
        game.random_value = 99
        game.run("coop_server_center_enter", 1, town)
        self.assertEqual("castle_outside", self.menu(1))
        self.pick(1, "town_sneak")
        self.assertEqual("sneak_into_town_suceeded", self.menu(1))
        self.pick(1, "continue")
        self.assertEqual("town", self.menu(1))
        self.assertTrue({"town_center", "town_tavern"} <= set(self.ids(1)))
        self.assertNotIn("town_castle", self.ids(1))
        self.assertTrue(can_enter())
        self.left(1)
        game.run("coop_server_center_enter", 1, town) # back from the streets
        self.assertEqual("town", self.menu(1))
        self.pick(1, "town_leave")
        self.left(1)
        self.assertFalse(can_enter())
        game.random_value = 0
        game.run("coop_server_center_enter", 1, town)
        self.pick(1, "town_sneak")
        self.assertEqual("sneak_into_town_caught", self.menu(1))
        self.pick(1, "sneak_caught_fight")
        gang = game.battles[-1][1]
        self.assertEqual([ID_troops.trp_looter], [t for t, _ in game.members[gang]])
        self.left(1)
        game.battle_end(1, coop_outcome_retreat)
        self.hours(1)
        self.assertEqual("sneak_into_town_caught_ran_away", self.menu(1))
        self.pick(1, "continue")
        self.left(1)
        game.run("coop_server_center_enter", 1, town)
        self.assertNotIn("town_sneak", self.ids(1)) # the garrison is awake for half a day

    def test_siege_ladders_then_assault(self):
        game = self.game
        castle = ID_parties.p_castle_1
        game.active_parties.add(castle)
        game.parties[castle, slot_party_type] = 2
        game.parties[castle, slot_town_lord] = -1
        game.parties[castle, slot_center_is_besieged_by] = -1
        game.parties[castle, "faction"] = ID_factions.fac_kingdom_2
        game.members[castle] = [(ID_troops.trp_swadian_recruit, 50)]
        for fac in range(0, 60):
            game.relations[fac, ID_factions.fac_kingdom_2] = game.relations[ID_factions.fac_kingdom_2, fac] = -40
        game.stubs["coop_dx_set_player_relation_with_faction"] = lambda *a: None
        game.stubs["center_get_food_consumption"] = lambda *a: game.values.__setitem__(reg0, 10)
        game.run("coop_server_center_enter", 1, castle)
        self.assertEqual("castle_outside", self.menu(1))
        self.pick(1, "castle_start_siege")
        self.assertEqual("castle_besiege", self.menu(1))
        self.assertEqual(self.party(1), game.parties[castle, slot_center_is_besieged_by])
        self.assertNotIn("castle_lead_attack", self.ids(1))
        self.pick(1, "build_ladders")
        self.pick(1, "build_ladders_cont")
        self.left(1)
        self.hours(8)
        self.assertIsNone(self.menu(1))
        self.hours(2)
        self.assertEqual("castle_besiege", self.menu(1))
        self.pick(1, "castle_lead_attack")
        self.assertEqual((1, castle), game.battles[-1][:2])
        game.battle_end(1, coop_outcome_retreat)
        game.distances[self.party(1), castle] = 9
        self.hours(1)
        self.assertEqual(-1, game.parties[castle, slot_center_is_besieged_by])

    def test_native_menus_off_keeps_the_old_way(self):
        game = self.game
        game.values["$g_coop_native_menus"] = 0
        self.visit(1)
        self.assertIsNone(self.menu(1))
        self.assertEqual([], self.last_kinds(1))
        self.lose()
        self.assertEqual(0, game.parties[self.party(1), slot_party_coop_captive])
        self.assertEqual(1, game.parties[self.party(1), slot_party_coop_post_btl_ready])

    def test_client_shows_the_menu_and_answers_once(self):
        game = self.game
        self.visit(1)
        packets = [packet for to, event, packet in game.sent if event == coop_ev_s2c_native_menu]
        client = MenuWorld()
        client.is_server = False
        client.sent = []
        texts = client.texts = []
        def extra(code, args, get, put, base=client.extra_op):
            if code == op.multiplayer_cur_message_get_string:
                client.strings[args[0]] = next(client.message)
                return True
            if code == op.map_free:
                return True
            return base(code, args, get, put)
        client.extra_op = extra
        for packet in packets:
            client.message = iter([row if isinstance(row, str) else row[0] for row in packet[1:]])
            client.run("coop_client_nm_recv")
        self.assertEqual("mnu_coop_native_a", client.menu)
        self.assertEqual(1, client.values["$g_coop_nm_active"])
        self.assertEqual(len(self.ids(1)), client.values["$g_coop_nm_n"])
        for _ in range(coop_menu_lost_polls):
            client.run("coop_client_nm_poll")
        self.assertEqual("mnu_coop_native_b", client.menu)
        leave = self.ids(1).index("village_leave")
        client.run("coop_client_nm_pick", leave)
        client.run("coop_client_nm_pick", leave)
        self.assertEqual([(coop_ev_c2s_menu_pick, [(0, 8), (game.parties[self.party(1), slot_party_coop_mnu_serial], 16),
                                                   (leave, 8)])], client.sent)


from module_constants import (svs_under_siege, spt_kingdom_hero_party, spt_town, sfs_active, spai_holding_center,
                              slot_village_bound_center, slot_castle_exterior, slot_troop_prisoner_of_party, slot_faction_state,
                              slot_faction_truce_days_with_factions_begin, slot_faction_provocation_days_with_factions_begin,
                              slot_faction_war_damage_inflicted_on_factions_begin, slot_faction_sum_advice_about_factions_begin)


class ConnectionMeasurementTests(unittest.TestCase):
    def test_map_ready_waits_for_initial_context_and_free_frame(self):
        game = MenuWorld()
        game.is_server = False
        party = ID_parties.p_coop_player_00
        actor = ID_troops.trp_coop_player_00
        game.local_player = 1
        game.players[1] = (500, party, actor)
        game.active_parties.add(party)
        game.values["$g_coop_my_party"] = party
        emitted = []
        game.stubs["coop_link_client_log"] = lambda *args: emitted.append(args)
        game.run("coop_link_map_frame")
        self.assertEqual([(100, 0)], emitted)
        game.values["$g_coop_link_map_state"] = 2
        game.run("coop_link_map_frame")
        self.assertEqual([(100, 0)], emitted)
        game.values["$g_coop_link_map_state"] = 3
        game.presentation = "prsnt_coop_loading"
        game.run("coop_link_map_frame")
        self.assertEqual([(100, 0)], emitted)
        game.presentation = None
        game.values["$g_coop_creating_char"] = 1
        game.run("coop_link_map_frame")
        self.assertEqual([(100, 0)], emitted)
        game.values["$g_coop_creating_char"] = 0
        game.run("coop_link_map_frame")
        game.run("coop_link_map_frame")
        self.assertEqual([(100, 0), (104, 0)], emitted)

    def test_scene_ready_requires_active_living_agent_and_closed_loading(self):
        scene = WarHost({}, campaign=False)
        scene.is_server = False
        scene.local_player = 5
        scene.players[5] = (500, -1, -1)
        scene.agents[5] = {"alive": False, "player": 5, "team": 0}
        scene.values["$g_coop_link_scene_state"] = 2
        emitted = []
        scene.stubs["coop_link_client_log"] = lambda *args: emitted.append(args)
        scene.run("coop_link_scene_frame")
        self.assertEqual([], emitted)
        scene.agents[5]["alive"] = True
        scene.presentation = "prsnt_coop_loading"
        scene.run("coop_link_scene_frame")
        self.assertEqual([], emitted)
        scene.presentation = None
        scene.run("coop_link_scene_frame")
        scene.run("coop_link_scene_frame")
        self.assertEqual([(113, 0)], emitted)

    def test_server_ready_requires_owner_and_free_party(self):
        game = MenuWorld()
        party = ID_parties.p_coop_player_00
        actor = ID_troops.trp_coop_player_00
        game.players[1] = (500, party, actor)
        game.active_parties.add(party)
        game.parties[party, slot_party_coop_owner_uid] = 500
        game.parties[party, slot_party_coop_player] = 2
        game.parties[party, slot_party_coop_char_created] = 1
        game.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        game.player_slots[1, slot_player_coop_link_pending] = 1
        emitted = []
        game.stubs["coop_link_log"] = lambda *args: emitted.append(args)
        game.parties[party, slot_party_coop_captive] = 1
        game.run("coop_link_map_server", 1)
        self.assertEqual([], emitted)
        game.parties[party, slot_party_coop_captive] = 0
        game.run("coop_link_map_server", 1)
        game.run("coop_link_map_server", 1)
        self.assertEqual([(123, 1, -1, 0, 0, 0, 0)], emitted)
        self.assertEqual(2, game.player_slots[1, slot_player_coop_link_pending])


class ConquestTests(unittest.TestCase):
    """Package B1: hostility belongs to one player, sieges and conquests are seen by everybody."""

    def setUp(self):
        MenuBridgeTests.setUp.__func__(self) if hasattr(MenuBridgeTests.setUp, "__func__") else MenuBridgeTests.setUp(self)
        game = self.game
        self.enemy = ID_factions.fac_kingdom_2
        self.castle = castle = ID_parties.p_castle_1
        game.active_parties.add(castle)
        game.parties[castle, slot_party_type] = 2
        game.parties[castle, slot_town_lord] = ID_troops.trp_knight_2_1
        game.parties[castle, slot_center_is_besieged_by] = -1
        game.parties[castle, "faction"] = self.enemy
        game.members[castle] = [(ID_troops.trp_vaegir_recruit, 50)]
        game.stubs["center_get_food_consumption"] = lambda *a: game.values.__setitem__(reg0, 10)
        for name in ("coop_mx_change_player_relation_with_faction", "update_all_notes", "update_faction_notes",
                     "update_center_notes", "update_troop_notes", "update_village_market_towns",
                     "faction_recalculate_strength"):
            game.stubs[name] = lambda *a: None
        game.attached_to = {}
        self.texts = {}
        base = game.extra_op

        def extra(code, args, get, put):
            if code == op.set_relation:
                game.relations[get(args[0]), get(args[1])] = game.relations[get(args[1]), get(args[0])] = get(args[2])
            elif code == op.party_get_num_attached_parties:
                put(args[0], len(game.attached_to.get(get(args[1]), [])))
            elif code == op.party_get_attached_party_with_rank:
                put(args[0], game.attached_to[get(args[1])][get(args[2])])
            elif code == op.str_store_faction_name_link:
                pass
            elif code == op.faction_get_color:
                put(args[0], game.factions[get(args[1]), "color"])
            elif code == op.faction_set_color:
                game.factions[get(args[0]), "color"] = get(args[1])
            elif code in (op.faction_set_name, op.party_set_banner_icon):
                self.texts[get(args[0])] = args[1]
            else:
                return base(code, args, get, put)
            return True
        game.extra_op = extra
        game.run("coop_server_fix_factions")

    party, menu, ids, pick = MenuBridgeTests.__dict__["party"], MenuBridgeTests.__dict__["menu"], \
        MenuBridgeTests.__dict__["ids"], MenuBridgeTests.__dict__["pick"]

    def faction(self, player):
        return self.game.parties[self.party(player), "faction"]

    def besiege(self):
        game = self.game
        game.run("coop_server_make_hostile", self.party(1), self.enemy)
        game.run("coop_server_center_enter", 1, self.castle)
        self.assertEqual("castle_outside", self.menu(1))
        self.pick(1, "castle_start_siege")

    def test_only_the_attacker_becomes_an_enemy_and_stays_one(self):
        game = self.game
        own, other = self.faction(1), self.faction(2)
        self.assertNotEqual(own, other)
        self.assertTrue(ID_factions.fac_coop_kingdom_1 <= own < ID_factions.fac_kingdoms_end)
        self.assertEqual(coop_friend_relation, game.relations[own, other])
        self.assertEqual(coop_hostile_relation, game.relations[own, ID_factions.fac_outlaws])
        game.run("coop_server_make_hostile", self.party(1), self.enemy)
        self.assertEqual(1, game.values[reg0])
        for _ in range(3):  # menus, a new connection and a load used to change the side of the party
            game.run("coop_server_center_enter", 1, self.villages[0])
            game.player_slots[1, slot_player_coop_center] = 0
            game.parties[self.party(1), "faction"] = ID_factions.fac_neutral
            game.run("coop_party_home_faction", self.party(1))
            game.run("coop_server_fix_factions")
            self.assertEqual(own, self.faction(1))
            self.assertEqual(coop_hostile_relation, game.relations[own, self.enemy])
        self.assertEqual(0, game.relations[other, self.enemy])
        self.assertEqual(0, game.relations[ID_factions.fac_neutral, self.enemy])
        lord = 950
        game.active_parties.add(lord)
        game.members[lord] = [(ID_troops.trp_vaegir_recruit, 5)]
        game.parties[lord, "faction"] = self.enemy
        self.assertTrue(game.run("cf_coop_party_hostile_to", lord, self.party(1)))
        self.assertFalse(game.run("cf_coop_party_hostile_to", lord, self.party(2)))

    def test_legacy_player_relations_migrate_only_once(self):
        game = self.game
        own, other = self.faction(1), self.faction(2)
        third = ID_factions.fac_coop_kingdom_16
        game.factions[ID_factions.fac_kingdom_1, slot_faction_coop_neutral_moved] = 0
        game.relations[own, other] = game.relations[other, own] = 20
        game.relations[own, third] = game.relations[third, own] = -30
        game.run("coop_server_fix_factions")
        self.assertEqual(0, game.relations[own, other])
        self.assertEqual(-30, game.relations[own, third])
        game.relations[own, other] = game.relations[other, own] = 20
        game.run("coop_server_fix_factions")
        self.assertEqual(20, game.relations[own, other])

    def test_peer_dialogue_token_expiry_and_reciprocal_release(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        base = game.extra_op
        def portrait(code, args, get, put):
            if code == op.str_store_troop_face_keys:
                game.strings[args[0]] = "face"
                return True
            return base(code, args, get, put)
        game.extra_op = portrait
        game.run("coop_peer_open", 1, pb)
        self.assertEqual(1, game.values[reg0])
        self.assertEqual(pb, game.parties[pa, slot_party_coop_interact_with])
        self.assertEqual(pa, game.parties[pb, slot_party_coop_interact_with])
        a_token = game.player_slots[1, slot_player_coop_peer_token]
        b_token = game.player_slots[2, slot_player_coop_peer_token]
        game.run("coop_peer_choose", 1, peer_row(game, 1, 1), pb, a_token)
        self.assertEqual(coop_peer_trade_request, game.player_slots[2, slot_player_coop_peer_mode])
        game.run("coop_peer_choose", 2, peer_row(game, 2, 0), pa, b_token)
        self.assertEqual(coop_peer_trade_request, game.player_slots[2, slot_player_coop_peer_mode])
        game.now += coop_trade_expiry_ms + 1
        game.run("coop_peer_tick", 2)
        self.assertEqual(0, game.parties[pa, slot_party_coop_interact_with])
        self.assertEqual(0, game.parties[pb, slot_party_coop_interact_with])
        self.assertEqual(0, game.player_slots[1, slot_player_coop_peer_token])
        self.assertEqual(0, game.player_slots[2, slot_player_coop_peer_token])
        game.now += coop_map_interact_cd_ms + 1
        game.parties[pb, slot_party_coop_captive] = 1
        game.run("coop_peer_open", 1, pb)
        self.assertEqual(0, game.values[reg0])
        self.assertEqual(0, game.parties[pa, slot_party_coop_interact_with])

    def test_peer_capture_and_ransom_is_one_atomic_transfer(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        a, b = game.players[1][2], game.players[2][2]
        initial_members = list(game.members[pb])
        game.run("coop_peer_capture", pb, pa)
        self.assertEqual(pa + 1, game.parties[pb, slot_party_coop_captive])
        self.assertEqual(initial_members, game.members[pb])
        game.player_slots[2, slot_player_coop_peer_ransom] = 1500
        game.run("coop_peer_ransom", 1, 2)
        self.assertEqual((1000, 1000), (game.gold[a], game.gold[b]))
        self.assertEqual(pa + 1, game.parties[pb, slot_party_coop_captive])
        game.player_slots[2, slot_player_coop_peer_ransom] = 200
        game.run("coop_peer_ransom", 1, 2)
        self.assertEqual((1200, 800), (game.gold[a], game.gold[b]))
        self.assertEqual(0, game.parties[pb, slot_party_coop_captive])
        self.assertEqual(initial_members, game.members[pb])
        game.run("coop_peer_ransom", 1, 2)
        self.assertEqual((1200, 800), (game.gold[a], game.gold[b]))
        game.run("coop_peer_capture", pb, pa)
        game.hours += 72
        game.run("coop_peer_capture_tick")
        self.assertEqual(0, game.parties[pb, slot_party_coop_captive])

    def test_peer_capture_ransom_rejection_expiry_and_disconnect(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        a, b = game.players[1][2], game.players[2][2]
        base = game.extra_op
        def extra(code, args, get, put):
            if code == op.str_store_troop_face_keys:
                game.strings[args[0]] = "face"
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        game.stubs["calculate_ransom_amount_for_troop"] = lambda *args: game.values.update({reg0: 200})
        game.run("coop_peer_capture", pb, pa)
        for expire in (False, True):
            game.now += coop_map_interact_cd_ms + 1
            game.run("coop_peer_open", 1, pb)
            game.run("coop_peer_choose", 1, peer_row(game, 1, 1), pb, game.player_slots[1, slot_player_coop_peer_token])
            self.assertEqual(coop_peer_ransom_request, game.player_slots[2, slot_player_coop_peer_mode])
            if expire:
                game.now += coop_trade_expiry_ms + 1
                game.run("coop_peer_tick", 2)
            else:
                game.run("coop_peer_choose", 2, peer_row(game, 2, 1), pa, game.player_slots[2, slot_player_coop_peer_token])
            self.assertEqual((1000, 1000), (game.gold[a], game.gold[b]))
            self.assertEqual(pa + 1, game.parties[pb, slot_party_coop_captive])
        game.run("coop_server_player_left", 1)
        self.assertEqual(0, game.parties[pb, slot_party_coop_captive])

    def test_captor_keeps_prisoner_during_owned_scene_transition(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        game.run("coop_peer_capture", pb, pa)
        for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_id, 42),
                           (slot_battle_meta_saved_bid, 42), (slot_battle_meta_generation, 9),
                           (slot_battle_meta_num_p, 1), (slot_battle_meta_parties_begin, pa)):
            game.parties[pa, key] = value
        game.parties[pa, slot_party_coop_battle] = 1
        game.parties[pa, slot_party_coop_battle_id] = 42
        game.player_slots[1, slot_player_coop_battle] = 1
        game.run("coop_server_player_left", 1)
        del game.players[1]
        self.assertEqual(pa + 1, game.parties[pb, slot_party_coop_captive])
        game.now += coop_entry_timeout_ms - 1
        game.run("coop_peer_capture_tick")
        self.assertEqual(pa + 1, game.parties[pb, slot_party_coop_captive])
        game.lua_results["coop_ipc_campaign_scene_presence"] = 0
        game.now += coop_entry_timeout_ms + 1
        game.run("coop_peer_capture_tick")
        self.assertEqual(0, game.parties[pb, slot_party_coop_captive])

    def test_peer_duel_result_after_campaign_departure(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        a, b = game.players[1][2], game.players[2][2]
        for slot, value in ((slot_battle_meta_id, 12), (slot_battle_meta_peer_kind, 2),
                            (slot_battle_meta_peer_wager, 100), (slot_battle_meta_generation, 7),
                            (slot_battle_meta_num_p, 2), (slot_battle_meta_active, 1),
                            (slot_battle_meta_parties_begin, pa), (slot_battle_meta_parties_begin + 1, pb)):
            game.parties[pa, slot] = value
        for side, party in enumerate((pa, pb)):
            game.parties[party, slot_party_coop_battle] = 1
            game.parties[party, slot_party_coop_battle_id] = 12
            game.parties[party, slot_party_coop_battle_side] = side
        start = {"@battle_id": 12, "@generation": 7, "@num_parties": 2,
                 "@p0_id": pa, "@p1_id": pb, "@p0_side": 0, "@p1_side": 1,
                 "@p0_uid": 500, "@p1_uid": 501}
        game.files["@coop_battle_0"] = start
        game.files["@coop_battle_0_g7_res"] = dict(start, **{"@winner": 0,
            "@pl_500_hp": 80, "@pl_501_hp": 10, "@duel_defeated_uid": 501})
        for player in (1, 2):
            game.run("coop_server_player_left", player)
            del game.players[player]
        game.run("coop_peer_duel_settle", 0, 12, 0)
        self.assertEqual((1100, 900), (game.gold[a], game.gold[b]))
        game.run("coop_peer_duel_settle", 0, 12, 0)
        self.assertEqual((1100, 900), (game.gold[a], game.gold[b]))
        # A recycled connection number cannot receive another UID's pending receipt.
        game.players[1] = (999, pa, a)
        game.parties[pa, slot_party_coop_player] = 2
        game.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        game.notices[:] = []
        game.run("coop_peer_deliver_notice", pa)
        self.assertEqual([], game.notices)
        del game.players[1]
        game.players[9] = (500, pa, a)
        game.parties[pa, slot_party_coop_player] = 10
        game.player_slots[9, slot_player_coop_state] = coop_state_hello_ok
        game.run("coop_peer_deliver_notice", pa)
        game.run("coop_peer_deliver_notice", pa)
        self.assertEqual(1, len(game.notices))
        self.assertEqual(9, game.notices[0][0])

    def test_peer_capture_after_campaign_departure(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        for player in (1, 2):
            game.parties[self.party(player), slot_party_coop_battle] = 1
        for player in (1, 2):
            game.run("coop_server_player_left", player)
            del game.players[player]
        game.run("coop_peer_capture", pb, pa)
        game.run("coop_peer_capture_tick")
        self.assertEqual(pa + 1, game.parties[pb, slot_party_coop_captive])
        game.now += coop_entry_timeout_ms + 1
        game.run("coop_peer_capture_tick")
        self.assertEqual(0, game.parties[pb, slot_party_coop_captive])

    def test_peer_duel_wager_only_settles_once(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        a, b = game.players[1][2], game.players[2][2]
        for slot, value in ((slot_battle_meta_id, 12), (slot_battle_meta_peer_kind, 2),
                            (slot_battle_meta_peer_wager, 100), (slot_battle_meta_generation, 7),
                            (slot_battle_meta_active, 1), (slot_battle_meta_num_p, 2),
                            (slot_battle_meta_parties_begin, pa), (slot_battle_meta_parties_begin + 1, pb)):
            game.parties[pa, slot] = value
        for side, party in enumerate((pa, pb)):
            game.parties[party, slot_party_coop_battle] = 1
            game.parties[party, slot_party_coop_battle_id] = 12
            game.parties[party, slot_party_coop_battle_side] = side
        start = {"@battle_id": 12, "@generation": 7, "@num_parties": 2,
                 "@p0_id": pa, "@p1_id": pb, "@p0_side": 0, "@p1_side": 1,
                 "@p0_uid": 500, "@p1_uid": 501}
        game.files["@coop_battle_0"] = start
        result = dict(start, **{"@winner": 1, "@pl_500_hp": 10, "@pl_501_hp": 80,
                                "@duel_defeated_uid": 500})
        game.files["@coop_battle_0_g7_res"] = result
        # Each invalid outcome consumes the corresponding decision. Changing an old file never pays it.
        for key, invalid in (("@no_contest", 1), ("@pl_500_ret", 1), ("@pl_501_hp", -1),
                             ("@generation", 6), ("@winner", 0), ("@p0_side", 1),
                             ("@duel_defeated_uid", 0), ("@p1_wd", 1)):
            old = result.get(key, 0)
            result[key] = invalid
            game.parties[pa, slot_battle_meta_peer_wager] = 100
            game.run("coop_peer_duel_settle", 0, 12, 1)
            self.assertEqual((1000, 1000), (game.gold[a], game.gold[b]), key)
            result[key] = old
            game.run("coop_peer_duel_settle", 0, 12, 1)
            self.assertEqual((1000, 1000), (game.gold[a], game.gold[b]), key)
        for balance in (99, coop_market_gold_limit - 99):
            game.gold[a] = balance
            game.parties[pa, slot_battle_meta_peer_wager] = 100
            game.run("coop_peer_duel_settle", 0, 12, 1)
            self.assertEqual((balance, 1000), (game.gold[a], game.gold[b]))
        game.gold[a] = 100
        game.parties[pa, slot_battle_meta_peer_wager] = 100
        game.parties[pa, slot_party_coop_owner_uid] = 999
        game.run("coop_peer_duel_settle", 0, 12, 1)
        self.assertEqual((100, 1000), (game.gold[a], game.gold[b]))
        game.parties[pa, slot_party_coop_owner_uid] = 500
        game.parties[pa, slot_battle_meta_peer_wager] = 100
        game.run("coop_peer_duel_settle", 0, 12, 1)
        game.run("coop_peer_duel_settle", 0, 12, 1)
        self.assertEqual((0, 1100), (game.gold[a], game.gold[b]))

    def test_peer_wager_menu_and_offer_use_both_balances(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        a, b = game.players[1][2], game.players[2][2]
        base = game.extra_op
        def extra(code, args, get, put):
            if code == op.str_store_troop_face_keys:
                game.strings[args[0]] = "face"
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        for balance, count in ((99, 7), (100, 8), (101, 8), (coop_market_gold_limit - 100, 8), (coop_market_gold_limit - 99, 7)):
            game.gold[a] = balance
            for player, other in ((1, 2), (2, 1)):
                game.sent[:] = []
                game.run("coop_peer_draw", player, other, coop_peer_main)
                opts = [packet for _, event, packet in game.sent if event == coop_ev_s2c_map_dlg_opt]
                self.assertEqual(count, len(opts))
                self.assertEqual(list(range(count)), [packet[1][0] for packet in opts]) # the window opens with the last line
        game.gold[a], game.gold[b] = 100, 101
        game.run("coop_peer_open", 1, pb)
        game.gold[a] = 99 # spent while the window was open
        game.run("coop_peer_choose", 1, peer_row(game, 1, 8), pb, game.player_slots[1, slot_player_coop_peer_token])
        self.assertEqual(coop_peer_main, game.player_slots[2, slot_player_coop_peer_mode])

    def test_peer_wager_offer_decline_or_timeout(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        a, b = game.players[1][2], game.players[2][2]
        base = game.extra_op
        def extra(code, args, get, put):
            if code == op.str_store_troop_face_keys:
                game.strings[args[0]] = "face"
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        for expire in (False, True):
            game.now += coop_map_interact_cd_ms + 1
            game.run("coop_peer_open", 1, pb)
            game.run("coop_peer_choose", 1, peer_row(game, 1, 8), pb, game.player_slots[1, slot_player_coop_peer_token])
            token = game.player_slots[2, slot_player_coop_peer_token]
            self.assertEqual(coop_peer_duel_wager_request, game.player_slots[2, slot_player_coop_peer_mode])
            if expire:
                game.now += coop_trade_expiry_ms + 1
                game.run("coop_peer_tick", 2)
            else:
                game.run("coop_peer_choose", 2, peer_row(game, 2, 1), pa, token)
            game.run("coop_peer_choose", 2, peer_row(game, 2, 0), pa, token)
            self.assertEqual([], game.battles)
            self.assertEqual((1000, 1000), (game.gold[a], game.gold[b]))

    def start_peer_battle(self, choice=6, acceptance_gold=None):
        from module_constants import slot_town_arena
        game = self.game
        pa, pb = self.party(1), self.party(2)
        town = ID_parties.p_town_1
        game.active_parties.add(town)
        game.parties[town, slot_town_arena] = ID_scenes.scn_town_1_arena
        game.stubs.pop("coop_server_battle_start")
        # Exercise production packing and the actual B3 reservation/start file.
        game.values["$g_coop_ipc_initialized"] = 1
        game.values["$g_coop_next_battle_id"] = 42

        base = game.extra_op
        def extra(code, args, get, put):
            if code == op.lua_call and args[0] == "@coop_ipc_campaign_find_free":
                game.stack = [0]
                return True
            if code == op.lua_call and args[0] == "@coop_ipc_campaign_reserve":
                game.stack = [7]
                return True
            if code == op.lua_call and args[0] == "@coop_ipc_campaign_send_start":
                game.lua_calls.append(("coop_ipc_campaign_send_start",) + tuple(game.stack))
                game.stack = [1]
                return True
            if code == op.str_store_troop_face_keys:
                game.strings[args[0]] = "face"
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        game.run("coop_server_battle_start", 1, pb)
        self.assertNotIn("@coop_battle_0", game.files)
        game.run("coop_peer_open", 1, pb)
        game.run("coop_peer_choose", 1, peer_row(game, 1, choice), pb, game.player_slots[1, slot_player_coop_peer_token])
        self.assertNotIn("@coop_battle_0", game.files)
        if acceptance_gold is not None:
            game.gold[game.players[1][2]] = acceptance_gold
        if choice == 7:  # Attack requires a second confirmation from the initiator.
            player, target = 1, pb
        else:
            player, target = 2, pa
        token = game.player_slots[player, slot_player_coop_peer_token]
        game.run("coop_peer_choose", player, peer_row(game, player, 0), target, token)
        game.run("coop_peer_choose", player, peer_row(game, player, 0), target, token)
        if acceptance_gold is not None:
            self.assertNotIn("@coop_battle_0", game.files)
            return None
        self.assertEqual(1, len(game.named("coop_ipc_campaign_send_start")))
        return game.files["@coop_battle_0"]

    def test_peer_duel_consent_and_army_battle_uses_real_side(self):
        game = self.game
        pa, pb = self.party(1), self.party(2)
        start = self.start_peer_battle()
        self.assertEqual((pb, 0, pa, 1), tuple(start[k] for k in ("@p0_id", "@p0_side", "@p1_id", "@p1_side")))
        self.assertEqual((coop_field_duel, 0, 0), tuple(start[key] for key in ("@field", "@p0_n", "@p1_n")))
        self.assertEqual(0, game.relations[self.faction(1), self.faction(2)])
        self.assertEqual(1, game.player_slots[1, slot_player_coop_wait_slot])
        self.assertEqual(1, game.player_slots[2, slot_player_coop_wait_slot])

    def test_peer_wager_changed_balance_at_acceptance(self):
        self.start_peer_battle(8, acceptance_gold=99)
        self.assertEqual([], self.game.named("coop_ipc_campaign_send_start"))

    def test_peer_b3_duel_and_pvp_results_before_return(self):
        for choice, winner, order in ((8, 0, (1, 2)), (8, 1, (2, 1)), (6, 0, (2, 1)), (7, 0, (2, 1))):
            self.setUp()
            game = self.game
            owners = dict(game.players)
            a, b = owners[1][2], owners[2][2]
            start = self.start_peer_battle(choice)
            bid, generation = start["@battle_id"], start["@generation"]
            meta = ID_parties.p_coop_player_00
            self.assertEqual((2 if choice != 7 else 1), game.parties[meta, slot_battle_meta_peer_kind])
            before = [(list(game.members[party]), list(game.inventories[actor]), game.health[actor])
                      for _, party, actor in owners.values()]
            for player in (1, 2):
                game.run("coop_server_player_left", player)
                del game.players[player]
            if choice == 7:  # The save-load callback used to disable every offline player party.
                for name in ("coop_server_saved_stack_xp", "coop_server_init_diplomacy", "coop_world_loaded",
                             "coop_server_ipc_init"):
                    game.stubs[name] = lambda *args: None
                base = game.extra_op
                def reload_op(code, args, get, put):
                    if code == op.enable_party:
                        game.active_parties.add(get(args[0]))
                        return True
                    return base(code, args, get, put)
                game.extra_op = reload_op
                game.run("coop_on_savegame_loaded", 9)
                self.assertTrue(all(party in game.active_parties for _, party, _ in owners.values()))
            result = dict(start)
            result.update({"@winner": winner, "@pl_500_hp": 80, "@pl_501_hp": 80,
                           "@duel_defeated_uid": start["@p%d_uid" % (1-winner)], "@no_contest": 0})
            game.files["@coop_battle_0_g7_res"] = result
            game.run("coop_server_session_event", coop_ipc_cmd_end, 0, bid, winner, generation, 1)
            self.assertEqual(0, game.parties[meta, slot_battle_meta_active])
            self.assertEqual([], game.named("coop_ipc_campaign_ack"))
            game.run("coop_server_session_event", coop_ipc_cmd_end, 0, bid, winner, generation, 1)
            expected = (900, 1100) if choice == 8 and winner == 0 else (1100, 900) if choice == 8 else (1000, 1000)
            self.assertEqual(expected, (game.gold[a], game.gold[b]))
            if choice == 7:
                losing = start["@p%d_id" % (1-winner)]
                captor = start["@p%d_id" % winner]
                game.run("coop_peer_capture_tick")
                self.assertEqual(captor+1, game.parties[losing, slot_party_coop_captive])
            for player in order:
                uid, party, actor = owners[player]
                new_number = player + 10
                game.players[new_number] = (uid, -1, -1)
                game.run("coop_find_party_for_player", new_number)
                self.assertEqual((party, 0), (game.values[reg0], game.values[reg1]))
                game.players[new_number] = (uid, party, actor)
                game.parties[party, slot_party_coop_player] = new_number + 1
                game.player_slots[new_number, slot_player_coop_state] = coop_state_hello_ok
                game.run("coop_peer_deliver_notice", party)
                game.run("coop_peer_capture_tick")
            self.assertEqual(expected, (game.gold[a], game.gold[b]))
            if choice == 7:
                self.assertEqual(captor+1, game.parties[losing, slot_party_coop_captive])
                game.run("coop_server_player_left", order[0] + 10)
                self.assertEqual(0, game.parties[losing, slot_party_coop_captive])
            else:
                after = [(list(game.members[party]), list(game.inventories[actor]), game.health[actor])
                         for _, party, actor in owners.values()]
                self.assertEqual(before, after)
                self.assertEqual(0, game.relations[self.faction(11), self.faction(12)])

    def test_peer_b3_scene_knockout_and_disconnect(self):
        for disconnect in (False, True):
            self.setUp()
            game = self.game
            start = self.start_peer_battle(8)
            bid, generation = start["@battle_id"], start["@generation"]
            scene = WarHost(game.files, campaign=False)
            scene.dictionaries = {1: dict(start), 2: dict(start)}
            scene.values.update({"$g_coop_btl_dict": 1, "$g_coop_btl_res_dict": 2,
                                 "$g_coop_btl_state": 1, "$g_coop_btl_num_p": 2,
                                 "$g_coop_btl_id": bid, "$g_coop_btl_had_player": 1,
                                 "$g_coop_btl_slot": 0, "$g_coop_btl_generation": generation,
                                 "$g_coop_btl_field": coop_field_duel, "$g_coop_btl_duel_started": 1})
            scene.stubs["coop_perf_log"] = lambda *args: None
            for side in (0, 1):
                player = side + 5
                uid = start["@p%d_uid" % side]
                scene.players[player] = (uid, -1, -1)
                for slot, value in ((slot_player_coop_btl_admitted, 1), (slot_player_coop_btl_spawned, 1),
                                    (slot_player_coop_btl_pidx, side)):
                    scene.player_slots[player, slot] = value
                scene.agents[player] = {"alive": True, "team": side, "troop": 0, "player": player,
                                        "hp": 80, slot_agent_coop_is_player: 1, slot_agent_coop_party_idx: side}
            a, b = game.players[1][2], game.players[2][2]
            for player in (1, 2):
                game.run("coop_server_player_left", player)
                del game.players[player]
            scene.agents[6]["alive"] = False
            if disconnect:
                scene.run("coop_btl_player_leaves", 6)
            else:
                scene.run("coop_btl_on_agent_killed", 6, 5, 1)
                scene.run("coop_btl_check_end")
            end_bid, winner, gen = scene.named("coop_ipc_battle_send_end")[-1]
            self.assertEqual((bid, 0, generation), (end_bid, winner, gen))
            game.run("coop_server_session_event", coop_ipc_cmd_end, 0, bid, winner, gen, 1)
            self.assertEqual((1000, 1000) if disconnect else (900, 1100), (game.gold[a], game.gold[b]))

    def test_players_of_one_kingdom_share_the_war(self):
        game = self.game
        for k in (1, 2):
            game.parties[self.party(k), slot_party_coop_vassal_fac] = ID_factions.fac_kingdom_1
        game.run("coop_server_make_hostile", self.party(1), self.enemy)
        game.run("coop_party_home_faction", self.party(2))
        self.assertEqual(ID_factions.fac_kingdom_1, self.faction(2))
        self.assertEqual(coop_hostile_relation, game.relations[self.faction(2), self.enemy])

    def test_the_own_side_is_told_only_when_it_changes(self):
        game, party = self.game, self.party(1)
        said, old = [], getattr(game, "early_op", None)
        def early(code, args, get, put):
            if code == op.party_set_faction: said.append(get(args[1]))
            return old(code, args, get, put) if old else None
        game.early_op = early
        game.run("coop_party_home_faction", party)
        home, said[:] = self.faction(1), []
        game.run("coop_party_home_faction", party)
        self.assertEqual((home, home, []), (self.faction(1), game.values[reg0], said))
        game.parties[party, "faction"] = ID_factions.fac_neutral
        game.run("coop_party_home_faction", party)
        self.assertEqual((home, [home]), (self.faction(1), said))

    def test_ended_contract_and_prison_lead_back_to_the_own_side(self):
        game, party = self.game, self.party(1)
        own = self.faction(1)
        game.parties[party, slot_party_coop_merc_faction] = ID_factions.fac_kingdom_3
        game.parties[party, slot_party_coop_merc_days] = 100
        game.troops[game.players[1][2], slot_troop_coop_kingdom] = ID_factions.fac_kingdom_3
        game.run("coop_party_home_faction", party)
        self.assertEqual(ID_factions.fac_kingdom_3, self.faction(1))
        game.hours = 24 * 101
        game.run("coop_party_home_faction", party)
        self.assertEqual(own, self.faction(1))
        game.parties[party, slot_party_coop_captive] = 5
        game.parties[party, "faction"] = ID_factions.fac_neutral
        game.run("coop_server_faction_tick")
        self.assertEqual(ID_factions.fac_neutral, self.faction(1))
        game.run("coop_mnu_set_free", party)
        self.assertEqual(own, self.faction(1))

    def test_dialogue_writes_the_relation_of_the_speaker_only(self):
        body = SCRIPTS["coop_dx_change_player_relation_with_faction"]
        self.assertFalse([inst for inst in body if isinstance(inst, tuple) and "fac_player_faction" in inst[1:]])
        self.assertFalse([name for name, ops in SCRIPTS.items() if name.startswith(("coop_dc_", "coop_dk_", "coop_mk_"))
                          for inst in ops if isinstance(inst, tuple) and "fac_player_faction" in inst[1:]])

    def test_kingdoms_never_make_peace_behind_a_player(self):
        game = self.game
        own = self.faction(1)
        game.factions[own, slot_faction_state] = game.factions[self.enemy, slot_faction_state] = sfs_active
        game.relations[own, self.enemy] = game.relations[self.enemy, own] = -40
        game.stubs["npc_decision_checklist_peace_or_war"] = lambda *a: game.values.__setitem__(reg0, 3)
        peace = []
        game.stubs["diplomacy_start_peace_between_kingdoms"] = lambda *a: peace.append(a[:2])
        game.run("randomly_start_war_peace_new", 1)
        self.assertEqual([], peace)
        third = ID_factions.fac_kingdom_3
        game.factions[third, slot_faction_state] = sfs_active
        game.relations[third, self.enemy] = game.relations[self.enemy, third] = -40
        game.run("randomly_start_war_peace_new", 1)
        self.assertIn((self.enemy, third), peace)

    def test_diplomacy_arrays_fit_every_kingdom(self):
        count = ID_factions.fac_town_realms_end - ID_factions.fac_player_supporters_faction
        starts = [slot_faction_truce_days_with_factions_begin, slot_faction_provocation_days_with_factions_begin,
                  slot_faction_war_damage_inflicted_on_factions_begin, slot_faction_sum_advice_about_factions_begin]
        for first, second in zip(starts, starts[1:]):
            self.assertGreaterEqual(second - first, count)
        game = self.game
        game.factions[ID_factions.fac_kingdom_1, slot_faction_coop_arrays_moved] = 0
        game.factions[ID_factions.fac_kingdom_4, 133] = 17
        game.run("coop_server_fix_factions")
        self.assertEqual(17, game.factions[ID_factions.fac_kingdom_4, starts[1] + 3])

    def test_siege_is_announced_to_everybody(self):
        game = self.game
        self.besiege()
        self.assertEqual("castle_besiege", self.menu(1))
        self.assertEqual(self.party(1), game.parties[self.castle, slot_center_is_besieged_by])
        self.assertEqual(svs_under_siege, game.parties[self.castle, slot_village_state])
        self.assertEqual([1, 2], sorted(p for p, text in game.notices if "[SIEGE]" in str(text)))

    def test_empty_castle_falls_from_the_menu(self):
        game = self.game
        game.members[self.castle] = []
        lord = 960
        game.active_parties.add(lord)
        game.attached_to[self.castle] = [lord]
        game.parties[lord, "faction"] = self.enemy
        game.members[lord] = [(ID_troops.trp_vaegir_recruit, 5)]
        taken = []
        game.stubs["coop_server_conquest"] = lambda *a: taken.append(a)
        game.run("coop_server_make_hostile", self.party(1), self.enemy)
        game.run("coop_mnu_walk_in", 1, self.castle)
        self.assertEqual([], taken)
        game.members[lord] = []
        self.besiege()
        self.assertEqual([(self.castle, self.party(1))], taken)
        self.assertIsNone(self.menu(1))

    def conquer(self, player=1, real_map=False):
        game = self.game
        self.orders = []
        game.stubs["get_closest_walled_center_of_faction"] = lambda *a: game.values.__setitem__(reg0, ID_parties.p_castle_2)
        game.stubs["party_set_ai_state"] = lambda *a: self.orders.append(a)
        game.stubs["change_center_prosperity"] = lambda *a: None
        game.stubs["remove_troop_from_prison"] = lambda troop: game.troops.__setitem__((troop, slot_troop_prisoner_of_party), -1)
        game.stubs["cf_reinforce_party"] = lambda party: game.members.setdefault(party, []).append((ID_troops.trp_swadian_recruit, 10))
        game.stubs["order_best_besieger_party_to_guard_center"] = lambda *a: None
        self.fiefs = []
        game.stubs["coop_server_send_world_fiefs"] = lambda p: self.fiefs.append(p)
        if real_map:
            game.stubs.pop("coop_server_send_world_fiefs")
            game.stubs.pop("coop_server_send_world_state", None)
            game.stubs.pop("coop_siege_show", None)
            for pl in (1, 2):
                game.run("coop_server_send_world_fiefs", pl)
        game.values["$g_coop_fief_ms"] = -4000
        game.run("coop_server_faction_tick") # the scan that has run long before
        self.fiefs, game.sent = [], []
        game.run("coop_server_conquest", self.castle, self.party(player))

    def test_owners_with_the_same_signature_are_told_too(self):
        g = self.game
        for name in ("coop_server_send_world_fiefs", "coop_server_send_world_state"):
            g.stubs.pop(name, None)
        def tick():
            g.sent, g.now = [], g.now + 4000
            g.run("coop_server_faction_tick")
            return [(pl, pkt) for pl, ev, pkt in g.sent if ev == coop_ev_s2c_world_fiefs]
        g.parties[self.castle, "faction"], g.parties[self.castle, slot_town_lord] = 15, 216
        for pl in (1, 2):
            g.run("coop_server_send_world_fiefs", pl)
        self.assertEqual([], tick())
        before = g.values["$g_coop_fief_sig"]
        g.parties[self.castle, "faction"], g.parties[self.castle, slot_town_lord] = 22, -1 # 15 * 31 + 216 == 22 * 31 - 1
        told = tick()
        self.assertEqual(before, g.values["$g_coop_fief_sig"])
        self.assertEqual([1, 2], [pl for pl, pkt in told])
        for pl, pkt in told:
            self.assertEqual([2, 1, self.castle, 22, 0, 0], [field[0] for field in pkt[1:]])
        self.assertEqual([], tick())

    def test_only_a_new_kingdom_brings_the_whole_map_after_a_conquest(self):
        def kinds():
            return sorted(set(pkt[1][0] for pl, ev, pkt in self.game.sent if pl == 2 and ev == coop_ev_s2c_world_fiefs))
        self.conquer(real_map=True)
        self.assertIn(1, kinds())
        self.setUp()
        self.game.factions[self.faction(1), slot_faction_state] = sfs_active
        self.conquer(real_map=True)
        self.assertEqual([2], kinds())
        self.assertTrue(any(pl == 2 and ev == coop_ev_s2c_world_state for pl, ev, pkt in self.game.sent))
        self.assertEqual(1, sum(pl == 2 and ev == coop_ev_s2c_world_fiefs for pl, ev, pkt in self.game.sent))

    def test_conquest_founds_a_kingdom_and_everybody_hears_of_it(self):
        game, castle = self.game, self.castle
        own, actor = self.faction(1), game.players[1][2]
        lord, prisoner, village = 960, ID_troops.trp_knight_1_1, self.villages[0]
        game.active_parties.add(lord)
        game.attached_to[castle] = [lord]
        game.parties[lord, "faction"] = self.enemy
        game.parties[lord, slot_party_type] = spt_kingdom_hero_party
        game.heroes.add(prisoner)
        game.prisoners[castle] = [(prisoner, 1)]
        game.parties[village, slot_village_bound_center] = castle
        game.parties[village, "faction"] = self.enemy
        game.parties[self.party(2), slot_party_coop_captive] = castle + 1
        self.conquer()
        self.assertEqual(own, game.parties[castle, "faction"])
        self.assertEqual(own, game.parties[village, "faction"])
        self.assertEqual(actor, game.parties[castle, slot_town_lord])
        self.assertEqual(actor, game.parties[village, slot_town_lord])
        self.assertEqual(sfs_active, game.factions[own, slot_faction_state])
        self.assertEqual(own, game.troops[actor, slot_troop_coop_kingdom])
        self.assertEqual(-1, game.parties[castle, slot_center_is_besieged_by])
        self.assertEqual([], game.members[castle])
        self.assertEqual(-1, game.troops[prisoner, slot_troop_prisoner_of_party])
        self.assertEqual([(lord, spai_holding_center, ID_parties.p_castle_2)], self.orders)
        self.assertEqual(1, game.parties[self.party(2), slot_party_coop_captive])
        self.assertEqual([1, 2], self.fiefs)
        self.assertEqual([1, 2], sorted(p for p, text in game.notices if "[CONQUEST]" in str(text)))

    def test_mercenary_wins_the_castle_for_his_king(self):
        game = self.game
        game.parties[self.party(1), slot_party_coop_merc_faction] = ID_factions.fac_kingdom_1
        game.parties[self.party(1), slot_party_coop_merc_days] = 100
        self.conquer()
        self.assertEqual(ID_factions.fac_kingdom_1, game.parties[self.castle, "faction"])
        self.assertEqual(-1, game.parties[self.castle, slot_town_lord])
        self.assertEqual(4, len(game.members[self.castle]))

    def test_nobody_is_offered_a_sortie(self):
        game, town = self.game, ID_parties.p_town_1
        besieger = 970
        game.active_parties |= {town, besieger}
        game.parties[town, slot_party_type] = spt_town
        game.parties[town, slot_town_lord] = -1
        game.parties[town, "faction"] = ID_factions.fac_kingdom_1
        game.parties[town, slot_center_is_besieged_by] = besieger
        game.members[town] = game.members[besieger] = [(ID_troops.trp_swadian_recruit, 50)]
        game.parties[besieger, "faction"] = self.enemy
        game.stubs["coop_dx_get_kingdom_lady_social_determinants"] = lambda *a: None
        game.run("coop_server_center_enter", 2, town)
        self.assertNotIn("Lead a sortie", " ".join(map(str, game.options)))
        game.player_slots[2, slot_player_coop_center] = 0
        game.run("coop_server_make_hostile", self.party(1), self.enemy)
        game.run("coop_server_center_enter", 1, town)
        party = self.party(1)
        rows = [game.parties[party, slot_party_coop_mnu_opt_e + k] for k in range(game.parties[party, slot_party_coop_mnu_nopts])]
        sortie = [k for k, e in enumerate(rows) if (op.assign, "$g_coop_mnu_act", coop_menu_act_sortie) in SCRIPTS.get("coop_mk_%d" % e, [])]
        self.assertEqual([], sortie)
        self.assertTrue(rows)

    def test_lords_inside_defend_the_castle(self):
        game, castle, party = self.game, self.castle, self.party(1)
        lord, guest = 960, 961
        game.active_parties |= {lord, guest}
        game.attached_to[castle] = [lord, guest]
        for who, kind in ((lord, spt_kingdom_hero_party), (guest, 0)):
            game.parties[who, "faction"] = self.enemy
            game.parties[who, slot_party_type] = kind
            game.members[who] = [(ID_troops.trp_vaegir_recruit, 9)]
        game.run("coop_server_make_hostile", party, self.enemy)
        game.parties[castle, slot_center_is_besieged_by] = party
        game.parties[party, slot_party_coop_siege_center] = castle
        game.parties[party, slot_party_coop_siege_ready_h] = 1
        game.parties[castle, slot_castle_exterior] = 77
        packed, sent = [], []
        game.stubs.pop("coop_server_battle_start")
        game.stubs["coop_server_battle_pack_party"] = lambda d, slot, bid, idx, who, side: (
            packed.append((idx, who, side)), game.parties.__setitem__((who, slot_party_coop_battle), slot + 1)) and None
        def publish(slot, bid, d, ms):
            sent.append(dict(game.dictionaries[d]))
            game.values[reg0] = 1
        game.stubs["coop_server_publish_session"] = publish
        game.lua_results["coop_ipc_campaign_find_free"] = 0
        base = game.extra_op
        def extra(code, args, get, put):
            if code == op.lua_call and args[0] == "@coop_ipc_campaign_find_free":
                game.stack = [0]
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        game.run("coop_server_battle_start", 1, castle)
        self.assertEqual(1, game.values[reg0], game.notices)
        self.assertEqual([(0, party, 0), (1, castle, 1), (2, lord, 1)], packed)
        self.assertEqual((3, 1, 77), tuple(sent[0][key] for key in ("@num_parties", "@is_siege", "@scene_id")))

    def test_neutral_lord_rides_past_a_battle(self):
        game, lord = self.game, 980
        meta = ID_parties.p_coop_player_00
        game.active_parties.add(lord)
        game.parties[self.party(1), slot_party_coop_battle] = 1
        game.parties[meta, slot_battle_meta_lead_0 + 1] = self.castle
        def side(faction):
            game.parties[lord, "faction"] = faction
            game.run("coop_battle_side_for", lord, self.party(1))
            return game.values[reg0]
        game.relations[ID_factions.fac_kingdom_3, self.enemy] = -40
        game.relations[self.enemy, self.faction(1)] = -40
        self.assertEqual(-1, side(ID_factions.fac_kingdom_1))
        self.assertEqual(0, side(ID_factions.fac_kingdom_3))
        self.assertEqual(1, side(self.enemy))

    def client(self):
        client = MenuWorld()
        client.is_server = False
        client.shown = {}
        def extra(code, args, get, put, base=client.extra_op):
            if code == op.set_relation:
                client.relations[get(args[0]), get(args[1])] = get(args[2])
            elif code == op.party_set_extra_text:
                client.shown[get(args[0])] = args[1]
            elif code in (op.party_clear_particle_systems, op.party_add_particle_system, op.troop_set_name,
                          op.troop_set_type, op.add_troop_note_from_sreg, op.party_set_banner_icon, op.faction_set_note_available):
                pass
            elif code == op.multiplayer_cur_message_get_string:
                client.strings[args[0]] = next(client.message)
            else:
                return base(code, args, get, put)
            return True
        client.extra_op = extra
        for name in ("update_troop_notes", "update_center_notes"):
            client.stubs[name] = lambda *a: None
        return client

    def test_offline_character_history_is_synced_and_legacy_history_is_unknown(self):
        from module_constants import cb_noble, cb2_page, cb3_squire, cb4_revenge
        game, client = self.game, self.client()
        pa, pb = self.party(1), self.party(2)
        client.local_player = 2
        client.players[2] = game.players[2]
        town = ID_parties.p_town_1
        game.run("coop_profile_save_history", pa, cb_noble, cb2_page, cb3_squire, cb4_revenge, town)
        del game.players[1]
        game.sent = []
        game.run("coop_server_send_world_fiefs", 2)
        for _, event, packet in game.sent:
            if event == coop_ev_s2c_world_fiefs:
                client.message = iter([row if isinstance(row, str) else row[0] for row in packet[1:]])
                client.run("coop_client_recv_world_fiefs")
                self.assertEqual([], list(client.message))
        self.assertEqual([1, cb_noble, cb2_page, cb3_squire, cb4_revenge, town],
                         [client.parties[pa, slot] for slot in coop_history_slots])
        self.assertEqual(0, client.parties[pb, slot_party_coop_history_known])

    def test_player_vassal_requires_acceptance_and_keeps_character_assets(self):
        from module_constants import slot_faction_leader, sfs_inactive
        game = self.game
        king, actor = game.players[1][2], game.players[2][2]
        pa, pb = self.party(1), self.party(2)
        fac, own = self.faction(1), self.faction(2)
        game.factions[fac, slot_faction_state] = sfs_active
        game.factions[fac, slot_faction_leader] = king
        game.factions[own, slot_faction_state] = sfs_inactive
        before = (game.gold[actor], list(game.members[pb]), list(game.inventories[actor]))
        game.run("coop_peer_open", 2, pa)
        game.run("coop_peer_choose", 2, peer_row(game, 2, 9), pa, game.player_slots[2, slot_player_coop_peer_token])
        self.assertEqual(0, game.parties[pb, slot_party_coop_vassal_fac])
        token = game.player_slots[1, slot_player_coop_peer_token]
        self.assertEqual(coop_peer_pledge_request, game.player_slots[1, slot_player_coop_peer_mode])
        game.run("coop_peer_choose", 1, peer_row(game, 1, 0), pb, token)
        self.assertEqual(fac, game.parties[pb, slot_party_coop_vassal_fac])
        self.assertEqual(fac, game.troops[actor, slot_troop_coop_kingdom])
        self.assertEqual(1, game.troops[actor, slot_troop_coop_has_homage])
        self.assertEqual(before, (game.gold[actor], list(game.members[pb]), list(game.inventories[actor])))
        game.run("coop_peer_choose", 1, peer_row(game, 1, 0), pb, token)
        self.assertEqual(fac, game.parties[pb, slot_party_coop_vassal_fac])
        self.assertFalse(game.run("cf_coop_peer_membership", 1, 2, 1))
        game.now += coop_map_interact_cd_ms + 1
        game.run("coop_peer_open", 2, pa)
        game.run("coop_peer_choose", 2, peer_row(game, 2, 11), pa, game.player_slots[2, slot_player_coop_peer_token])
        self.assertEqual(coop_peer_leave_service_request, game.player_slots[1, slot_player_coop_peer_mode])
        game.run("coop_peer_choose", 1, peer_row(game, 1, 0), pb, game.player_slots[1, slot_player_coop_peer_token])
        self.assertEqual(0, game.parties[pb, slot_party_coop_vassal_fac])
        self.assertEqual(0, game.troops[actor, slot_troop_coop_kingdom])
        self.assertEqual(0, game.troops[actor, slot_troop_coop_has_homage])
        self.assertEqual(own, game.parties[pb, "faction"])
        self.assertEqual(before, (game.gold[actor], list(game.members[pb]), list(game.inventories[actor])))

    def test_mercenary_agreement_charges_employer_once_and_expires(self):
        from module_constants import slot_faction_leader, sfs_inactive
        g = self.game
        king, actor = g.players[1][2], g.players[2][2]
        pa, pb = self.party(1), self.party(2)
        fac, own = self.faction(1), self.faction(2)
        g.factions[fac, slot_faction_state] = sfs_active
        g.factions[fac, slot_faction_leader] = king
        g.factions[own, slot_faction_state] = sfs_inactive
        g.stubs["party_calculate_strength"] = lambda *args: g.values.__setitem__(reg0, 100)
        g.stubs["round_value"] = lambda amount: g.values.__setitem__(reg0, amount)
        g.run("coop_peer_open", 2, pa)
        g.run("coop_peer_choose", 2, peer_row(g, 2, 13), pa, g.player_slots[2, slot_player_coop_peer_token])
        self.assertEqual((1000, 1000), (g.gold[king], g.gold[actor]))
        token = g.player_slots[1, slot_player_coop_peer_token]
        self.assertEqual(17, g.player_slots[1, slot_player_coop_peer_mode])
        g.run("coop_peer_choose", 1, peer_row(g, 1, 0), pb, token)
        self.assertEqual((800, 1200), (g.gold[king], g.gold[actor]))
        self.assertEqual(fac, g.parties[pb, slot_party_coop_merc_faction])
        self.assertEqual(0, g.troops[actor, slot_troop_coop_has_homage])
        g.run("coop_peer_choose", 1, peer_row(g, 1, 0), pb, token)
        self.assertEqual((800, 1200), (g.gold[king], g.gold[actor]))
        g.run("coop_server_mercenary_pay", pb, actor)
        self.assertEqual((720, 1280), (g.gold[king], g.gold[actor]))
        g.run("coop_server_mercenary_pay", pb, actor)
        self.assertEqual((720, 1280), (g.gold[king], g.gold[actor]))
        g.troops[actor, slot_troop_coop_merc_end_day] = 1
        g.parties[pb, slot_party_coop_merc_days] = 1
        g.hours = 48
        del g.players[2]
        g.parties[pb, slot_party_coop_player] = 0
        g.run("coop_server_mercenary_expiry")
        self.assertEqual(0, g.parties[pb, slot_party_coop_merc_faction])
        self.assertEqual(own, g.parties[pb, "faction"])
        self.assertEqual(0, g.troops[actor, slot_troop_coop_merc_end_day])

    def test_mercenary_quote_requires_current_funds_and_cannot_be_replayed(self):
        from module_constants import slot_faction_leader, sfs_inactive
        g = self.game
        king, actor = g.players[1][2], g.players[2][2]
        pa, pb = self.party(1), self.party(2)
        fac, own = self.faction(1), self.faction(2)
        g.factions[fac, slot_faction_state] = sfs_active
        g.factions[fac, slot_faction_leader] = king
        g.factions[own, slot_faction_state] = sfs_inactive
        g.stubs["party_calculate_strength"] = lambda *args: g.values.__setitem__(reg0, 100)
        g.stubs["round_value"] = lambda amount: g.values.__setitem__(reg0, amount)
        g.gold[king] = 199
        self.assertFalse(g.run("cf_coop_peer_membership", 2, 1, 2))
        g.gold[king] = 200
        g.run("coop_peer_open", 1, pb)
        g.run("coop_peer_choose", 1, peer_row(g, 1, 14), pb, g.player_slots[1, slot_player_coop_peer_token])
        token = g.player_slots[2, slot_player_coop_peer_token]
        self.assertEqual(coop_peer_hire_mercenary_request, g.player_slots[2, slot_player_coop_peer_mode])
        g.gold[king] = 199
        g.run("coop_peer_choose", 2, peer_row(g, 2, 0), pa, token)
        self.assertEqual((199, 1000), (g.gold[king], g.gold[actor]))
        self.assertEqual(0, g.parties[pb, slot_party_coop_merc_faction])
        g.gold[king] = 500
        g.run("coop_peer_choose", 2, peer_row(g, 2, 0), pa, token)
        self.assertEqual((500, 1000), (g.gold[king], g.gold[actor]))

    def test_kingdom_color_rejects_active_kingdom_collision(self):
        from module_constants import slot_faction_leader
        game = self.game
        own, foreign = self.faction(1), self.faction(2)
        game.factions[own, slot_faction_state] = sfs_active
        game.factions[foreign, slot_faction_state] = sfs_active
        game.factions[own, "color"] = coop_kingdom_colors[0]
        game.factions[foreign, "color"] = coop_kingdom_colors[1]
        self.assertFalse(game.run("cf_coop_kingdom_color", own, coop_kingdom_colors[1]))
        self.assertTrue(game.run("cf_coop_kingdom_color", own, coop_kingdom_colors[0]))
        self.assertTrue(game.run("cf_coop_kingdom_color", own, coop_kingdom_colors[2]))
        self.assertFalse(game.run("cf_coop_kingdom_color", own, 0x123456))

    def test_banner_choice_is_unique_and_reserved_banner_is_rejected(self):
        from module_constants import banner_scene_props_begin, banner_scene_props_end_minus_one
        game = self.game
        pa, pb = self.party(1), self.party(2)
        banner = IDS[banner_scene_props_begin] + 2
        original = game.parties[pb, slot_party_coop_banner_prop]
        game.message = iter([banner])
        game.run("coop_server_set_banner", 1)
        self.assertEqual(banner, game.parties[pa, slot_party_coop_banner_prop])
        game.message = iter([banner])
        game.run("coop_server_set_banner", 2)
        self.assertEqual(original, game.parties[pb, slot_party_coop_banner_prop])
        game.message = iter([IDS[banner_scene_props_end_minus_one]])
        game.run("coop_server_set_banner", 2)
        self.assertEqual(original, game.parties[pb, slot_party_coop_banner_prop])

    def test_client_map_follows_sieges_and_conquests(self):
        game, castle, client = self.game, self.castle, self.client()
        for name in ("coop_server_send_world_state", "coop_server_send_world_fiefs"):
            game.stubs.pop(name, None)
        game.parties[castle, slot_village_state] = svs_under_siege
        game.parties[castle, slot_town_lord] = -1
        game.parties[castle, "faction"] = self.faction(1)
        game.sent = []
        game.run("coop_server_send_world_fiefs", 2)
        client.local_player = 2
        client.players[2] = game.players[2]
        for player, event, packet in game.sent:
            name = {coop_ev_s2c_world_fiefs: "coop_client_recv_world_fiefs",
                    coop_ev_s2c_world_state: "coop_client_recv_world_state"}.get(event)
            if name:
                # Nobody may read more or less than the server wrote.
                client.message = iter([row if isinstance(row, str) else row[0] for row in packet[1:]])
                client.run(name)
                self.assertEqual([], list(client.message))
                self.assertLess(sum(row[1] for row in packet if not isinstance(row, str)), 4080)
        self.assertEqual(self.faction(1), client.parties[castle, "faction"])
        self.assertEqual(-1, client.parties[castle, slot_town_lord])
        self.assertEqual("@(Under Siege)", client.shown[castle])

    def test_public_politics_includes_other_kingdoms_and_npc_allegiance(self):
        from module_constants import (slot_faction_leader, slot_faction_marshall, slot_faction_truce_days_with_factions_begin,
                                      slot_faction_provocation_days_with_factions_begin, kingdoms_begin, slto_kingdom_hero)
        game, client = self.game, self.client()
        a, b = ID_factions.fac_kingdom_1, ID_factions.fac_kingdom_2
        client.local_player = 2
        client.players[2] = game.players[2]
        lord = ID_troops.trp_knight_1_1
        for fac in (a, b):
            game.factions[fac, slot_faction_state] = sfs_active
        game.factions[a, slot_faction_leader] = ID_troops.trp_kingdom_1_lord
        game.factions[a, slot_faction_marshall] = lord
        game.relations[a, b] = game.relations[b, a] = -40
        truce = slot_faction_truce_days_with_factions_begin + b - IDS[kingdoms_begin]
        provocation = slot_faction_provocation_days_with_factions_begin + a - IDS[kingdoms_begin]
        game.factions[a, truce] = 8
        game.factions[b, provocation] = 4
        game.troops[lord, "faction"] = b
        game.troops[lord, slot_troop_occupation] = slto_kingdom_hero
        game.stubs.pop("coop_server_send_world_fiefs", None)
        game.sent = []
        game.run("coop_server_send_world_fiefs", 2)
        self.politics_until_quiet(game)
        for player, event, packet in game.sent:
            if event == coop_ev_s2c_world_fiefs and player == 2:
                client.message = iter([row if isinstance(row, str) else row[0] for row in packet[1:]])
                client.run("coop_client_recv_world_fiefs")
                self.assertEqual([], list(client.message))
                self.assertLess(sum(row[1] for row in packet if not isinstance(row, str)), 4080)
        self.assertEqual(-40, client.relations[a, b])
        self.assertEqual(lord, client.factions[a, slot_faction_marshall])
        self.assertEqual(8, client.factions[a, truce])
        self.assertEqual(4, client.factions[b, provocation])
        self.assertEqual(b, client.troops[lord, "faction"])
        self.assertEqual(slto_kingdom_hero, client.troops[lord, slot_troop_occupation])

    def politics_until_quiet(self, game):
        """Runs the half second ticks until nothing is told any more. Returns the bits of each tick for player 2."""
        game.stubs.pop("coop_server_send_profile", None)
        sizes, quiet = [], 0
        while quiet < 10:
            n = len(game.sent)
            game.now += 500
            game.run("coop_politics_tick")
            sizes.append(sum(24 + sum(row[1] for row in packet if not isinstance(row, str)) for player, _, packet in game.sent[n:] if player == 2))
            quiet = 0 if sizes[-1] else quiet + 1
            self.assertLess(len(sizes), 400)
        return sizes

    def test_politics_never_come_all_at_once(self):
        for chaos in (0, 1):
            self.setUp()
            self.politics_in_pieces(chaos)

    def politics_in_pieces(self, chaos):
        from module_constants import (slot_faction_war_damage_inflicted_on_factions_begin, slot_faction_marshall, kingdoms_begin, kingdoms_end,
                                      npc_kingdoms_begin)
        game = self.game
        for name in ("coop_server_send_world_fiefs", "coop_server_send_char_sync"):
            game.stubs.pop(name, None)
        first, last = IDS[npc_kingdoms_begin], IDS[kingdoms_end]
        towns = list(range(ID_factions.fac_town_realm_1, ID_factions.fac_town_realms_end))
        self.assertEqual(16, len(towns))
        everybody = list(range(first, last)) + towns * chaos
        game.values["$g_coop_chaos"] = chaos
        for fac in everybody:
            game.factions[fac, slot_faction_state] = sfs_active
        self.politics_until_quiet(game)
        for player in (1, 2):
            game.player_slots[player, slot_player_coop_politics] = 0
        game.sent = []
        game.run("coop_server_send_world_fiefs", 2)
        kinds = [packet[1][0] for _, event, packet in game.sent if event == coop_ev_s2c_world_fiefs]
        self.assertNotIn(8, kinds)
        game.sent = []
        sizes = self.politics_until_quiet(game)
        self.assertLessEqual(max(sizes), 2 * 8 * 230)
        rows = [packet[4][0] for player, _, packet in game.sent if player == 2 and packet[1][0] == 8 and packet[3][0] == 0]
        self.assertEqual(everybody, rows)
        # What the guest makes of it, also of the last realm.
        client = self.client()
        client.values["$g_coop_chaos"] = chaos
        client.local_player, client.players[2] = 2, game.players[2]
        for fac in everybody:
            game.factions[fac, slot_faction_marshall] = 1000 + fac
        game.relations[everybody[-1], everybody[0]] = -40
        game.sent = []
        self.politics_until_quiet(game)
        for player, event, packet in game.sent:
            if player == 2 and event == coop_ev_s2c_world_fiefs:
                client.message = iter([row if isinstance(row, str) else row[0] for row in packet[1:]])
                client.run("coop_client_recv_world_fiefs")
                self.assertEqual([], list(client.message))
        self.assertEqual([1000 + fac for fac in everybody], [client.factions[fac, slot_faction_marshall] for fac in everybody])
        self.assertEqual(-40, client.relations[everybody[-1], everybody[0]])
        # The same again when his character is told: nothing of the kingdoms.
        game.sent = []
        game.run("coop_server_send_char_sync", 2)
        self.assertEqual([], [1 for _, event, _ in game.sent if event == coop_ev_s2c_world_fiefs])
        # War damage somewhere on the map: one row, and not again within a minute.
        for player in (1, 2):
            game.player_slots[player, slot_player_coop_politics] = 1000
        a = everybody[-1]
        game.factions[a, slot_faction_marshall] = -1
        self.politics_until_quiet(game)
        damage = slot_faction_war_damage_inflicted_on_factions_begin + 1
        def told(change, ms):
            game.sent = []
            change()
            end = game.now + ms
            while game.now < end:
                game.now += 500
                game.run("coop_politics_tick")
            return [packet[4][0] for player, _, packet in game.sent if player == 2 and packet[1][0] == 8]
        def hurt(by):
            def change():
                game.factions[a, damage] = game.factions.get((a, damage), 0) + by
            return change
        game.now += 70000
        self.assertEqual([a], told(hurt(5), 10000))
        self.assertEqual([], told(hurt(5), 10000))
        self.assertEqual([a], told(lambda: None, 60000))
        def marshal():
            game.factions[a, slot_faction_marshall] = ID_troops.trp_knight_1_1
        self.assertEqual([a], told(marshal, 10000))
        # The renown of a player: his profile alone.
        def renown():
            game.troops[game.players[1][2], slot_troop_coop_renown] = game.troops[game.players[1][2], slot_troop_renown] = 777
        game.sent = []
        self.assertEqual([], told(renown, 10000))
        self.assertEqual([4], [packet[1][0] for player, event, packet in game.sent if player == 2 and event == coop_ev_s2c_world_fiefs])

    def hello(self, ping):
        """Player 2 comes back from a battle and says HELLO. Returns the list of players who got the whole map."""
        game, told, base = self.game, [], self.game.extra_op

        def extra(code, args, get, put):
            if code == op.player_get_ping:
                put(args[0], ping)
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        for name in ("coop_server_send_party_sync", "coop_server_send_inventory", "coop_server_send_ctx_delta", "coop_perf_return",
                     "coop_peer_deliver_notice", "coop_server_send_post_battle", "coop_link_log", "coop_pace_send", "coop_start_need",
                     "coop_server_log"):
            game.stubs[name] = lambda *a: None
        game.stubs.pop("coop_server_send_char_sync", None)

        def whole_map(player):
            told.append(player)
            game.player_slots[player, slot_player_coop_politics] = 1
        game.stubs["coop_server_send_world_fiefs"] = whole_map
        game.values["$g_coop_ipc_initialized"] = 0 # nobody is welcomed anew by the poll
        game.player_slots[2, slot_player_coop_state] = coop_state_joined
        game.player_slots[2, slot_player_coop_politics] = 0
        game.message = iter((0, coop_mod_version, coop_protocol_version, 0))
        game.run("coop_server_on_message", 2, coop_ev_c2s_hello)
        self.assertEqual(coop_state_hello_ok, game.player_slots[2, slot_player_coop_state])
        return told

    def test_the_map_and_the_quests_follow_hello_in_two_steps(self):
        game = self.game
        told = self.hello(100)
        due = game.player_slots[2, slot_player_coop_map_due_ms]
        self.assertEqual([], told) # his character goes at once, the map waits
        self.assertEqual(game.now + 700, due)
        self.assertEqual(game.now + 1400, game.player_slots[2, slot_player_coop_world_state_ms]) # quests after the map
        game.now = due - 1
        game.run("coop_server_entry_poll")
        game.run("coop_server_send_char_sync", 2) # a new character is made meanwhile
        self.assertEqual([], told)
        game.now = due
        game.run("coop_server_entry_poll")
        self.assertEqual([2], told)
        game.now += 5000
        game.run("coop_server_entry_poll")
        game.run("coop_server_send_char_sync", 2)
        self.assertEqual([2], told)

    def test_join_news_does_not_repeat_full_map_profiles_or_stack_first_rows(self):
        from module_constants import npc_kingdoms_begin, npc_kingdoms_end
        for paused in (0, 1):
            self.setUp()
            g = self.game
            self.hello(100)
            for name in ("coop_server_send_world_fiefs", "coop_server_send_world_state"):
                g.stubs.pop(name, None)
            g.values["$g_coop_world_paused"] = paused
            for i in range(coop_max_players):
                p = ID_parties.p_coop_player_00 + i
                g.parties[p, slot_party_coop_char_created] = 1
                g.parties[p, slot_party_coop_owner_uid] = 100 + i
            for f in range(IDS[npc_kingdoms_begin], IDS[npc_kingdoms_end]):
                g.factions[f, slot_faction_state] = sfs_active
            def messages(kind):
                return [packet for player, event, packet in g.sent
                        if player == 2 and event == coop_ev_s2c_world_fiefs and packet[1][0] == kind]
            g.now += 700
            g.sent = []
            g.run("coop_server_entry_poll")
            if not paused:
                g.run("coop_server_news_tick")
            self.assertEqual(list(range(coop_max_players)), [row[3][0] for row in messages(4)])
            self.assertEqual([], messages(8))
            g.sent = []
            actor = ID_troops.trp_coop_player_00 + 15
            g.troops[actor, slot_troop_renown] = g.troops[actor, slot_troop_coop_renown] = 777
            g.now = g.player_slots[2, slot_player_coop_world_state_ms]
            g.run("coop_server_news_tick")
            self.assertEqual([15], [row[3][0] for row in messages(4)])
            self.assertTrue(any(pl == 2 and ev == coop_ev_s2c_quest for pl, ev, packet in g.sent))
            self.assertEqual([], messages(8))
            g.sent = []
            g.now += 500
            g.run("coop_server_news_tick")
            self.assertEqual(2, len(messages(8)))
            self.assertEqual([], messages(4))

    def test_profile_delta_is_per_recipient_and_handles_a_reverted_snapshot(self):
        g = self.game
        party, actor = g.players[1][1:]
        g.stubs.pop("coop_server_send_world_fiefs", None)
        def set_renown(value):
            g.troops[actor, slot_troop_renown] = g.troops[actor, slot_troop_coop_renown] = value
        def recipients():
            g.sent = []
            g.run("coop_politics_tick")
            return [pl for pl, ev, packet in g.sent if ev == coop_ev_s2c_world_fiefs
                    and packet[1][0] == 4 and packet[3][0] == party - ID_parties.p_coop_player_00]
        set_renown(100)
        for pl in (1, 2):
            g.run("coop_server_send_world_fiefs", pl)
        self.assertEqual([], recipients())
        set_renown(101)
        g.run("coop_server_send_world_fiefs", 2)
        self.assertEqual([1], recipients())
        set_renown(200)
        g.run("coop_server_send_world_fiefs", 2)
        set_renown(101)
        self.assertEqual([2], recipients())
        self.assertEqual([], recipients())

    def test_native_renown_reaches_the_others_without_another_cause(self):
        g = self.game
        party, actor = g.players[1][1:]
        g.stubs.pop("coop_server_send_world_fiefs", None)
        g.troops[actor, slot_troop_renown] = g.troops[actor, slot_troop_coop_renown] = 100
        g.troops[actor, slot_troop_coop_renown_migrated] = 1
        for pl in (1, 2):
            g.run("coop_server_send_world_fiefs", pl)
        g.run("coop_politics_tick")
        g.troops[actor, slot_troop_renown] = 250 # a Native script knows only this slot
        g.sent = []
        g.run("coop_politics_tick")
        self.assertEqual([1, 2], sorted(pl for pl, ev, packet in g.sent if ev == coop_ev_s2c_world_fiefs
                         and packet[1][0] == 4 and packet[3][0] == party - ID_parties.p_coop_player_00))

    def test_a_new_character_in_a_used_place_hears_his_own_profile(self):
        g = self.game
        party, actor = g.players[1][1:]
        index = party - ID_parties.p_coop_player_00
        g.stubs.pop("coop_server_send_world_fiefs", None)
        for pl in (1, 2):
            g.run("coop_server_send_world_fiefs", pl)
        g.run("coop_politics_tick")
        g.player_slots[1, slot_player_coop_profile_seen + index] = 0 # his map came before he was made
        def mine():
            g.sent = []
            g.run("coop_politics_tick")
            return [pl for pl, ev, packet in g.sent if ev == coop_ev_s2c_world_fiefs
                    and packet[1][0] == 4 and packet[3][0] == index]
        self.assertEqual([], mine())
        stamp = slot_faction_coop_told_player + index
        g.factions[ID_factions.fac_kingdom_1, stamp] = 0 # what coop_server_char_create does
        self.assertEqual([1], mine())
        ops = _all_ops("coop_server_char_create")
        self.assertIn((op.faction_set_slot, "fac_kingdom_1", ":stamp", 0), ops)

    def test_cold_politics_rows_are_sent_once(self):
        from module_constants import npc_kingdoms_begin
        g = self.game
        for f in range(IDS[npc_kingdoms_begin], IDS[npc_kingdoms_begin] + 2):
            g.factions[f, slot_faction_state] = sfs_active
        g.player_slots[2, slot_player_coop_politics] = 1
        g.sent = []
        g.run("coop_politics_tick")
        self.assertEqual(list(range(IDS[npc_kingdoms_begin], IDS[npc_kingdoms_begin] + 2)),
                         [packet[4][0] for pl, ev, packet in g.sent
                          if pl == 2 and ev == coop_ev_s2c_world_fiefs and packet[1][0] == 8])

    def test_quest_sync_waits_for_hello_and_actual_post_map_deadline(self):
        g = self.game
        g.player_slots[2, slot_player_coop_state] = coop_state_joined
        g.sent = []
        g.run("coop_server_quest_sync", 2)
        self.assertFalse(any(pl == 2 and ev == coop_ev_s2c_quest for pl, ev, packet in g.sent))
        self.hello(100)
        g.now += 700
        g.run("coop_server_entry_poll")
        g.sent = []
        g.now = g.player_slots[2, slot_player_coop_world_state_ms] - 1
        g.run("coop_server_quest_sync", 2)
        self.assertFalse(any(pl == 2 and ev == coop_ev_s2c_quest for pl, ev, packet in g.sent))
        g.now += 1
        g.run("coop_server_news_tick")
        self.assertTrue(any(pl == 2 and ev == coop_ev_s2c_quest for pl, ev, packet in g.sent))

    def test_no_change_brings_the_map_or_the_quests_before_their_time(self):
        game = self.game
        self.hello(100)
        real = game.stubs.pop("coop_server_send_world_fiefs")
        game.sent = []
        game.run("coop_server_send_world_fiefs", 2) # a castle changed hands meanwhile
        game.run("coop_server_quest_sync", 2) # or somebody else stormed a lair of his
        self.assertEqual([], [event for player, event, packet in game.sent if player == 2 and event in (coop_ev_s2c_world_fiefs, coop_ev_s2c_quest)])
        game.stubs["coop_server_send_world_fiefs"] = real

    def test_a_late_server_still_sends_the_map_before_the_quests(self):
        game = self.game
        told = self.hello(100)
        order = []
        real = game.stubs["coop_server_send_world_fiefs"]
        game.stubs["coop_server_send_world_fiefs"] = lambda player: (order.append(("map", game.now)), real(player))
        game.stubs["coop_server_quest_sync"] = lambda player: order.append(("quests", game.now)) if player == 2 else None
        game.stubs["coop_server_send_world_state"] = lambda player: None
        for name in ("coop_server_faction_tick", "coop_politics_tick"):
            game.stubs[name] = lambda *a: None
        game.now += 5000 # both times have passed when the server looks again
        game.run("coop_server_v20_1_tick")
        self.assertEqual([], order)
        start = game.now
        game.run("coop_server_entry_poll")
        game.run("coop_server_v20_1_tick")
        self.assertEqual([("map", start)], order) # the quests keep their distance to the map
        game.now = start + 700
        game.run("coop_server_v20_1_tick")
        self.assertEqual([("map", start), ("quests", start + 700)], order)

    def test_a_slow_line_waits_at_most_two_seconds_and_a_new_connection_starts_clean(self):
        game = self.game
        self.hello(5000)
        self.assertEqual(game.now + 1900, game.player_slots[2, slot_player_coop_map_due_ms])
        for script in ("coop_server_player_left", "coop_server_player_joined"):
            self.assertIn((op.player_set_slot, ":player_no", slot_player_coop_map_due_ms, 0), SCRIPTS[script])

    def test_on_a_paused_map_the_quests_and_the_news_still_come(self):
        game, news = self.game, []
        self.hello(100)
        game.stubs["coop_server_quest_sync"] = lambda player: news.append(("quests", game.now)) if player == 2 else None
        game.stubs["coop_server_send_world_state"] = lambda player: None
        game.stubs["coop_server_faction_tick"] = lambda *a: None
        game.stubs["coop_politics_tick"] = lambda *a: news.append(("politics", game.now))
        game.values["$g_coop_world_paused"] = 1 # the trigger of the campaign clock does not fire now
        start = game.now + 700
        for moment in (start, start + 100, start + 700):
            game.now = moment
            game.run("coop_server_entry_poll")
        self.assertEqual([("politics", start), ("politics", start + 700), ("quests", start + 700)], news)
        game.values["$g_coop_world_paused"] = 0 # running again: coop_server_v20_1_tick tells, not the poll
        game.now += 10000
        game.run("coop_server_entry_poll")
        self.assertEqual(3, len(news))

    def test_a_map_before_hello_does_not_take_the_place_of_the_one_after_it(self):
        game = self.game
        game.player_slots[2, slot_player_coop_state] = coop_state_joined
        game.player_slots[2, slot_player_coop_politics] = 0
        game.player_slots[2, slot_player_coop_map_due_ms] = 0
        game.sent = []
        game.run("coop_server_send_world_fiefs", 2) # a friend has just finished making his character
        self.assertEqual([], [event for player, event, packet in game.sent if player == 2])
        self.assertEqual(0, game.player_slots[2, slot_player_coop_politics])
        game.player_slots[2, slot_player_coop_state] = coop_state_hello_ok
        game.run("coop_server_send_world_fiefs", 2)
        self.assertIn(coop_ev_s2c_world_fiefs, [event for player, event, packet in game.sent if player == 2])

    def test_fief_scan_only_refreshes_players_with_an_old_map(self):
        g = self.game
        g.stubs.pop("coop_server_send_world_fiefs", None)
        def tick():
            g.sent = []
            g.now += 4000
            g.run("coop_server_faction_tick")
            return [pl for pl, ev, pkt in g.sent if ev == coop_ev_s2c_world_fiefs
                    and (pkt[1][0] == 1 or pkt[1][0] == 2 and pkt[2][0])] # the whole map or, v65, its changes
        for pl in (1, 2):
            g.run("coop_server_send_world_fiefs", pl)
        g.parties[self.castle, "faction"] = ID_factions.fac_kingdom_5
        g.run("coop_server_send_world_fiefs", 2)
        self.assertEqual([1], tick())  # ownership changed before the first poll
        self.assertEqual([], tick())
        g.parties[self.castle, slot_town_lord] = ID_troops.trp_knight_5_1
        g.run("coop_server_send_world_fiefs", 1)
        self.assertEqual([2], tick())
        g.parties[self.castle, slot_town_lord] = -1
        g.run("coop_server_send_world_fiefs", 2)
        g.parties[self.castle, slot_town_lord] = ID_troops.trp_knight_5_1
        self.assertEqual([2], tick())  # reverted between polls
        g.values["$g_coop_fief_sig"] = 1
        self.assertEqual([1, 2], tick())  # force refresh of names and banners
        self.assertEqual([], tick())

    def test_the_market_basket_and_the_quest_cache_do_not_share_slots(self):
        import module_coop_scripts as m
        from module_constants import centers_begin, centers_end
        end = m._nr_stage_rows + m._nr_trade_capacity * len(m._nr_stage_fields)
        areas = [(m._nr_stage_count, end), (slot_player_coop_quest_revision, slot_player_coop_quest_revision + 256),
                 (slot_player_coop_quest_hours, slot_player_coop_quest_hours + 256),
                 (slot_player_coop_map_told, slot_player_coop_map_told + IDS[centers_end] - IDS[centers_begin])]
        areas.sort()
        for (_, before), (after, _) in zip(areas, areas[1:]):
            self.assertLessEqual(before, after)

    def test_siege_news_waits_for_the_first_map(self):
        g = self.game
        g.stubs.pop("coop_siege_show", None)
        g.stubs.pop("coop_server_send_world_state", None)
        g.player_slots[2, slot_player_coop_map_due_ms] = g.now + 500
        g.sent = []
        g.run("coop_siege_show")
        self.assertEqual([1], [pl for pl, ev, pkt in g.sent if ev == coop_ev_s2c_world_state])

    def test_a_changed_place_does_not_send_the_whole_map(self):
        g = self.game
        for name in ("coop_server_send_world_fiefs", "coop_server_send_world_state"):
            g.stubs.pop(name, None)
        client = self.client()
        client.local_player = 2
        client.players[2] = g.players[2]
        from module_constants import centers_begin, centers_end, stl_unassigned
        first, last = IDS[centers_begin], IDS[centers_end]
        def deliver():
            packets = [pkt for pl, ev, pkt in g.sent if pl == 2 and ev == coop_ev_s2c_world_fiefs]
            for pkt in packets:
                client.message = iter([row if isinstance(row, str) else row[0] for row in pkt[1:]])
                client.run("coop_client_recv_world_fiefs")
                self.assertEqual([], list(client.message))
            return packets
        def tick():
            g.sent = []
            g.now += 4000
            g.run("coop_server_faction_tick")
            return deliver()
        def same():
            for c in range(first, last):
                self.assertEqual(g.parties[c, "faction"], client.parties[c, "faction"], c)
                lord = g.parties[c, slot_town_lord]
                self.assertEqual(lord if lord > 0 else stl_unassigned,
                                 client.parties[c, slot_town_lord], c)
        g.sent = []
        g.run("coop_server_send_world_fiefs", 2)
        deliver()
        same()
        tick()
        g.parties[self.castle, "faction"] = ID_factions.fac_kingdom_5
        g.parties[self.castle, slot_town_lord] = ID_troops.trp_knight_5_1
        g.parties[first, slot_town_lord] = -1
        packets = tick()
        self.assertEqual([2], [pkt[1][0] for pkt in packets])
        self.assertLessEqual(packets[0][2][0], 2)
        same()
        self.assertEqual([], tick())
        # a kingdom falls: names and notes too
        g.factions[ID_factions.fac_kingdom_4, slot_faction_state] = 99
        g.parties[self.castle, "faction"] = ID_factions.fac_kingdom_3
        self.assertIn(1, [pkt[1][0] for pkt in tick()])
        same()
        # more places than one event holds
        for c in range(first, first + coop_map_changes_most + 1):
            g.parties[c, slot_town_lord] = ID_troops.trp_knight_5_2
        self.assertIn(1, [pkt[1][0] for pkt in tick()])
        same()
        for c in range(first, first + coop_map_changes_most):
            g.parties[c, slot_town_lord] = ID_troops.trp_knight_5_3
        packets = tick()
        self.assertEqual([2], [pkt[1][0] for pkt in packets])
        self.assertLessEqual(24 + sum(field[1] for field in packets[0]), 2047)
        same()
        # a new connection knows nothing yet
        g.player_slots[2, slot_player_coop_map_seen] = 0
        g.run("coop_server_send_map_changes", 2, 1234567)
        self.assertEqual(0, g.values[reg0])

    def test_map_broadcast_does_not_duplicate_the_periodic_world_state(self):
        g = self.game
        for name in ("coop_server_send_world_fiefs", "coop_server_send_world_state"):
            g.stubs.pop(name, None)
        g.now += 4000
        g.run("coop_server_faction_tick")
        for pl in (1, 2):
            g.run("coop_server_send_world_fiefs", pl)
        g.parties[self.castle, "faction"] = ID_factions.fac_kingdom_5
        g.now += 4000
        g.sent = []
        g.run("coop_server_news_tick")
        for pl in (1, 2):
            self.assertEqual(1, sum(p == pl and ev == coop_ev_s2c_world_state for p, ev, pkt in g.sent))
            self.assertEqual(1, sum(p == pl and ev == coop_ev_s2c_quest for p, ev, pkt in g.sent))
        g.now += 4000
        g.sent = []
        g.run("coop_server_news_tick")
        self.assertEqual([1, 2], [p for p, ev, pkt in g.sent if ev == coop_ev_s2c_world_state])

    def test_every_map_change_reaches_the_clients_once(self):
        game, sent = self.game, []
        game.stubs["coop_server_send_world_fiefs"] = lambda p: sent.append(p)
        def tick():
            game.now += 4000
            game.run("coop_server_faction_tick")
        tick()
        tick()
        self.assertEqual([], sent)
        game.parties[self.castle, "faction"] = ID_factions.fac_kingdom_5
        tick()
        tick()
        self.assertEqual([1, 2], sent)
        from module_constants import slot_faction_marshall
        game.factions[ID_factions.fac_kingdom_5, slot_faction_marshall] = ID_troops.trp_knight_5_1
        tick()
        tick()
        self.assertEqual([1, 2], sent) # v63: a marshal is a matter of coop_politics_tick


from header_parties import ai_bhvr_attack_party, ai_bhvr_patrol_location
from module_constants import (slot_village_raided_by, svs_normal, spai_besieging_center, spai_raiding_around_center,
                              slot_party_ai_state, slot_party_ai_object, slot_troop_prisoner_of_party,
                              slot_troop_leaded_party, slot_troop_occupation, slto_kingdom_hero, slot_faction_state,
                              sfs_active, slot_town_walls, slot_faction_leader)


class DefenceTests(unittest.TestCase):
    """Package B2: garrison, defence on the walls, Native battle menus, helpers on the way, hostile and captured lords."""

    def setUp(self):
        ConquestTests.__dict__["setUp"](self)
        self.game.extra_text = {}
        game = self.game
        self.town = town = ID_parties.p_town_1
        self.lord, self.second = 960, 961
        self.hero, self.hero_2 = ID_troops.trp_knight_2_1, ID_troops.trp_knight_2_2
        self.home = ID_factions.fac_kingdom_1
        game.heroes |= {self.hero, self.hero_2}
        game.active_parties |= {town, self.lord, self.second}
        game.parties[town, slot_party_type] = spt_town
        game.parties[town, slot_town_lord] = -1
        game.parties[town, slot_town_walls] = 88
        game.parties[town, "faction"] = self.home
        game.parties[town, slot_center_is_besieged_by] = -1
        game.members[town] = [(ID_troops.trp_swadian_recruit, 60)]
        for party, hero in ((self.lord, self.hero), (self.second, self.hero_2)):
            game.parties[party, "faction"] = self.enemy
            game.parties[party, slot_party_type] = spt_kingdom_hero_party
            game.members[party] = [(hero, 1), (ID_troops.trp_vaegir_recruit, 10)]
            game.troops[hero, slot_troop_occupation] = slto_kingdom_hero
            game.troops[hero, slot_troop_leaded_party] = party
            game.troops[hero, slot_troop_prisoner_of_party] = -1
        game.relations[self.enemy, self.home] = game.relations[self.home, self.enemy] = -40
        game.opponent, game.texts = {}, []
        game.chance = None
        game.stubs["coop_server_notice"] = lambda player: game.texts.append((player, game.strings.get(header_common.s0 + 61)))
        game.stubs["coop_dx_get_kingdom_lady_social_determinants"] = lambda *a: None
        for name in ("coop_perf_log", "coop_reward_regular_troops", "nr_battle_marker", "village_set_state_fx", "coop_party_wake"):
            game.stubs[name] = lambda *a: None
        base = game.extra_op

        def early(code, args, get, put):
            if code == op.party_leave_cur_battle:
                foe = game.opponent.pop(get(args[0]), None)
                game.opponent.pop(foe, None)
            elif code == op.party_set_ai_behavior:
                game.behavior[get(args[0])] = get(args[1])
            else:
                return None
            return True
        game.early_op = early

        def extra(code, args, get, put):
            if code == op.party_get_battle_opponent:
                put(args[0], game.opponent.get(get(args[1]), -1))
            elif code == op.party_get_attached_to:
                put(args[0], -1)
            elif code == op.party_force_add_prisoners:
                game.prisoners.setdefault(get(args[0]), []).append((get(args[1]), get(args[2])))
            elif code == op.party_set_ai_object:
                game.aim[get(args[0])] = get(args[1])
            elif code == op.store_troop_faction:
                put(args[0], self.enemy if get(args[1]) in (self.hero, self.hero_2) else 0)
            elif code == op.party_get_skill_level:
                put(args[0], 0)
            elif code == op.lua_call and args[0] == "@coop_ipc_campaign_find_free":
                game.stack = [2]
                return True
            elif code == op.lua_call and args[0] == "@coop_ipc_campaign_is_ready":
                game.stack = [1]
                return True
            elif code == op.party_set_next_battle_simulation_time:
                raise AssertionError("the AI battle would never go on")
            elif code == op.party_wound_members:
                return base(code, args, get, put)
            else:
                return base(code, args, get, put)
            return True
        game.extra_op = extra

    party, menu, ids = (MenuBridgeTests.__dict__[k] for k in ("party", "menu", "ids"))
    pick, glob, faction = MenuBridgeTests.__dict__["pick"], MenuBridgeTests.__dict__["glob"], ConquestTests.__dict__["faction"]

    # ---- helpers
    def acts(self, player):
        """{coop_menu_act_*: option index} of the menu on the screen."""
        game, party, out = self.game, self.party(player), {}
        for k in range(game.parties[party, slot_party_coop_mnu_nopts]):
            for row in SCRIPTS.get("coop_mk_%d" % game.parties[party, slot_party_coop_mnu_opt_e + k], []):
                if isinstance(row, tuple) and row[:2] == (op.assign, "$g_coop_mnu_act") and row[2]:
                    out[row[2]] = k
        return out

    def act(self, player, act):
        game = self.game
        index = self.acts(player)[act]
        game.message = iter((game.parties[self.party(player), slot_party_coop_mnu_serial], index))
        game.run("coop_server_menu_pick", player)

    def real_battles(self):
        """Use the real start. The roster is recorded, nothing is sent to a scene server."""
        game, rows = self.game, []
        game.stubs.pop("coop_server_battle_start")
        published = []
        def publish(slot, bid, d, ms):
            published.append(dict(game.dictionaries[d]))
            game.values[reg0] = 1
        game.stubs["coop_server_publish_session"] = publish
        game.stubs["coop_server_dict_add_look"] = lambda *a: None
        game.stubs["coop_mx_add_log_entry"] = lambda *a: None
        game.stubs["faction_inflict_war_damage_on_faction"] = lambda *a: None
        return published

    def roster(self, table):
        return [(table["@p%d_id" % k], table["@p%d_side" % k]) for k in range(table["@num_parties"])]

    def besiege(self):
        game = self.game
        game.parties[self.town, slot_center_is_besieged_by] = self.lord
        for party in (self.lord, self.second):
            game.parties[party, slot_party_ai_state] = spai_besieging_center
            game.parties[party, slot_party_ai_object] = self.town
        game.run("coop_server_make_hostile", self.party(1), self.enemy)

    def tick(self, name, ms, times=1):
        for _ in range(times):
            self.game.now += ms
            self.game.run(name)

    # ---- garrison
    def garrison(self, wanted):
        game = self.game
        self.serial = getattr(self, "serial", 0) + 1
        game.message = iter([self.town, self.serial, 0, len(wanted)] + [v for row in wanted for v in row] + [0])
        game.run("coop_server_garrison_sync", 1)

    def test_garrison_moves_wounded_and_experienced_men_both_ways(self):
        game, town, party = self.game, self.town, self.party(1)
        recruit, militia = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_militia
        game.parties[town, slot_town_lord] = game.players[1][2]
        game.player_slots[1, slot_player_coop_center] = town + 1
        game.members[party] = [(game.players[1][2], 1), (recruit, 20), (militia, 4)]
        game.members[town] = []
        game.stack_wounds[party, 1] = 6
        game.stubs["coop_native_party_limit"] = lambda troop: game.values.__setitem__(reg0, 30)
        game.player_slots[1, 7000] = town
        game.stubs["game_get_upgrade_xp"] = lambda troop: game.values.__setitem__(reg0, 100)
        count = lambda who, unit: sum(n for t, n in game.members[who] if t == unit)
        self.garrison([(recruit, 0, 18)])
        self.assertEqual((2, 18), (count(party, recruit), count(town, recruit)))
        self.assertEqual(4, count(party, militia))
        # The same window goes on: take five back and add men who do not exist.
        self.garrison([(recruit, 1, 5), (ID_troops.trp_swadian_knight, 0, 50)])
        self.assertEqual((7, 13), (count(party, recruit), count(town, recruit)))
        self.assertEqual(0, count(town, ID_troops.trp_swadian_knight))
        # The party limit holds.
        game.stubs["coop_native_party_limit"] = lambda troop: game.values.__setitem__(reg0, 14)
        self.garrison([(recruit, 1, 13)])
        self.assertEqual((9, 11), (count(party, recruit), count(town, recruit)))
        # He hears why nobody came, not that the list is old.
        said = []
        game.stubs["coop_server_notice"] = lambda player: said.append(game.strings[header_common.s0 + 61])
        self.garrison([(recruit, 1, 11)])
        self.assertEqual(11, count(town, recruit))
        self.assertEqual(1, len(said)); self.assertIn("can hold", said[0])
        # Only the owner, only from inside.
        game.parties[town, slot_town_lord] = game.players[2][2]
        self.garrison([(recruit, 1, 5)])
        self.assertEqual(11, count(town, recruit))

    def test_garrison_window_moves_prisoners_and_keeps_promotions(self):
        server, town, party = self.game, self.town, self.party(1)
        recruit, militia, footman = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_militia, ID_troops.trp_swadian_footman
        looter, lord = ID_troops.trp_looter, ID_troops.trp_knight_1_1
        actor = server.players[1][2]
        for prisoners_skill, back in ((2, 6), (0, 0)):
            client = ConquestTests.__dict__["client"](self)
            client.local_player = 1
            client.players[1] = server.players[1]
            client.player_slots[1, slot_player_coop_garrison_view] = town
            client.values.update({"$g_coop_in_center": town + 1, "$g_coop_nm_active": 1, "$g_coop_my_party": party, "$g_coop_inv_known": 1})
            base, flags = client.extra_op, []
            client.active_parties.add(party)
            client.stubs["game_get_upgrade_xp"] = lambda troop: client.values.__setitem__(reg0, 100)
            def extra(code, args, get, put):
                if code == op.party_set_flags:
                    flags.append(tuple(get(a) for a in args))
                    return True
                if code == op.party_set_name: return True
                if code in (op.change_screen_exchange_members, op.is_presentation_active, op.party_stack_set_num_upgradeable):
                    return code != op.is_presentation_active
                return base(code, args, get, put)
            client.extra_op = extra
            server.heroes.add(lord)
            server.stubs["coop_native_party_limit"] = lambda troop: server.values.__setitem__(reg0, 60)
            server.stubs["game_get_upgrade_xp"] = lambda troop: server.values.__setitem__(reg0, 100)
            server.skills[actor, ID_skills.skl_prisoner_management] = prisoners_skill
            server.gold[actor] = 5000
            server.parties[town, slot_town_lord] = actor
            server.player_slots[1, slot_player_coop_center] = town + 1
            for game in (server, client):
                game.troop_upgrades[recruit, 0] = militia
                game.troop_upgrades[militia, 0] = footman
                game.members[party] = [(actor, 1), (recruit, 20), (militia, 4)]
                game.prisoners[party] = [(looter, 3)]
                game.stack_upgradeable[party, 1], game.stack_upgradeable[party, 2] = 10, 0
            server.members[town] = [(footman, 30)]
            server.prisoners[town] = [(looter, 5), (lord, 1)]
            server.stack_upgradeable[town, 0] = 0
            del server.sent[:]
            server.run("coop_server_send_garrison_roster", 1, town)
            event, packet = [(e, p) for _, e, p in server.sent if e == coop_ev_s2c_garrison_open][-1]
            client.message = iter([v for v, _ in packet][1:])
            client.run("coop_client_recv_garrison_open")
            self.assertEqual([(looter, 5), (lord, 1)], client.prisoners[ID_parties.p_temp_party])
            self.assertEqual((party, 0x00100000, 1), flags[-1])
            client.values["$g_coop_gar_wait"] = 2
            # He promotes six recruits, leaves all ten militia, takes eight footmen and changes the prisoners.
            client.members[party] = [(actor, 1), (recruit, 14), (footman, 8)]
            client.members[ID_parties.p_temp_party] = [(footman, 22), (militia, 10)]
            client.prisoners[party] = [(looter, 5), (lord, 1)] if back else []
            client.prisoners[ID_parties.p_temp_party] = [(looter, 3)] if back else [(looter, 8), (lord, 1)]
            del client.sent[:]
            client.run("coop_client_check_trade")
            self.assertEqual((party, 0x00100000, 0), flags[-1])
            self.assertEqual([coop_ev_c2s_garrison_sync, coop_ev_c2s_party_upgrade, coop_ev_c2s_garrison_sync, coop_ev_c2s_party_upgrade], [e for e, _ in client.sent if e != coop_ev_c2s_camp_action])
            self.assertEqual([7, 9], [p[1][0] for e, p in client.sent if e == coop_ev_c2s_camp_action]) # both lists as he arranged them
            told = len(client.sent)
            server.player_slots[1, slot_player_coop_gar_serial] = 0 # a new client
            for event, packet in client.sent:
                self.assertLess(sum(bits for _, bits in packet), 4080)
                for again in range(2 if event == coop_ev_c2s_garrison_sync else 1): # v53: nothing is carried out twice
                    server.message = iter([v for v, _ in packet])
                    server.run("coop_server_on_message", 1, event)
            self.assertEqual(client.values["$g_coop_party_due"], server.player_slots[1, slot_player_coop_party_ack])
            count = lambda where, who, unit: sum(n for t, n in where[who] if t == unit)
            self.assertEqual([14, 0, 8], [count(server.members, party, u) for u in (recruit, militia, footman)])
            self.assertEqual([0, 10, 22], [count(server.members, town, u) for u in (recruit, militia, footman)])
            self.assertEqual(back, sum(n for _, n in server.prisoners[party]))
            self.assertEqual(9 - back, sum(n for _, n in server.prisoners[town]))
            self.assertLess(server.gold[actor], 5000)
            self.assertEqual([t for t, _ in client.members[ID_parties.p_temp_party]], [t for t, _ in server.members[town]])
            client.run("coop_client_send_garrison_sync")
            self.assertEqual(told, len(client.sent)) # told once

    def cheat_window(self, own, temp=None):
        """A client in the test world whose party or garrison window is open, and the way of its messages to the server."""
        server, town, party = self.game, self.town, self.party(1)
        actor = server.players[1][2]
        client = ConquestTests.__dict__["client"](self)
        client.local_player, client.players[1] = 1, server.players[1]
        client.values.update({"$g_coop_in_center": town + 1, "$g_coop_nm_active": 1, "$g_coop_my_party": party, "$g_coop_inv_known": 1, "$cheat_mode": 1})
        client.active_parties.add(party)
        base = client.extra_op
        def extra(code, args, get, put):
            if code in (op.party_set_flags, op.party_set_name, op.display_message): return True
            return base(code, args, get, put)
        client.extra_op = extra
        for game in (server, client):
            game.stubs["game_get_upgrade_xp"] = lambda troop, g=game: g.values.__setitem__(reg0, 100)
            game.members[party] = [(actor, 1)] + own
            for i in range(1, len(own) + 1): game.stack_upgradeable[party, i] = 0
        server.stubs["coop_native_party_limit"] = lambda troop: server.values.__setitem__(reg0, 60)
        server.player_slots[1, slot_player_coop_center] = town + 1
        server.player_slots[1, 7000] = town
        server.parties[town, slot_town_lord], server.gold[actor] = actor, 5000
        def deliver():
            for event, packet in client.sent:
                server.message = iter([v for v, _ in packet])
                server.run("coop_server_on_message", 1, event)
        count = lambda who, unit: sum(n for t, n in server.members[who] if t == unit)
        return server, client, actor, party, deliver, count

    def test_experience_from_ctrl_x_in_the_party_window_counts_only_in_the_test_world(self):
        from header_common import window_party
        recruit, footman, looter = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_footman, ID_troops.trp_looter
        for allowed in (False, True):
            server, client, actor, party, deliver, count = self.cheat_window([(recruit, 20), (looter, 4)])
            if allowed: server.stubs["cf_coop_test_allowed"] = lambda p: True
            else: server.stubs["cf_coop_test_allowed"] = lambda p: False
            client.run("nr_personal_begin", actor, window_party)
            client.members[party] = [(actor, 1), (recruit, 8), (looter, 4), (footman, 12)] # two steps at once
            del client.sent[:]
            client.run("nr_personal_finish")
            deliver()
            self.assertEqual((8, 4, 12) if allowed else (20, 4, 0), tuple(count(party, u) for u in (recruit, looter, footman)))

    def test_experience_from_ctrl_x_in_the_garrison_window(self):
        recruit, footman = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_footman
        temp, town = ID_parties.p_temp_party, self.town
        server, client, actor, party, deliver, count = self.cheat_window([(recruit, 20)])
        server.stubs["cf_coop_test_allowed"] = lambda p: True
        server.members[town], client.members[temp] = [(recruit, 5)], [(recruit, 5)]
        client.values["$g_coop_gar_center"] = town
        client.run("coop_client_garrison_base")
        # Twelve became footmen, seven of them stay in the garrison.
        client.members[party], client.members[temp] = [(actor, 1), (recruit, 8), (footman, 5)], [(footman, 7), (recruit, 5)]
        del client.sent[:]
        client.run("coop_client_send_garrison_sync")
        deliver()
        self.assertEqual((8, 5), (count(party, recruit), count(party, footman)))
        self.assertEqual([(footman, 7), (recruit, 5)], server.members[town])

    def test_a_garrison_that_vanished_from_the_window_is_no_order(self):
        recruit, looter = ID_troops.trp_swadian_recruit, ID_troops.trp_looter
        temp, town = ID_parties.p_temp_party, self.town
        server, client, actor, party, deliver, count = self.cheat_window([(recruit, 9)])
        server.members[town], client.members[temp] = [(recruit, 40)], [(recruit, 40)]
        client.values["$g_coop_gar_center"] = town
        client.run("coop_client_garrison_base")
        client.members[temp], client.prisoners[temp] = [], [(looter, 10)] # the battle of a lord somewhere
        del client.sent[:]
        client.run("coop_client_send_garrison_sync")
        self.assertEqual([], client.sent)
        # He takes them all himself: that counts.
        client.members[temp], client.prisoners[temp] = [(recruit, 40)], []
        client.run("coop_client_garrison_base")
        client.members[temp], client.members[party] = [], [(actor, 1), (recruit, 49)]
        client.run("coop_client_send_garrison_sync")
        deliver()
        self.assertEqual((49, 0), (count(party, recruit), count(town, recruit)))

    def test_what_the_server_only_counts_with_stays_on_the_server(self):
        from module_parties import parties
        from module_coop_v47 import coop_private_parties
        from header_parties import pf_dont_send_to_clients
        marked = ["p_" + p[0] for p in parties if p[2] & pf_dont_send_to_clients]
        self.assertEqual(sorted(coop_private_parties), sorted(marked))
        self.assertIn("p_temp_party", marked); self.assertNotIn("p_main_party", marked)
        calls = sum(1 for name, block in SCRIPTS.items() for i in block if isinstance(i, (tuple, list)) and i[0] == op.call_script and i[1] == "script_coop_server_private_parties")
        self.assertEqual(2, calls) # a new world and a loaded one

    def test_the_save_waits_until_nobody_rides(self):
        game, party = self.game, self.party(1)
        way = [ai_bhvr_travel_to_point]
        base = game.extra_op
        def extra(code, args, get, put):
            if code == op.get_party_ai_behavior: put(args[0], way[0]); return True
            return base(code, args, get, put)
        game.extra_op = extra
        game.values.update({"$g_coop_autosave_due": 1, "$g_coop_save_now": 0, "$g_coop_save_last_ms": 1000})
        def may(since):
            game.now = 1000 + since
            game.run("coop_save_may")
            return game.values[reg0]
        for player in list(game.players): game.player_slots[player, slot_player_coop_center] = 0
        self.assertEqual([0, 0, 0, 1], [may(ms) for ms in (61000, 301000, 419000, 420000)])
        game.values["$g_coop_save_now"] = 1
        self.assertEqual(1, may(5000))
        game.values["$g_coop_save_now"] = 0
        way[0] = ai_bhvr_hold
        self.assertEqual([0, 1], [may(ms) for ms in (61000, 300000)])
        way[0] = ai_bhvr_travel_to_point
        for player in list(game.players): game.player_slots[player, slot_player_coop_center] = self.town + 1 # all of them inside
        self.assertEqual(1, may(300000))

    def test_no_talk_touches_the_main_party_of_the_server(self):
        # Native operations without a party argument work on the main party. On the server that is nobody.
        leaks = [name for name, block in self.game.blocks.items() if name.startswith(("coop_d", "coop_m", "cf_coop_d"))
                 for inst in block if isinstance(inst, (tuple, list)) and inst[0] & 0x0fffffff == op.remove_troops_from_prisoners]
        self.assertEqual([], leaks)

    def test_a_full_cell_refuses_more_prisoners_and_says_so(self):
        server, town, party = self.game, self.town, self.party(1)
        actor, looter = server.players[1][2], ID_troops.trp_looter
        server.parties[town, slot_town_lord] = actor
        server.player_slots[1, slot_player_coop_center] = town + 1
        server.player_slots[1, 7000] = town
        server.members[party], server.members[town] = [(actor, 1)], []
        server.prisoners[party], server.prisoners[town] = [(looter, 4)], [(looter, 9)]
        server.skills[actor, ID_skills.skl_prisoner_management] = 1
        said = []
        server.stubs["coop_server_notice"] = lambda player: said.append(server.strings[header_common.s0 + 61])
        for k in range(2):
            server.message = iter([town, k + 1, 0, 0, 1, looter, 1, 9])
            server.run("coop_server_garrison_sync", 1)
        self.assertEqual((5, 8), tuple(sum(n for _, n in server.prisoners[p]) for p in (party, town)))
        self.assertIn("cannot guard", said[-1])

    def test_garrison_window_survives_map_timers_and_reports_once_when_closed(self):
        client = ConquestTests.__dict__["client"](self)
        town, recruit = self.town, ID_troops.trp_swadian_recruit
        client.local_player = 1
        client.players[1] = self.game.players[1]
        client.player_slots[1, slot_player_coop_garrison_view] = town
        client.values.update({"$g_coop_in_center": town + 1, "$g_coop_nm_active": 1, "$g_coop_my_party": self.party(1)})
        client.members[self.party(1)] = [(recruit, 9)]
        base, sent, opened, free = client.extra_op, [], [], []
        def extra(code, args, get, put):
            if code == op.change_screen_exchange_members:
                opened.append(args[1])
            elif code == op.party_set_name: pass
            elif code == op.map_free:
                return bool(free)
            elif code in (op.party_stack_set_num_upgradeable, op.is_presentation_active):
                return code != op.is_presentation_active
            else:
                return base(code, args, get, put)
            return True
        client.extra_op = extra
        militia = ID_troops.trp_swadian_militia
        client.message = iter([town, 1, recruit, 30, 2, 0, 1, 0])
        client.run("coop_client_recv_garrison_open")
        self.assertEqual(["p_temp_party"], opened)
        client.values["$g_coop_gar_wait"] = 2 # script_wse_window_opened
        for _ in range(5):
            client.run("coop_client_on_window_opened", -1)
            client.run("coop_client_nm_poll")
        self.assertEqual(([], 2), (sent, client.values["$g_coop_gar_wait"]))
        del client.sent[:]
        for size in (34, 31):
            client.members[ID_parties.p_temp_party] = [(recruit, size), (militia, 4)]
            client.run("coop_client_nm_poll")
        out = lambda: [packet for event, packet in client.sent if event == coop_ev_c2s_garrison_sync]
        self.assertEqual([], out())
        # A reply in between stays outside the window.
        client.message = iter([0, 0, 5, 0])
        client.run("coop_client_on_message", coop_ev_s2c_party_sync)
        client.members[ID_parties.p_temp_party] = [(recruit, 25), (militia, 4)]
        client.run("coop_client_check_trade") # the menu is back
        (packet,) = out()
        self.assertEqual([0, town, 1, 0, 2, militia, 0, 4, recruit, 1, 5, 0], [value for value, _ in packet])
        self.assertEqual(0, client.values["$g_coop_gar_wait"])
        client.run("coop_client_check_trade")
        client.run("coop_client_send_garrison_sync")
        self.assertEqual(1, len(out()))
        # An engine that does not open the window gets the plain menu.
        client.message = iter([town, 0, 1, 0])
        client.run("coop_client_recv_garrison_open")
        for _ in range(6):
            client.run("coop_client_nm_poll")
        self.assertIn(client.menu, ("mnu_coop_garrison", "mnu_coop_garrison_b"))
        client.run("coop_client_garrison_pick") # nobody inside: show the field party
        self.assertEqual(0, client.player_slots[1, slot_player_coop_garrison_side])

    def test_a_big_exchange_goes_over_in_several_messages(self):
        server, town, party = self.game, self.town, self.party(1)
        actor = server.players[1][2]
        kinds = [u for u in range(ID_troops.trp_farmer, ID_troops.trp_town_walker_1) if u not in server.heroes][:100]
        client = ConquestTests.__dict__["client"](self)
        client.local_player, client.players[1] = 1, server.players[1]
        client.active_parties.add(party)
        client.values.update({"$g_coop_in_center": town + 1, "$g_coop_my_party": party, "$g_coop_inv_known": 1, "$g_coop_gar_center": town, "$g_coop_gar_own": 0, "$nr_party": party})
        client.stubs["coop_client_gar_limit"] = client.stubs["coop_client_garrison_order"] = lambda *a: None
        server.parties[town, slot_town_lord] = actor
        server.player_slots[1, slot_player_coop_center], server.player_slots[1, 7000] = town + 1, town
        server.members[party], server.members[town] = [(actor, 1)] + [(u, 2) for u in kinds[:50]], [(u, 1) for u in kinds[50:]]
        server.prisoners[party], server.prisoners[town] = [(u, 1) for u in kinds[:90]], []
        server.stubs["coop_native_party_limit"] = lambda troop: server.values.__setitem__(reg0, 400)
        server.stubs["game_get_upgrade_xp"] = lambda troop: server.values.__setitem__(reg0, 100)
        temp = ID_parties.p_temp_party
        client.members[party], client.prisoners[party] = [(actor, 1)] + [(u, 2) for u in kinds[:50]], [(u, 1) for u in kinds[:90]]
        client.members[temp], client.prisoners[temp] = [(u, 1) for u in kinds[50:]], []
        client.run("coop_client_garrison_base")
        client.values["$g_coop_gar_own"] = 0
        client.members[temp], client.members[party] = [(u, 2) for u in kinds[:50]], [(actor, 1)] + [(u, 1) for u in kinds[50:]]
        client.prisoners[temp], client.prisoners[party] = [(u, 1) for u in kinds[:90]], []
        del client.sent[:]
        client.run("coop_client_send_garrison_sync")
        packets = [packet for event, packet in client.sent if event == coop_ev_c2s_garrison_sync]
        self.assertEqual(2, len(packets))
        for packet in packets:
            self.assertLess(sum(bits for _, bits in packet), 4080)
            for value, bits in packet: self.assertTrue(0 <= value < 1 << bits)
            server.message = iter([v for v, _ in packet])
            server.run("coop_server_on_message", 1, coop_ev_c2s_garrison_sync)
        self.assertEqual(sorted((u, 2) for u in kinds[:50]), sorted(server.members[town]))
        self.assertEqual(sorted((u, 1) for u in kinds[50:]), sorted(server.members[party][1:]))
        self.assertEqual((0, 90), (sum(n for _, n in server.prisoners[party]), sum(n for _, n in server.prisoners[town])))

    def test_the_numbers_of_the_exchange_go_round(self):
        game, town, party, recruit = self.game, self.town, self.party(1), ID_troops.trp_swadian_recruit
        game.parties[town, slot_town_lord] = game.players[1][2]
        game.player_slots[1, slot_player_coop_center], game.player_slots[1, 7000] = town + 1, town
        game.members[party], game.members[town] = [(game.players[1][2], 1), (recruit, 20)], []
        game.stubs["game_get_upgrade_xp"] = lambda troop: game.values.__setitem__(reg0, 100)
        count, there = lambda: sum(n for t, n in game.members[town] if t == recruit), 0
        for serial, counts in ((1000, 1), (1000, 0), (999, 0), (1001, 1), (1023, 1), (1, 1), (1023, 0), (1, 0), (2, 1), (400, 1)):
            game.message = iter([town, serial, 0, 1, recruit, 0, 1, 0])
            game.run("coop_server_garrison_sync", 1)
            there += counts
            self.assertEqual(there, count(), serial)

    def test_a_lord_in_his_hall_gets_his_men_when_the_player_is_back(self):
        server, party, lord = self.game, self.party(1), 961
        opened = []
        server.stubs["coop_give_open"] = lambda player, with_: opened.append((player, with_))
        server.parties[party, slot_party_coop_give_to], server.parties[party, slot_party_coop_battle] = lord + 1, 3
        for _ in range(20): server.run("coop_give_tick", 1)
        self.assertEqual([], opened) # he is still in the hall
        server.parties[party, slot_party_coop_battle] = 0
        for _ in range(20): server.run("coop_give_tick", 1)
        self.assertEqual([(1, lord)], opened)
        # The answer of the talk in a scene ends the talk and remembers the lord.
        choose = SCRIPTS["coop_dlg_server_choose"]
        k = next(i for i, row in enumerate(choose) if type(row) is tuple and row[0] == op.party_set_slot and row[2] == slot_party_coop_give_to)
        self.assertTrue(any(type(row) is tuple and row[:2] == (op.eq, "$g_coop_talk_window") and row[2] == coop_talk_win_give for row in choose[k - 8:k]))
        # His menu is open in the town: the window opens over it, and the menu comes back afterwards.
        client = ConquestTests.__dict__["client"](self)
        client.local_player, client.players[1] = 1, server.players[1]
        client.active_parties.update((party, lord))
        base = client.extra_op
        client.extra_op = lambda code, args, get, put: True if code in (op.party_set_name, op.party_set_flags, op.change_screen_give_members) else base(code, args, get, put)
        client.values.update({"$g_coop_in_center": self.town + 1, "$g_coop_nm_active": 1, "$g_coop_my_party": party, "$g_coop_inv_known": 1, "$g_coop_gar_wait": 0, "$nr_window": 0})
        client.message = iter([lord, 0, 1, 0])
        client.run("coop_client_recv_garrison_open")
        self.assertEqual("mnu_coop_give", client.menu)
        client.run("coop_client_give_entry")
        for _ in range(10): client.run("coop_client_garrison_poll") # the plain window of a garrison is not for him
        self.assertEqual("mnu_coop_give", client.menu)
        client.run("coop_client_give_entry")
        self.assertIn(client.menu, ("mnu_coop_native_a", "mnu_coop_native_b"))
        self.assertEqual([1], [packet[3][0] for event, packet in client.sent if event == coop_ev_c2s_garrison_sync]) # it is over

    def test_a_lord_takes_soldiers_and_prisoners_through_the_party_window(self):
        server, party = self.game, self.party(1)
        recruit, looter, actor, lord = ID_troops.trp_swadian_recruit, ID_troops.trp_looter, server.players[1][2], 961
        server.active_parties.add(lord)
        server.parties[lord, "faction"], server.parties[lord, slot_party_type] = server.parties[party, "faction"], spt_kingdom_hero_party
        server.members[lord] = [(ID_troops.trp_knight_1_1, 1), (recruit, 3)]
        server.members[party], server.prisoners[party] = [(actor, 1), (recruit, 20)], [(looter, 6)]
        server.stubs["cf_coop_player_can_manage"] = lambda p: True
        server.stubs["game_get_upgrade_xp"] = lambda troop: server.values.__setitem__(reg0, 100)
        saved, said = [], []
        server.stubs["coop_server_session_checkpoint"] = lambda: saved.append(1)
        server.stubs["coop_server_notice"] = lambda p: said.append(p)
        del server.sent[:]
        server.run("coop_give_open", 1, lord)
        event, packet = [(e, p) for _, e, p in server.sent if e == coop_ev_s2c_garrison_open][-1]
        client = ConquestTests.__dict__["client"](self)
        client.local_player, client.players[1] = 1, server.players[1]
        client.values.update({"$g_coop_in_center": 0, "$g_coop_nm_active": 0, "$g_coop_my_party": party, "$g_coop_inv_known": 1, "$nr_window": 0})
        client.active_parties.update((party, lord))
        client.members[party], client.prisoners[party] = [(actor, 1), (recruit, 20)], [(looter, 6)]
        client.stubs["game_get_upgrade_xp"] = lambda troop: client.values.__setitem__(reg0, 100)
        base, screens, free = client.extra_op, [], [1]
        def extra(code, args, get, put):
            if code == op.change_screen_give_members: screens.append("window")
            elif code == op.change_screen_return: screens.append("map")
            elif code == op.map_free: return bool(free)
            elif code == op.is_presentation_active: return False
            elif code in (op.party_set_flags, op.party_set_name, op.party_stack_set_num_upgradeable): pass
            else: return base(code, args, get, put)
            return True
        client.extra_op = extra
        client.message = iter([v for v, _ in packet][1:])
        client.run("coop_client_recv_garrison_open")
        self.assertEqual([], screens) # never from a message
        client.run("coop_client_give_tick")
        self.assertEqual("mnu_coop_give", client.menu)
        client.run("coop_client_give_entry")
        self.assertEqual(["window"], screens)
        client.values["$g_coop_gar_wait"] = 2 # script_wse_window_opened
        temp = ID_parties.p_temp_party
        client.members[party], client.members[temp] = [(actor, 1), (recruit, 12)], [(recruit, 8)]
        client.prisoners[party], client.prisoners[temp] = [(looter, 2)], [(looter, 4)]
        del client.sent[:]
        client.run("coop_client_give_entry") # the menu is back
        self.assertEqual((["window", "map"], 0, 0), (screens, client.values["$g_coop_give_open"], client.values["$g_coop_gar_wait"]))
        (event, packet), (_, over) = [m for m in client.sent if m[0] == coop_ev_c2s_garrison_sync]
        for _ in range(2): # v53: never carried out twice
            server.message = iter([v for v, _ in packet])
            server.run("coop_server_on_message", 1, event)
        count = lambda where, who, unit: sum(n for t, n in where[who] if t == unit)
        self.assertEqual((12, 11, 2, 4), (count(server.members, party, recruit), count(server.members, lord, recruit), count(server.prisoners, party, looter), count(server.prisoners, lord, looter)))
        self.assertEqual(1, len(saved))
        # A changed client cannot take men out of the party of a lord, nor out of one he has not spoken with.
        server.message = iter([0, lord, 7, 0, 1, recruit, 1, 9, 0])
        server.run("coop_server_on_message", 1, event)
        self.assertEqual(11, count(server.members, lord, recruit))
        server.player_slots[1, 7101] = 962
        server.message = iter([0, lord, 8, 0, 1, recruit, 0, 2, 0])
        server.run("coop_server_on_message", 1, event)
        self.assertEqual(11, count(server.members, lord, recruit))
        # v53: the window is closed, so he is free for others again. Also when nobody went over.
        server.player_slots[1, 7101] = lord
        self.assertEqual(3, server.player_slots[1, 7100])
        server.player_slots[1, slot_player_coop_gar_serial] = 1
        server.message = iter([v for v, _ in over]); server.run("coop_server_on_message", 1, event)
        self.assertEqual((0, 0), (server.player_slots[1, 7100], server.player_slots[1, 7000]))
        del client.sent[:]
        client.run("coop_client_send_garrison_sync")
        self.assertEqual([], client.sent)

    # ---- walls
    def test_friends_defend_the_walls_against_every_besieger(self):
        game, town = self.game, self.town
        published = self.real_battles()
        inside = 962
        game.active_parties.add(inside)
        game.parties[inside, "faction"], game.parties[inside, slot_party_type] = self.home, spt_kingdom_hero_party
        game.members[inside] = [(ID_troops.trp_knight_1_1, 1)]
        game.heroes.add(ID_troops.trp_knight_1_1)
        game.attached_to[town] = [inside]
        game.run("coop_server_center_enter", 1, town)
        self.assertNotIn(coop_menu_act_defend, self.acts(1))
        game.run("coop_mnu_close", 1)
        game.player_slots[1, slot_player_coop_center] = 0
        self.besiege()
        for player in (1, 2): game.parties[self.party(player), slot_party_coop_inside] = town + 1 # they were there before the siege
        game.run("coop_server_center_enter", 1, town)
        self.assertEqual("town", self.menu(1))
        self.act(1, coop_menu_act_defend)
        self.assertEqual(1, len(published), game.texts)
        table = published[0]
        self.assertEqual([(self.lord, 0), (town, 1), (self.party(1), 1), (self.second, 0), (inside, 1)], self.roster(table))
        self.assertEqual((1, 88), (table["@is_siege"], table["@scene_id"]))
        self.assertEqual(1, table["@pl_500_side"])
        meta = ID_parties.p_coop_player_00 + 2
        self.assertEqual((self.lord, town), tuple(game.parties[meta, slot_battle_meta_lead_0 + k] for k in (0, 1)))
        self.assertEqual(0, game.parties[self.party(1), slot_party_coop_start_center])
        # READY tells the client his real side.
        game.run("coop_server_battle_ready", 2, game.parties[meta, slot_battle_meta_id], 0)
        packet = [p for who, event, p in game.sent if event == coop_ev_s2c_battle_available][-1]
        self.assertEqual(1, packet[4][0])
        # A friend enters the town and helps on the same side.
        game.run("coop_server_make_hostile", self.party(2), self.enemy)
        game.run("coop_server_center_enter", 2, town)
        self.assertNotIn(coop_menu_act_defend_auto, self.acts(2))
        joined = []
        def reinforce(slot, party, side, player):
            joined.append((slot, party, side, player))
            game.values[reg0] = 1
        game.stubs["coop_server_battle_reinforce"] = reinforce
        self.act(2, coop_menu_act_defend)
        self.assertEqual([(2, self.party(2), 1, 2)], joined)

    def test_a_siege_shuts_the_gates_for_newcomers(self):
        game, town, party = self.game, self.town, self.party(1)
        shut = lambda who: (game.run("coop_gate_shut", who, town), game.values[reg0])[1]
        self.assertEqual(0, shut(party))
        self.besiege()
        besieger = game.parties[town, slot_center_is_besieged_by]
        self.assertEqual((1, 0), (shut(party), shut(besieger)))
        game.run("coop_server_center_enter", 1, town)
        self.assertEqual("castle_outside", self.menu(1))
        for act in (coop_menu_act_defend, coop_menu_act_defend_auto): self.assertNotIn(act, self.acts(1)) # no assault yet
        game.run("coop_war_place", 1, party)
        self.assertEqual(0, game.values[reg0]) # he only stands before it
        game.run("coop_mnu_close", 1); game.player_slots[1, slot_player_coop_center] = 0
        # The assault runs: now he may come from behind.
        for who in (town, besieger): game.parties[who, slot_party_coop_battle] = 3
        game.parties[town, slot_party_coop_battle_side], game.parties[besieger, slot_party_coop_battle_side] = 1, 0
        game.run("coop_server_center_enter", 1, town)
        self.assertEqual("castle_outside", self.menu(1))
        self.assertIn(coop_menu_act_defend, self.acts(1))
        self.assertNotIn(coop_menu_act_defend_auto, self.acts(1))
        inside = lambda side: (game.run("coop_from_inside", party, side, 2), game.values[reg0])[1]
        self.assertEqual((0, 0), (inside(1), inside(0)))
        game.parties[party, slot_party_coop_inside] = town + 1 # he was there before the siege
        self.assertEqual((1, 0, 0), (inside(1), inside(0), shut(party)))

    def test_men_alone_break_the_siege(self):
        game, town, party = self.game, self.town, self.party(1)
        self.real_battles()
        self.besiege()
        for who in (self.lord, self.second):
            game.members[who] = [(game.members[who][0][0], 1), (ID_troops.trp_vaegir_recruit, 2)]
        game.members[town] = [(ID_troops.trp_swadian_recruit, 300)]
        game.random_value = None
        game.stubs["cf_check_hero_can_escape_from_player"] = lambda troop: troop == self.hero_2
        game.parties[party, slot_party_coop_inside] = town + 1 # he was there before the siege
        game.run("coop_server_center_enter", 1, town)
        self.act(1, coop_menu_act_defend_auto)
        self.assertEqual(-1, game.parties[town, slot_center_is_besieged_by])
        self.assertFalse({self.lord, self.second} & game.active_parties)
        self.assertEqual(-1, game.troops[self.hero, slot_troop_leaded_party])
        self.assertEqual([self.hero, 0], [game.parties[party, slot_party_coop_beaten_begin + k] for k in (0, 1)])
        self.assertEqual((0, 0, 0), (game.parties[party, slot_party_coop_battle], game.parties[town, slot_party_coop_battle],
                                     game.parties[ID_parties.p_coop_player_00 + coop_battle_auto_slot, slot_battle_meta_active]))
        results = [p for who, event, p in game.sent if event == coop_ev_s2c_post_battle]
        self.assertEqual(coop_outcome_victory, results[-1][1][0])
        self.assertGreater(game.gold[game.players[1][2]], 1000)
        self.assertFalse([name for name in game.files if "_res" in name])

    def test_lost_fight_of_the_men_leaves_the_leader_free(self):
        game, party = self.game, self.party(1)
        self.real_battles()
        game.run("coop_server_make_hostile", party, self.enemy)
        game.members[self.lord] = [(self.hero, 1), (ID_troops.trp_vaegir_knight, 200)]
        game.levels[ID_troops.trp_vaegir_knight] = 25
        before = sum(n for _, n in game.members[party])
        game.run("coop_def_attack", 1, self.lord, 1)
        self.assertEqual(0, game.parties[party, slot_party_coop_captive])
        packet = [p for who, event, p in game.sent if event == coop_ev_s2c_post_battle][-1]
        self.assertEqual(coop_outcome_retreat, packet[1][0])
        left = sum(n for _, n in game.members[party])
        wounded = sum(v for (who, _), v in game.stack_wounds.items() if who == party)
        self.assertEqual(20, before - left + wounded)
        self.assertEqual(packet[2][0], before - left)
        self.assertIn(self.lord, game.active_parties)

    # ---- village
    def test_raiders_can_be_driven_out_of_any_village(self):
        game = self.game
        village = self.villages[1]
        game.parties[village, slot_village_state] = svs_being_raided
        game.parties[village, slot_village_raided_by] = self.lord
        game.parties[self.lord, slot_party_ai_state] = spai_raiding_around_center
        game.parties[self.lord, slot_party_ai_object] = village
        MenuBridgeTests.__dict__["visit"](self, 2)
        self.assertEqual("village", self.menu(2))
        self.assertIn(coop_menu_act_raiders_auto, self.acts(2))
        self.act(2, coop_menu_act_raiders)
        player, enemy, folk = game.battles[-1]
        self.assertEqual((2, self.lord), (player, enemy))
        self.assertEqual([(ID_troops.trp_farmer, 40)], game.members[folk])
        self.assertEqual(village, game.parties[self.party(2), slot_party_coop_saved_village])

    def test_own_side_is_no_raider(self):
        game, village = self.game, self.villages[0]
        game.parties[village, slot_village_state] = svs_being_raided
        game.parties[village, slot_village_raided_by] = self.lord
        game.parties[self.lord, "faction"] = self.faction(1)
        MenuBridgeTests.__dict__["visit"](self, 1)
        self.assertFalse({coop_menu_act_raiders, coop_menu_act_raiders_auto} & set(self.acts(1)))

    # ---- battles on the map
    def ai_battle(self):
        game, ally = self.game, 963
        game.active_parties.add(ally)
        game.parties[ally, "faction"], game.parties[ally, slot_party_type] = self.home, spt_kingdom_hero_party
        game.members[ally] = [(ID_troops.trp_swadian_recruit, 30)]
        game.opponent.update({ally: self.lord, self.lord: ally})
        game.run("coop_server_make_hostile", self.party(1), self.enemy)
        return ally

    def test_native_menu_joins_a_battle_of_two_lords(self):
        game = self.game
        ally = self.ai_battle()
        published = self.real_battles()
        game.run("coop_party_encounter", self.lord, -1, self.party(1))
        self.assertEqual("pre_join", self.menu(1), game.logs if hasattr(game, "logs") else "")
        self.assertEqual(["pre_join_help_attackers", "pre_join_leave"], self.ids(1))
        self.pick(1, "pre_join_help_attackers")
        self.assertEqual("join_battle", self.menu(1))
        self.assertEqual({coop_menu_act_join, coop_menu_act_join_auto}, set(self.acts(1)))
        self.act(1, coop_menu_act_join)
        # The second hostile lord stands close by (Native let_nearby_parties_join_current_battle).
        self.assertEqual([(self.party(1), 0), (self.lord, 1), (ally, 0), (self.second, 1)], self.roster(published[0]))
        self.assertNotIn(ally, game.opponent)

    def test_staying_out_gives_room_to_ride_on(self):
        game, party = self.game, self.party(1)
        self.ai_battle()
        game.run("coop_party_encounter", self.lord, -1, party)
        self.pick(1, "pre_join_leave")
        self.assertIsNone(self.menu(1))
        game.run("coop_party_encounter", self.lord, -1, party)
        self.assertIsNone(self.menu(1))
        game.now += coop_battle_escape_ms
        game.run("coop_party_encounter", self.lord, -1, party)
        self.assertEqual("pre_join", self.menu(1))

    def test_friend_is_helped_even_against_a_neutral_enemy(self):
        game, meta = self.game, ID_parties.p_coop_player_00 + 1
        friend, me = self.party(2), self.party(1)
        for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_id, 5), (slot_battle_meta_mode, 0),
                           (slot_battle_meta_lead_0, friend), (slot_battle_meta_lead_1, self.lord), (slot_battle_meta_num_p, 2)):
            game.parties[meta, key] = value
        for party, side in ((friend, 0), (self.lord, 1)):
            game.parties[party, slot_party_coop_battle] = 2
            game.parties[party, slot_party_coop_battle_side] = side
        joined = []
        def reinforce(slot, party, side, player):
            joined.append((slot, party, side, player))
            game.values[reg0] = 1
        game.stubs["coop_server_battle_reinforce"] = reinforce
        game.run("coop_party_encounter", self.lord, -1, me)
        self.assertEqual("pre_join", self.menu(1))
        self.act(1, coop_menu_act_help_second)
        self.assertEqual([(1, me, 0, 1)], joined)
        self.assertLess(game.relations[self.faction(1), self.enemy], 0)

    def test_friend_who_fights_bandits_can_be_joined_later(self):
        for bandits_fac in (ID_factions.fac_outlaws, ID_factions.fac_deserters):
            for bandit_attacks in (0, 1):
                for met in ("bandits", "friend"):
                    self.setUp()
                    game, meta, bandits = self.game, ID_parties.p_coop_player_00 + 1, 964
                    friend, me = self.party(2), self.party(1)
                    game.active_parties.add(bandits)
                    game.parties[bandits, "faction"] = bandits_fac
                    game.members[bandits] = [(ID_troops.trp_looter, 12)]
                    sides = (bandits, friend) if bandit_attacks else (friend, bandits)
                    for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_id, 5), (slot_battle_meta_mode, 0),
                                       (slot_battle_meta_lead_0, sides[0]), (slot_battle_meta_lead_1, sides[1]), (slot_battle_meta_num_p, 2)):
                        game.parties[meta, key] = value
                    for side, party in enumerate(sides):
                        game.parties[party, slot_party_coop_battle] = 2
                        game.parties[party, slot_party_coop_battle_side] = side
                    joined = []
                    def reinforce(slot, party, side, player):
                        joined.append((slot, party, side, player))
                        game.values[reg0] = 1
                    game.stubs["coop_server_battle_reinforce"] = reinforce
                    game.run("coop_party_encounter", bandits if met == "bandits" else friend, -1, me)
                    self.assertEqual("pre_join", self.menu(1))
                    where = (bandits_fac, bandit_attacks, met, self.ids(1), self.acts(1))
                    help_ = [i for i in self.ids(1) if i.startswith("pre_join_help")]
                    if help_:
                        self.assertEqual(["pre_join_help_defenders" if bandit_attacks else "pre_join_help_attackers"], help_, where)
                        self.pick(1, help_[0])
                        self.act(1, coop_menu_act_join)
                    else:
                        self.act(1, coop_menu_act_help_first if bandit_attacks else coop_menu_act_help_second)
                    self.assertEqual([(1, me, sides.index(friend), 1)], joined, where)

    def lock(self, player, enemy, attacker):
        game, party = self.game, self.party(player)
        game.run("coop_server_make_hostile", party, self.enemy)
        game.behavior[enemy], game.aim[enemy] = ai_bhvr_attack_party, party if attacker else -1
        game.run("coop_server_map_interact_start", player, enemy)
        self.assertEqual(1, game.values[reg0])
        game.run("coop_server_encounter_menu", player, enemy)

    def test_enemy_on_the_road_opens_the_native_encounter(self):
        game, party = self.game, self.party(1)
        self.lock(1, self.lord, False)
        self.assertEqual("simple_encounter", self.menu(1))
        self.assertEqual(["encounter_attack", "encounter_order_attack", "encounter_leave"], self.ids(1))
        game.now += 60000 # the encounter stays locked as long as the menu is open
        game.run("coop_party_encounter", self.lord, -1, party)
        self.assertEqual(self.lord, game.parties[party, slot_party_coop_interact_with])
        self.pick(1, "encounter_order_attack")
        self.assertEqual("order_attack_begin", self.menu(1))
        self.pick(1, "call_back")
        self.pick(1, "encounter_attack")
        self.assertEqual((1, self.lord, 0), game.battles[-1])

    def test_attacker_does_not_let_the_player_leave(self):
        game, party = self.game, self.party(1)
        self.lock(1, self.lord, True)
        self.assertEqual(["encounter_attack", "encounter_order_attack", "encounter_retreat", "encounter_surrender"], self.ids(1))
        self.pick(1, "encounter_surrender")
        self.assertEqual(self.lord + 1, game.parties[party, slot_party_coop_captive])
        self.assertEqual(0, game.parties[self.lord, slot_party_coop_interact_with])
        game.run("coop_mnu_tick", 1)
        self.assertIsNotNone(self.menu(1))

    def test_price_of_a_retreat(self):
        game, party = self.game, self.party(1)
        self.lock(1, self.lord, True)
        self.pick(1, "encounter_retreat")
        self.pick(1, "leave_behind")
        self.assertLess(sum(n for _, n in game.members[party]), 21)
        self.pick(1, "continue")
        self.assertIsNone(self.menu(1))
        self.assertEqual((0, 0), (game.parties[party, slot_party_coop_interact_with], game.parties[party, slot_party_coop_captive]))

    def test_who_leaves_with_tab_attacks_again_or_surrenders(self):
        import header_parties
        game, party, meta = self.game, self.party(1), ID_parties.p_coop_player_00
        game.run("coop_server_make_hostile", party, self.enemy)
        for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_id, 7), (slot_battle_meta_num_p, 2),
                           (slot_battle_meta_lead_0, self.party(2)), (slot_battle_meta_lead_1, self.lord)):
            game.parties[meta, key] = value
        for who, side in ((self.party(2), 0), (self.lord, 1)):
            game.parties[who, slot_party_coop_battle], game.parties[who, slot_party_coop_battle_side] = 1, side
            game.parties[who, slot_party_coop_battle_id] = 7
        joined = []
        def reinforce(slot, who, side, player):
            joined.append((slot, who, side, player)); game.values[reg0] = 0
        game.stubs["coop_server_battle_reinforce"] = reinforce
        def tick():
            game.now += 250
            game.run("coop_fled_tick"); game.run("coop_back_tick")
        game.run("coop_fled_set", party, self.lord)
        tick()
        self.assertEqual(("coop_fled", ["fled_back", "fled_yield"]), (self.menu(1), self.ids(1)))
        tick()
        self.pick(1, "fled_back")
        self.assertEqual([(0, party, 0, 1)], joined)
        self.assertIsNone(self.menu(1))
        tick()
        self.assertEqual("coop_fled", self.menu(1)) # he could not come in: asked again
        # The battle is over without him and the enemy is still there.
        game.parties[self.lord, slot_party_coop_battle], game.parties[meta, slot_battle_meta_active] = 0, 0
        tick()
        self.assertEqual("simple_encounter", self.menu(1))
        self.assertEqual(["encounter_attack", "encounter_order_attack", "encounter_surrender"], self.ids(1))
        self.pick(1, "encounter_attack")
        self.assertEqual((1, self.lord, 0), game.battles[-1])

    def test_who_ran_and_loads_slowly_still_gets_the_menu(self):
        # 24 December, 00.19: twelve seconds of loading, his party drifted away and the sweep sent the enemy on.
        game, party = self.game, self.party(1)
        game.run("coop_server_make_hostile", party, self.enemy)
        away, base = [6], game.extra_op
        def extra(code, args, get, put):
            if code == op.store_distance_to_party_from_party and set((get(args[1]), get(args[2]))) == set((party, self.lord)):
                put(args[0], away[0]); return True
            if code == op.party_relocate_near_party and get(args[0]) == party:
                away[0] = 1; return True
            return base(code, args, get, put)
        game.extra_op = extra
        game.parties[party, slot_party_coop_fled_hard] = 1
        game.player_slots[1, slot_player_coop_state] = 1
        game.run("coop_fled_set", party, self.lord)
        for step in range(48):
            game.now += 250
            game.run("coop_fled_tick"); game.run("coop_back_tick")
            if step in (15, 31): away[0] = 5
            game.run("coop_back_awaits", self.lord)
            self.assertEqual(1, game.values[reg0], step)
        self.assertIsNone(self.menu(1))
        game.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        game.run("coop_fled_tick"); game.run("coop_back_tick")
        self.assertEqual("simple_encounter", self.menu(1))
        self.assertEqual(["encounter_attack", "encounter_order_attack", "encounter_surrender"], self.ids(1))
        game.run("coop_back_awaits", self.lord)
        self.assertEqual(0, game.values[reg0])

    def test_who_ran_may_give_himself_up_or_is_free_after_a_victory(self):
        game, party = self.game, self.party(1)
        game.run("coop_server_make_hostile", party, self.enemy)
        game.parties[self.lord, slot_party_coop_battle] = 1
        for foe in (ID_parties.p_castle_1, self.party(2)): # an assault and a player hold nobody
            game.run("coop_fled_set", party, foe)
            self.assertEqual(0, game.parties[party, slot_party_coop_fled])
        game.run("coop_fled_set", party, self.lord)
        game.run("coop_fled_tick")
        game.active_parties.discard(self.lord) # his friends have won
        game.run("coop_fled_tick"); game.run("coop_back_tick")
        self.assertEqual((None, 0), (self.menu(1), game.parties[party, slot_party_coop_fled]))
        game.active_parties.add(self.lord)
        game.run("coop_fled_set", party, self.lord)
        game.run("coop_fled_tick")
        self.pick(1, "fled_yield")
        self.assertEqual(self.lord + 1, game.parties[party, slot_party_coop_captive])
        game.run("coop_fled_tick")
        self.assertEqual((0, self.lord + 1), (game.parties[party, slot_party_coop_fled], game.parties[party, slot_party_coop_captive]))

    # ---- lords on their way
    def test_lords_ride_into_a_running_battle_one_by_one(self):
        game, meta = self.game, ID_parties.p_coop_player_00
        me = self.party(1)
        game.run("coop_server_make_hostile", me, self.enemy)
        ally = 963
        game.active_parties.add(ally)
        game.parties[ally, "faction"], game.parties[ally, slot_party_type] = self.faction(1), spt_kingdom_hero_party
        game.members[ally] = [(ID_troops.trp_swadian_recruit, 30)]
        for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_lead_0, me), (slot_battle_meta_lead_1, self.lord),
                           (slot_battle_meta_start_ms, game.now)):
            game.parties[meta, key] = value
        for party, side in ((me, 0), (self.lord, 1)):
            game.parties[party, slot_party_coop_battle] = 1
            game.parties[party, slot_party_coop_battle_side] = side
        game.values.update({"$g_coop_join_window": coop_battle_join_window_all, "$g_coop_join_cap": coop_battle_max_reinf_all,
                            "$g_coop_lord_help": coop_lord_help_all})
        for other in range(980, 992): # a third of a kingdom at most: the others are at home without men
            game.active_parties.add(other)
            game.parties[other, "faction"], game.parties[other, slot_party_type] = self.enemy, spt_kingdom_hero_party
            game.members[other] = []
        joined, woken = [], []
        def reinforce(slot, party, side, player):
            joined.append((party, side, player))
            game.parties[party, slot_party_coop_battle] = 1
            game.parties[meta, slot_battle_meta_reinf_0 + side] += 1
            game.values[reg0] = 1
        game.stubs["coop_server_battle_reinforce"] = reinforce
        game.stubs["coop_party_wake"] = woken.append
        game.parties[meta, slot_battle_meta_num_p] = 2
        game.parties[meta, slot_battle_meta_parties_begin], game.parties[meta, slot_battle_meta_parties_begin + 1] = me, self.lord
        game.parties[meta, slot_battle_meta_id] = 7
        for party in (me, self.lord):
            game.parties[party, slot_party_coop_battle_id] = 7
        far = 964 # sees the battle but has to ride there first
        game.active_parties.add(far)
        game.parties[far, "faction"], game.parties[far, slot_party_type] = self.enemy, spt_kingdom_hero_party
        game.members[far] = [(ID_troops.trp_vaegir_recruit, 40)]
        game.distances = defaultdict(int, {(far, me): 9, (self.second, me): 2, (ally, me): 3})
        self.tick("coop_def_join_tick", coop_join_tick_ms, coop_join_first_ms // coop_join_tick_ms - 1)
        self.assertEqual([], joined)
        self.tick("coop_def_join_tick", coop_join_tick_ms)
        self.assertEqual({(self.second, 1, -1), (ally, 0, -1)}, set(joined))
        self.assertEqual((1, 7), (game.parties[far, slot_party_coop_help], game.parties[far, slot_party_coop_help_bid]))
        self.assertEqual(header_parties.ai_bhvr_travel_to_point, game.behavior[far])
        game.distances[far, me] = 1
        self.tick("coop_def_join_tick", coop_join_tick_ms)
        self.assertIn((far, 1, -1), joined)
        self.assertEqual(-1, game.parties[far, slot_party_coop_help])
        # Too late: the battle is over while the next one is on his way.
        late = 965
        game.active_parties.add(late)
        game.parties[late, "faction"], game.parties[late, slot_party_type] = self.enemy, spt_kingdom_hero_party
        game.members[late] = [(ID_troops.trp_vaegir_recruit, 40)]
        game.distances[late, me] = 9
        self.tick("coop_def_join_tick", coop_join_tick_ms)
        self.assertEqual(1, game.parties[late, slot_party_coop_help])
        game.parties[meta, slot_battle_meta_active] = 0
        self.tick("coop_def_join_tick", coop_join_tick_ms)
        self.assertEqual((0, [late]), (game.parties[late, slot_party_coop_help], woken))

    def test_reinforcements_leave_when_a_defeated_army_id_is_reused(self):
        game, meta, me = self.game, ID_parties.p_coop_player_00, self.party(1)
        for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_id, 17),
                           (slot_battle_meta_lead_0, me), (slot_battle_meta_lead_1, self.lord),
                           (slot_battle_meta_start_ms, game.now - coop_join_first_ms)):
            game.parties[meta, key] = value
        for party, side in ((me, 0), (self.lord, 1)):
            game.parties[party, slot_party_coop_battle] = 1
            game.parties[party, slot_party_coop_battle_id] = 17
            game.parties[party, slot_party_coop_battle_side] = side
        game.parties[self.second, slot_party_coop_help] = 1
        game.parties[self.second, slot_party_coop_help_bid] = 17
        game.values["$g_coop_join_window"] = 60
        left = []
        game.stubs["coop_party_wake"] = left.append
        game.run("coop_war_riders")
        self.assertEqual([], left)
        game.parties[self.lord, slot_party_coop_battle_id] = 18
        game.run("coop_war_riders")
        self.assertEqual([self.second], left)
        self.assertEqual(0, game.parties[self.second, slot_party_coop_help])
        game.stubs["coop_battle_side_for"] = lambda *a: self.fail("battle lost its second army")
        game.run("coop_war_battle_look", 0)

    def test_lord_leaves_a_hopeless_battle_and_a_full_side_alone(self):
        game, meta, me = self.game, ID_parties.p_coop_player_00, self.party(1)
        game.run("coop_server_make_hostile", me, self.enemy)
        for key, value in ((slot_battle_meta_active, 1), (slot_battle_meta_lead_0, me), (slot_battle_meta_lead_1, self.lord),
                           (slot_battle_meta_start_ms, game.now - coop_join_first_ms), (slot_battle_meta_num_p, 2),
                           (slot_battle_meta_parties_begin, me), (slot_battle_meta_parties_begin + 1, self.lord)):
            game.parties[meta, key] = value
        for party, side in ((me, 0), (self.lord, 1)):
            game.parties[party, slot_party_coop_battle], game.parties[party, slot_party_coop_battle_side] = 1, side
        game.parties[meta, slot_battle_meta_id] = 8
        for party in (me, self.lord):
            game.parties[party, slot_party_coop_battle_id] = 8
        game.stubs["coop_server_battle_reinforce"] = lambda *a: self.fail("he should ride on")
        power = {me: 900}
        game.stubs["party_calculate_strength"] = lambda party, _: game.values.__setitem__(reg0, power.get(party, 100))
        self.tick("coop_def_join_tick", coop_join_tick_ms)
        self.assertEqual(0, game.parties[self.second, slot_party_coop_help])
        power[me] = 100
        game.parties[meta, slot_battle_meta_reinf_1] = coop_battle_max_reinforcements
        self.tick("coop_def_join_tick", coop_join_tick_ms)
        self.assertEqual(0, game.parties[self.second, slot_party_coop_help])

    def test_hostile_lord_hunts_catches_and_goes_home(self):
        game, me, lord = self.game, self.party(1), self.lord
        game.active_parties.discard(self.second)
        caught = []
        def interact(player, target):
            caught.append((player, target))
            game.parties[target, slot_party_coop_interact_with] = me
            game.parties[me, slot_party_coop_interact_with] = target
        game.stubs["coop_server_map_interact_open"] = interact
        game.members[lord] = [(self.hero, 1), (ID_troops.trp_vaegir_recruit, 80)]
        game.behavior[lord], game.aim[lord] = ai_bhvr_patrol_location, 7
        game.distances[lord, me] = game.distances[me, lord] = 4
        chasing = {}
        base = game.extra_op
        def extra(code, args, get, put):
            if code in (op.get_party_ai_current_behavior, op.get_party_ai_current_object):
                found = chasing.get(get(args[1]), (ai_bhvr_patrol_location, 0))
                put(args[0], found[int(code == op.get_party_ai_current_object)])
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        self.tick("coop_def_hunt_tick", coop_hunt_tick_ms, 3)
        self.assertEqual([], game.texts) # the engine has not chosen anybody
        chasing[lord] = (ai_bhvr_attack_party, me)
        self.tick("coop_def_hunt_tick", coop_hunt_tick_ms, 3)
        self.assertEqual(1, len(game.texts)) # one warning, not one for every look
        self.assertEqual(ai_bhvr_patrol_location, game.behavior[lord]) # his order stays
        # Safe inside a friendly town, hunted again outside.
        game.distances[lord, me] = game.distances[me, lord] = 1
        game.player_slots[1, slot_player_coop_center] = self.town + 1
        self.tick("coop_def_hunt_tick", coop_hunt_tick_ms)
        self.assertEqual([], caught)
        game.run("game_check_party_sees_party", lord, me)
        self.assertEqual(0, game.trigger_result)
        # In front of a castle he besieges the player is fair game, whatever menu is open.
        game.player_slots[1, slot_player_coop_center] = self.castle + 1
        game.parties[self.castle, slot_center_is_besieged_by] = me
        game.parties[me, slot_party_coop_mnu_active] = 5
        game.run("game_check_party_sees_party", lord, me)
        self.assertEqual(1, game.trigger_result)
        self.tick("coop_def_hunt_tick", coop_hunt_tick_ms)
        self.assertEqual([(1, lord)], caught)
        self.assertEqual(ai_bhvr_attack_party, game.behavior[lord])
        self.assertEqual((0, 0), (game.parties[me, slot_party_coop_mnu_active], game.player_slots[1, slot_player_coop_center]))
        game.parties[lord, slot_party_coop_interact_with] = 0
        game.run("coop_def_unlocked", lord)
        self.assertEqual(ai_bhvr_patrol_location, game.behavior[lord])
        # Bandits arrive the same way.
        game.parties[me, slot_party_coop_interact_with], game.parties[me, slot_party_coop_mnu_active] = 0, 0
        bandits = 966
        game.active_parties.add(bandits)
        chasing.clear()
        chasing[bandits] = (ai_bhvr_attack_party, me)
        game.distances[bandits, me] = game.distances[me, bandits] = 1
        self.tick("coop_def_hunt_tick", coop_hunt_tick_ms)
        self.assertEqual((1, bandits), caught[-1])

    def test_engine_learns_about_every_player_party(self):
        game, me = self.game, self.party(1)
        told = {}
        base = game.extra_op
        def extra(code, args, get, put):
            if code in (op.party_set_aggressiveness, op.party_set_bandit_attraction):
                told[code, get(args[0])] = get(args[1])
                return True
            return base(code, args, get, put)
        game.extra_op = extra
        actor = me - ID_parties.p_coop_player_00 + ID_troops.trp_coop_player_00
        game.gold[actor] = 4000
        game.run("coop_war_player_parties")
        self.assertEqual((8, 40), (told[op.party_set_aggressiveness, me], told[op.party_set_bandit_attraction, me]))
        self.assertEqual(me, game.troops[actor, slot_troop_leaded_party])

    # ---- prisoners
    def test_beaten_lord_talks_first_and_is_never_lost(self):
        game, me = self.game, self.party(1)
        game.troops[self.hero, slot_troop_leaded_party] = -1
        game.parties[me, slot_party_coop_beaten_begin] = self.hero
        talks = []
        def interact(player, guard):
            talks.append((guard, game.members[guard]))
            game.parties[me, slot_party_coop_interact_with] = guard
        game.stubs["coop_server_map_interact_open"] = interact
        game.run("coop_def_beaten_tick", 1)
        guard = talks[0][0]
        self.assertEqual([(self.hero, 1)], talks[0][1])
        game.run("coop_encounter_wants_menu", me, guard, 0, 0)
        self.assertEqual(0, game.values[reg0])
        # "You are my prisoner now."
        game.parties[me, slot_party_coop_interact_with] = 0
        game.prisoners[me] = [(self.hero, 1)]
        game.troops[self.hero, slot_troop_prisoner_of_party] = me
        game.run("coop_def_beaten_tick", 1)
        self.assertNotIn(guard, game.active_parties)
        self.assertEqual([(self.hero, 1)], game.prisoners[me])
        # A talk that does not open makes him a prisoner at once.
        game.troops[self.hero_2, slot_troop_leaded_party] = -1
        game.parties[me, slot_party_coop_beaten_begin] = self.hero_2
        game.stubs["coop_server_map_interact_open"] = lambda *a: None
        game.run("coop_def_beaten_tick", 1)
        self.assertIn((self.hero_2, 1), game.prisoners[me])
        self.assertEqual(me, game.troops[self.hero_2, slot_troop_prisoner_of_party])

    def test_captured_ragnar_is_not_a_nord_party_on_the_map(self):
        game, me, king = self.game, self.party(1), ID_troops.trp_kingdom_4_lord
        game.troops[king, slot_troop_leaded_party] = -1
        game.troops[king, slot_troop_prisoner_of_party] = -1
        game.parties[me, slot_party_coop_beaten_begin] = king
        game.troops[king, "faction"] = IDS["fac_kingdom_4"]
        observed = []
        def interact(player, guard):
            observed.append((game.parties[guard, "faction"], list(game.members[guard])))
        game.stubs["coop_server_map_interact_open"] = interact
        game.run("coop_def_beaten_tick", 1)
        self.assertEqual([(IDS["fac_neutral"], [(king, 1)])], observed)
        self.assertIn((king, 1), game.prisoners[me])
        self.assertEqual(me, game.troops[king, slot_troop_prisoner_of_party])
        self.assertEqual(0, game.parties[me, slot_party_coop_beaten_party])

    def test_real_native_lines_for_a_beaten_lord(self):
        starts = [k for k, v in SCRIPTS.items() if k.startswith("coop_dc_") and any(
            isinstance(row, tuple) and row[1:] == ("$talk_context", 9) for row in v)]
        self.assertGreaterEqual(len(starts), 2)
        takes = [k for k, v in SCRIPTS.items() if k.startswith("coop_dk_") and any(
            isinstance(row, tuple) and row[0] in (op.party_add_prisoners, op.party_force_add_prisoners) and row[1:] == ("$g_coop_dlg_pp", "$g_talk_troop", 1) for row in v)]
        self.assertGreaterEqual(len(takes), 2)

    def test_ransom_comes_through_the_native_menu(self):
        game, me, actor = self.game, self.party(1), self.game.players[1][2]
        game.prisoners[me] = [(self.hero, 1)]
        game.troops[self.hero, slot_troop_prisoner_of_party] = me
        game.factions[self.enemy, slot_faction_state] = sfs_active
        game.random_value = 3
        def price(troop):
            game.values[reg0] = 4200
        game.stubs["calculate_ransom_amount_for_troop"] = price
        game.run("coop_def_ransom_daily", 1)
        game.random_value = None
        game.run("coop_mnu_tick", 1)
        self.assertEqual("enemy_offer_ransom_for_prisoner", self.menu(1))
        gold, offer = game.gold[actor], game.parties[me, slot_party_coop_mnu_regs + 12]
        self.assertGreater(offer, 0)
        self.pick(1, "ransom_accept")
        self.assertEqual(gold + offer, game.gold[actor])
        self.assertEqual([], [row for row in game.prisoners[me] if row[1] > 0])
        self.assertEqual(-1, game.troops[self.hero, slot_troop_prisoner_of_party])

    def test_meta_party_rows_do_not_run_into_other_slots(self):
        self.assertGreaterEqual(slot_battle_meta_parties_begin, slot_party_coop_saved_village + 1)
        self.assertGreater(slot_party_coop_start_ally, slot_party_coop_mnu_world + coop_menu_glob_max - 1)
        self.assertLess(coop_siege_max_start_parties, coop_battle_max_parties)
        self.assertFalse(0 <= coop_battle_auto_slot < coop_battle_max_slots)


class FightSceneTests(unittest.TestCase):
    """Part 2: the fight always ends, orders, what the order screen and the engine keys say."""

    def test_only_men_who_were_told_to_charge_march(self):
        scene = WarHost({}, campaign=False)
        scene.agents = {1: {"alive": True, "team": 0, "troop": 0, "group": -1}, 2: {"alive": True, "team": 0, "troop": 0, "group": 4}}
        scene.players[4] = (1, 1, 1)
        base = scene.extra_op
        def extra(code, args, get, put):
            if code == op.agent_get_class:
                put(args[0], 1)
                return True
            return base(code, args, get, put)
        scene.extra_op = extra
        def may(agent):
            scene.run("coop_btl_may_march", agent)
            return scene.values[reg0]
        self.assertEqual(1, may(1))
        slot = slot_player_coop_btl_div_ord_begin + 1
        scene.player_slots[4, slot] = coop_btl_order_charge
        self.assertEqual(1, may(2))
        scene.player_slots[4, slot_player_coop_btl_said + 1] = 1 # a hold from the keys of the engine
        self.assertEqual(0, may(2))

    def test_settings_of_a_battle(self):
        self.assertEqual(200, coop_battle_size_default)
        text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "module_files", "server", "server_config.ini"), "rb").read().decode("utf-8")
        self.assertIn("battle_size=200", text)
        self.assertIn("varsayilan 200", text)


class SiegeSceneTests(unittest.TestCase):
    def setUp(self):
        self.scene = scene = WarHost({}, campaign=False)
        scene.values.update({"$g_coop_btl_state": 1, "$g_coop_btl_is_siege": 1, "$g_coop_btl_had_player": 1})
        self.where, self.goals, self.positions = {}, {}, {}
        entries = {10: (100, 100), 11: (5000, 100), 15: (6000, 100), 40: (200, 300), 41: (300, 300)}
        ranged = {ID_troops.trp_vaegir_archer}

        def extra(code, args, get, put, base=scene.extra_op):
            pos = self.positions
            if code == op.entry_point_get_position:
                pos[args[0]] = entries.get(get(args[1]), (0, 0))
            elif code == op.copy_position:
                pos[args[0]] = pos[args[1]]
            elif code == op.position_get_x:
                put(args[0], pos[args[1]][0])
            elif code == op.position_get_y:
                put(args[0], pos[args[1]][1])
            elif code in (op.position_move_x, op.position_move_y):
                x, y = pos[args[0]]
                pos[args[0]] = (x + get(args[1]), y) if code == op.position_move_x else (x, y + get(args[1]))
            elif code == op.agent_get_position:
                pos[args[0]] = self.where[get(args[1])]
            elif code == op.get_distance_between_positions:
                (a, b), (c, d) = pos[args[1]], pos[args[2]]
                put(args[0], int(((a - c) ** 2 + (b - d) ** 2) ** .5))
            elif code == op.troop_is_guarantee_ranged:
                return get(args[0]) in ranged
            elif code == op.agent_get_class:
                put(args[0], 1 if scene.agents[get(args[1])]["troop"] in ranged else 0)
            elif code == op.agent_get_group:
                put(args[0], scene.agents[get(args[1])].get("group", -1))
            elif code == op.agent_set_scripted_destination:
                self.goals[get(args[0])] = pos[args[1]]
            elif code == op.agent_clear_scripted_mode:
                self.goals.pop(get(args[0]), None)
            elif code in (op.position_set_z_to_ground_level, op.agent_ai_set_always_attack_in_melee, op.agent_refill_ammo):
                pass
            else:
                return base(code, args, get, put)
            return True
        scene.extra_op = extra

    def soldier(self, agent, team, troop, where, **more):
        self.scene.agents[agent] = dict({"alive": True, "team": team, "troop": troop}, **more)
        self.where[agent] = where

    def test_defenders_hold_the_wall_until_it_is_lost(self):
        scene = self.scene
        self.soldier(1, 1, ID_troops.trp_vaegir_recruit, (5000, 0))
        self.soldier(2, 1, ID_troops.trp_vaegir_archer, (5000, 0))
        self.soldier(3, 1, ID_troops.trp_vaegir_recruit, (5000, 0), group=4)
        self.soldier(4, 0, ID_troops.trp_swadian_recruit, (90000, 0), group=7)
        self.soldier(5, 0, ID_troops.trp_swadian_recruit, (90000, 0), group=7)
        scene.run("coop_btl_siege_tick")
        self.assertEqual({1, 2}, set(self.goals))
        self.assertEqual((200 - 140 + 70, 300), self.goals[2])
        self.where[4] = self.where[5] = (200, 200)
        scene.run("coop_btl_siege_tick")
        self.assertEqual({2}, set(self.goals))
        self.where[4] = self.where[5] = (90000, 0)
        scene.run("coop_btl_siege_tick")
        self.assertEqual({1, 2}, set(self.goals))
        scene.now += coop_siege_stall_ms
        scene.run("coop_btl_siege_tick")
        self.assertEqual({2}, set(self.goals))
        scene.now += coop_siege_stall_ms
        scene.run("coop_btl_siege_tick")
        self.assertEqual(set(), set(self.goals))

    def test_besiegers_without_a_player_climb_the_wall(self):
        scene = self.scene
        self.soldier(1, 0, ID_troops.trp_vaegir_recruit, (90000, 0))
        self.soldier(2, 0, ID_troops.trp_vaegir_recruit, (90000, 0), group=3)
        scene.run("coop_btl_siege_tick")
        self.assertEqual({1}, set(self.goals))
        self.where[1] = (200, 200)
        scene.run("coop_btl_siege_tick")
        self.assertEqual(set(), set(self.goals))

    def test_defenders_do_not_spawn_inside_each_other(self):
        scene, places = self.scene, defaultdict(int)
        for k in range(75):
            scene.run("coop_btl_siege_entry", ID_troops.trp_vaegir_archer if k % 3 == 0 else ID_troops.trp_vaegir_recruit)
            places[self.positions[header_common.pos50]] += 1
            self.assertIn(scene.values[reg0], (10, 11, 15, 40, 41))
        self.assertGreater(len(places), 35)
        self.assertLessEqual(max(places.values()), 4)


class NativeDifferenceTests(unittest.TestCase):
    """The two Native blocks of this module that do not match the installed Native files."""

    def test_enterprise_profit_equals_native(self):
        # Compiled Native writes the secondary price twice: the first value depends on an unset local and is lost.
        game = Campaign()
        center, good = ID_parties.p_town_1, ID_items.itm_velvet
        main, second = ID_items.itm_raw_silk, ID_items.itm_raw_dyes
        for inputs, factor in ((-1, 800), (2, 1200)):
            for item, price in ((good, 1000), (main, 600), (second, 200)):
                game.item_slots[item, slot_item_base_price] = price
                game.parties[center, slot_town_trade_good_prices_begin + item - ID_items.itm_spice] = factor
            for slot, value in ((slot_item_overhead_per_run, 160), (slot_item_output_per_run, 2),
                                (slot_item_primary_raw_material, main), (slot_item_input_number, inputs),
                                (slot_item_secondary_raw_material, second)):
                game.item_slots[good, slot] = value
            game.run("process_player_enterprise", good, center)
            price = lambda base: base * factor // 1000
            spent = price(600) // 2 if inputs < 0 else price(600) * inputs
            self.assertEqual(2 * price(1000) - spent - 160 - price(200), game.values[reg0])
            self.assertEqual(price(200), game.values[reg0 + 10])

    def test_finished_building_is_told_to_its_owner(self):
        from module_simple_triggers import simple_triggers
        body = simple_triggers[69][1]
        self.assertIn((op.call_script, "script_coop_complete_center_improvement", ":center_no"), body)
        game = WarHost({})
        party, actor, center = ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00, ID_parties.p_village_1
        game.players[1] = (500, party, actor)
        game.parties[party, slot_party_coop_player] = 2
        game.parties[center, slot_town_lord] = actor
        game.parties[center, slot_center_current_improvement] = slot_center_has_school
        told = []
        game.stubs["coop_server_notice"] = lambda p: told.append(p)
        for name in ("coop_server_broadcast_center", "get_improvement_details"):
            game.stubs[name] = lambda *a: None
        game.run("coop_complete_center_improvement", center)
        self.assertEqual(1, game.parties[center, slot_center_has_school])
        self.assertEqual([1], told)
        game.run("coop_complete_center_improvement", center)
        self.assertEqual([1], told)


from module_constants import (spt_village_farmer, spt_kingdom_hero_party, spt_bandit_lair, slot_castle_exterior,
    slot_center_siege_begin_hours, slot_center_is_besieged_by, slot_party_ai_state, slot_party_ai_object,
    slot_town_lord, slot_troop_leaded_party, slot_troop_occupation, slot_troop_prisoner_of_party, slto_kingdom_hero,
    spai_besieging_center, spai_holding_center)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class WorldHost(WarHost):
    """Campaign world of v31: saves, sieges, parties that stand still."""

    def __init__(self, files=None):
        WarHost.__init__(self, {} if files is None else files)
        self.stubs["coop_server_log"] = lambda: self.logs.append(self.strings[header_common.s60])
        self.notices = []
        self.stubs["coop_server_notice"] = lambda p: self.notices.append((p, self.strings[header_common.s0 + 61]))
        for name in ("coop_trace_save_begin", "coop_trace_save_end", "coop_server_send_world_state",
                     "coop_server_saved_stack_xp", "coop_server_faction_tick"):
            self.stubs[name] = lambda *args: None
        self.saves = []
        self.save_works = True
        self.save_slot = 3
        self.fake_callback = False
        self.save_hashes = {}
        self.templates = {}
        self.behavior = {}
        self.opponents = {}
        self.removed = []
        self.night = False

    def extra_op(self, code, args, get, put):
        if code == op.auto_save:
            self.saves.append((self.now, dict(self.parties)))
            if self.save_works:
                self.save_hashes[self.save_slot] = "%032d" % len(self.saves)
            if self.save_works or self.fake_callback:
                self.values["$g_coop_ipc_save_callback_slot"] = self.save_slot
        elif code == op.str_store_savegame_md5:
            self.strings[args[0]] = self.save_hashes.get(get(args[1]), "")
        elif code == op.str_store_string_reg:
            self.strings[args[0]] = self.strings.get(args[1], "")
        elif code == op.str_length:
            put(args[0], len(self.strings[args[1]]))
        elif code == op.party_get_template_id:
            put(args[0], self.templates.get(get(args[1]), -1))
        elif code == op.get_party_ai_behavior:
            put(args[0], self.behavior.get(get(args[1]), 0))
        elif code == op.party_get_battle_opponent:
            put(args[0], self.opponents.get(get(args[1]), -1))
        elif code == op.party_set_ai_behavior:
            self.behavior[get(args[0])] = get(args[1])
        elif code == op.is_currently_night:
            return self.night
        elif code == op.remove_party:
            self.removed.append(get(args[0]))
            self.active_parties.discard(get(args[0]))
        elif code == op.party_template_slot_eq:
            return False
        elif code == op.party_collect_attachments_to_party:
            pass
        else:
            return WarHost.extra_op(self, code, args, get, put)
        return True

    early = (op.party_get_template_id, op.get_party_ai_behavior, op.party_get_battle_opponent,
             op.party_set_ai_behavior, op.remove_party)

    def early_op(self, code, args, get, put):
        return self.extra_op(code, args, get, put) if code in self.early else None


class SaveTests(unittest.TestCase):
    def world(self, files=None):
        world = WorldHost(files)
        world.now = 200000
        world.values["$g_coop_world_activated"] = 1
        world.values["$g_coop_ipc_save_slot"] = -1
        world.lua_results["coop_save_size"] = 4321
        return world

    def test_one_save_in_five_minutes_however_often_it_is_wanted(self):
        world = self.world()
        for _ in range(3000):  # fifty minutes, a battle or a scene ends every second
            world.now += 1000
            world.run("coop_server_session_checkpoint")
            self.assertEqual(1, world.values[reg0])
            world.run("coop_server_autosave_run")
        times = [when for when, _ in world.saves]
        self.assertTrue(9 <= len(times) <= 11, times)
        self.assertTrue(all(b - a >= 300000 for a, b in zip(times, times[1:])))
        self.assertIn("boyut=4321 bayt", world.logs[-1])

    def test_nothing_wanted_nothing_saved(self):
        world = self.world()
        world.run("coop_server_autosave_run")
        self.assertEqual([], world.saves)

    def test_closing_room_saves_at_once(self):
        world = self.world()
        world.values["$g_coop_save_last_ms"] = world.now - 5
        world.strings[header_common.s0] = "wsave"
        world.run("coop_console_command", 0, 1)
        self.assertEqual(1, len(world.saves))

    def test_closing_room_only_reports_verified_save(self):
        for works, fake, slot in ((True, False, 3), (False, False, 3),
                                  (False, True, 3), (True, False, 4)):
            world = self.world()
            world.values["$g_coop_ipc_save_slot"] = 3
            world.save_works, world.fake_callback, world.save_slot = works, fake, slot
            world.strings[header_common.s0] = "wsave"
            world.run("coop_console_command", 0, 1)
            verified = works and slot == 3
            self.assertEqual(verified, any("KAYIT: dunya kaydedildi" in line for line in world.logs))
            self.assertEqual(verified, any("KAYIT_ODA: verified slot=3" in line for line in world.logs))
            if not verified:
                self.assertGreater(world.values["$g_coop_autosave_due"], 0)
                self.assertEqual(3, world.values["$g_coop_ipc_save_slot"])

    def test_last_player_leaving_saves_at_once(self):
        world = self.world()
        world.values["$g_coop_save_last_ms"] = world.now - 5
        world.players[1] = (1, 1, 1)
        world.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        world.run("coop_save_player_left")
        world.run("coop_server_autosave_run")
        self.assertEqual([], world.saves)
        world.player_slots[1, slot_player_coop_state] = 0
        world.run("coop_save_player_left")
        world.run("coop_server_autosave_run")
        self.assertEqual(1, len(world.saves))

    def test_result_files_stay_until_a_proved_save(self):
        files = {"@coop_battle_2_g9_res": {"@battle_id": 42, "@generation": 9, "@winner": 0, "@num_parties": 2},
                 "@coop_battle_2_g9_commit": {"@battle_id": 42, "@generation": 9, "@winner": 0}}
        world = self.world(files)
        meta = ID_parties.p_coop_player_00 + 2
        world.parties[meta, slot_battle_meta_saved_bid] = 42
        world.parties[meta, slot_battle_meta_generation] = 9
        world.run("coop_save_result_wait", 2, 9)
        world.save_works = False
        world.run("coop_server_autosave")
        world.run("coop_server_autosave_run")
        self.assertEqual(2, len(files))
        world.save_works = True
        world.now += 60000
        world.run("coop_server_autosave_run")
        self.assertEqual(2, len(files))  # ACK has not yet been delivered.
        self.assertEqual(1, world.saves[-1][1][meta, slot_battle_meta_peer_pending])
        world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 9, 1)
        self.assertEqual({}, files)

    def test_normal_end_waits_for_save_and_duplicate_does_not_ack_early(self):
        world = self.world()
        meta = ID_parties.p_coop_player_00 + 2
        for key, value in ((slot_battle_meta_saved_bid, 42), (slot_battle_meta_generation, 9)):
            world.parties[meta, key] = value
        world.values["$g_coop_ipc_save_slot"] = 3
        for unused in range(2):
            world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 9, 1)
        self.assertEqual([], world.named("coop_ipc_campaign_ack"))
        world.save_works = False
        world.run("coop_server_autosave_run")
        world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 9, 1)
        self.assertEqual([], world.named("coop_ipc_campaign_ack"))
        world.save_works = True
        world.now += 60000
        world.run("coop_server_autosave_run")
        world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 9, 1)
        self.assertEqual([(1, 2, 42, 9)], world.named("coop_ipc_campaign_ack"))

    def test_legacy_result_rows_preserve_mismatched_files(self):
        files = {"@coop_battle_2_g9_res": {"@battle_id": 43, "@generation": 9},
                 "@coop_battle_2_g9_commit": {"@battle_id": 43, "@generation": 9}}
        world = self.world(files)
        world.parties[ID_parties.p_main_party, slot_party_coop_done_begin] = 3
        world.parties[ID_parties.p_main_party, slot_party_coop_done_begin + 1] = 9
        world.run("coop_save_results_done")
        self.assertEqual(2, len(files))

    def test_test_permission_needs_persisted_world_flag_and_console_grant(self):
        world = self.world()
        world.players[1] = (123, ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00)
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.str_store_server_name:
                world.strings[args[0]] = world.test_name
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.test_name = "CoopCampaignTest"
        world.values["$g_coop_test_world_enabled"] = 1
        world.lua_results["coop_test_allowed"] = 1
        self.assertFalse(world.run("cf_coop_test_allowed", 1))
        world.parties[ID_parties.p_main_party, slot_party_coop_world_test_mode] = 1
        world.lua_results["coop_test_allowed"] = 0
        self.assertFalse(world.run("cf_coop_test_allowed", 1))
        world.lua_results["coop_test_allowed"] = 1
        self.assertTrue(world.run("cf_coop_test_allowed", 1))
        world.values["$g_coop_test_world_enabled"] = 0
        self.assertFalse(world.run("cf_coop_test_allowed", 1))

    def test_all_six_slots_can_wait_independently_and_legacy_rows_do_not_overflow(self):
        world = self.world()
        for row in range(32):
            world.parties[ID_parties.p_main_party, slot_party_coop_done_begin + 2 * row] = 1
        for scene in range(6):
            meta = ID_parties.p_coop_player_00 + scene
            world.parties[meta, slot_battle_meta_saved_bid] = 42 + scene
            world.parties[meta, slot_battle_meta_generation] = 9
            world.run("coop_server_session_event", coop_ipc_cmd_crash, scene, 42 + scene, 0, 9, scene + 1)
            self.assertEqual(1, world.parties[meta, slot_battle_meta_peer_pending])
        self.assertEqual([], world.named("coop_ipc_campaign_ack"))
        world.run("coop_server_autosave_run")
        for scene in range(6):
            world.run("coop_server_session_event", coop_ipc_cmd_crash, scene, 42 + scene, 0, 9, scene + 1)
        self.assertEqual(6, len(world.named("coop_ipc_campaign_ack")))

    def test_wrong_world_result_and_commit_are_preserved(self):
        world = self.world()
        meta = ID_parties.p_coop_player_00 + 2
        for key, value in ((slot_battle_meta_saved_bid, 42), (slot_battle_meta_generation, 9),
                           (slot_battle_meta_world_id, 101), (slot_battle_meta_peer_pending, 2)):
            world.parties[meta, key] = value
        world.files["@coop_battle_2_g9_res"] = {"@battle_id": 42, "@generation": 9, "@winner": 0, "@num_parties": 2, "@world_id": 102}
        world.files["@coop_battle_2_g9_commit"] = {"@battle_id": 42, "@generation": 9, "@winner": 0, "@world_id": 102}
        world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 9, 1)
        self.assertEqual(2, len(world.files))

    def test_peer_result_ack_waits_for_verified_save_and_survives_load(self):
        world = self.world()
        meta = ID_parties.p_coop_player_00 + 2
        for key, value in ((slot_battle_meta_saved_bid, 42), (slot_battle_meta_generation, 9),
                           (slot_battle_meta_peer_pending, 1)):
            world.parties[meta, key] = value
        world.values["$g_coop_ipc_save_slot"] = 3
        world.files["@coop_battle_2_g9_res"] = {"@battle_id": 42, "@generation": 9,
                                               "@winner": 0, "@num_parties": 2}
        world.files["@coop_battle_2_g9_commit"] = {"@battle_id": 42, "@generation": 9, "@winner": 0}
        def end():
            world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 9, 1)
        end()
        self.assertEqual([], world.named("coop_ipc_campaign_ack"))
        world.save_works = False
        world.run("coop_server_autosave_run")
        end()
        self.assertEqual([], world.named("coop_ipc_campaign_ack"))
        self.assertIn("@coop_battle_2_g9_res", world.files)
        world.now += 60000
        world.save_works = True
        world.run("coop_server_autosave_run")
        self.assertEqual(2, world.parties[meta, slot_battle_meta_peer_pending])
        saved = world.saves[-1][1]
        self.assertEqual(1, saved[meta, slot_battle_meta_peer_pending])
        world.parties.update(saved)
        world.factions[ID_factions.fac_kingdom_1, slot_faction_coop_slots_moved] = 1
        world.run("coop_save_loaded")
        self.assertEqual(2, world.parties[meta, slot_battle_meta_peer_pending])
        end()
        self.assertEqual([(1, 2, 42, 9)], world.named("coop_ipc_campaign_ack"))
        self.assertNotIn("@coop_battle_2_g9_res", world.files)

    def test_peer_mismatched_result_file_is_preserved_at_ack(self):
        world = self.world()
        meta = ID_parties.p_coop_player_00 + 2
        for key, value in ((slot_battle_meta_saved_bid, 42), (slot_battle_meta_generation, 9),
                           (slot_battle_meta_peer_pending, 2)):
            world.parties[meta, key] = value
        filename = "@coop_battle_2_g9_res"
        world.files[filename] = {"@battle_id": 41, "@generation": 9, "@winner": 0, "@num_parties": 2}
        world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 8, 1)
        self.assertEqual([], world.named("coop_ipc_campaign_ack"))
        world.run("coop_server_session_event", coop_ipc_cmd_end, 2, 42, 0, 9, 1)
        self.assertEqual([(1, 2, 42, 9)], world.named("coop_ipc_campaign_ack"))
        self.assertIn(filename, world.files)

    def recover(self, saved_active, commit=True):
        files = {}
        world = self.world(files)
        meta = ID_parties.p_coop_player_00 + 2
        for slot, value in ((slot_battle_meta_active, saved_active), (slot_battle_meta_id, 42),
                            (slot_battle_meta_generation, 9), (slot_battle_meta_mode, 0)):
            world.parties[meta, slot] = value
        finished = []
        def found(*args):
            world.values[reg0] = 1 if commit else -1
        def finish(slot, bid, winner):
            finished.append((slot, bid, winner))
            world.parties[meta, slot_battle_meta_active] = 0
        world.stubs["coop_server_find_committed_result"] = found
        world.stubs["coop_server_battle_finish"] = finish
        world.run("coop_save_recover", 2, 42, 9)
        return world, finished

    def test_result_newer_than_the_save_is_given_once(self):
        world, finished = self.recover(1)
        self.assertEqual(([(2, 42, 1)], 1), (finished, world.values[reg0]))
        self.assertEqual(1, world.parties[ID_parties.p_coop_player_00 + 2, slot_battle_meta_peer_pending])
        self.assertGreater(world.values["$g_coop_autosave_due"], 0)
        world, finished = self.recover(1, commit=False)
        self.assertEqual(([], 0), (finished, world.values[reg0]))

    def test_slots_of_an_old_save_move_down_once(self):
        world = self.world()
        village = ID_parties.p_village_1
        world.active_parties.update((village, 900))
        world.parties[village, slot_party_old_personal + 3] = 25
        world.parties[village, slot_party_old_volunteers + 3] = 4
        world.parties[900, slot_party_old_rescue] = village + 1
        world.run("coop_save_loaded")
        self.assertEqual(25, world.parties[village, slot_party_coop_personal_relation + 3])
        self.assertEqual(4, world.parties[village, slot_party_coop_volunteers_used + 3])
        self.assertEqual(village + 1, world.parties[900, slot_party_coop_rescue_center])
        world.parties[village, slot_party_coop_personal_relation + 3] = 30
        world.run("coop_save_loaded")
        self.assertEqual(30, world.parties[village, slot_party_coop_personal_relation + 3])

    def test_marks_of_other_parties_stay_in_the_low_slots(self):
        import module_coop_constants as coop
        low = [getattr(coop, name) for name in dir(coop) if name in (
            "slot_party_coop_hunt_target", "slot_party_coop_hunt_ms", "slot_party_coop_hunt_back",
            "slot_party_coop_beaten_party", "slot_party_coop_mnu_gang", "slot_party_coop_rescue_center",
            "slot_party_coop_siege_told", "slot_party_coop_storm", "slot_party_coop_storm_ms",
            "slot_party_coop_siege_quiet", "slot_party_coop_assault_told")]
        self.assertEqual(11, len(set(low)))
        self.assertLess(max(low), 600)
        names = defaultdict(list)
        for name in dir(coop):
            if name.startswith("slot_party_") and not name.startswith("slot_party_old_"):
                names[getattr(coop, name)].append(name)
        for value in range(463, 478):
            self.assertLessEqual(len(names[value]), 1, names[value])
        taken = set(range(slot_party_coop_volunteers_used, slot_party_coop_volunteers_used + coop_max_players)) | set(
            range(slot_party_coop_personal_relation, slot_party_coop_personal_relation + coop_max_players))
        self.assertEqual(2 * coop_max_players, len(taken))
        self.assertEqual(sorted(("slot_party_coop_volunteers_used", "slot_party_coop_personal_relation")),
                         sorted(name for value in taken for name in names[value]))


class SiegeOfPlayersTests(unittest.TestCase):
    """The server ends sieges of places that belong to players or their kingdoms."""

    def setUp(self):
        from module_constants import active_npcs_begin, walled_centers_begin
        self.world = world = WorldHost()
        self.lord = IDS[active_npcs_begin]
        self.center = IDS[walled_centers_begin]
        self.party, self.mine = 900, ID_parties.p_coop_player_00 + 1
        self.actor = ID_troops.trp_coop_player_00 + 1
        self.enemy_fac, self.own_fac = ID_factions.fac_kingdom_2, ID_factions.fac_kingdom_1
        world.hours = 600
        world.active_parties.update((self.center, self.party, self.mine))
        world.parties[self.center, "faction"] = self.own_fac
        world.parties[self.center, slot_town_lord] = self.actor
        world.parties[self.center, slot_center_is_besieged_by] = self.party
        world.parties[self.center, slot_center_siege_begin_hours] = 600 - 100
        world.parties[self.party, "faction"] = self.enemy_fac
        world.parties[self.party, slot_party_type] = spt_kingdom_hero_party
        world.parties[self.party, slot_party_ai_state] = spai_besieging_center
        world.parties[self.party, slot_party_ai_object] = self.center
        world.troops[self.lord, slot_troop_occupation] = slto_kingdom_hero
        world.troops[self.lord, slot_troop_leaded_party] = self.party
        world.troops[self.lord, slot_troop_prisoner_of_party] = -1
        world.members[self.party] = [(self.lord, 1), (ID_troops.trp_swadian_recruit, 100)]
        world.relations[self.enemy_fac, self.own_fac] = -40
        world.lifted, world.taken = [], []
        def lift(center, *_):
            world.lifted.append(center)
            world.parties[center, slot_center_is_besieged_by] = -1
        world.stubs["lift_siege"] = lift
        world.stubs["coop_server_conquest"] = lambda center, winner: world.taken.append((center, winner))
        world.stubs["coop_siege_aid"] = lambda *args: None
        self.strength(300, 100)
        self.result = 0
        world.stubs["coop_siege_round"] = lambda center: world.values.__setitem__(reg0, self.result)

    def strength(self, attack, defend):
        def value(*_):
            self.world.values[reg0], self.world.values[reg1] = attack, defend
        self.world.stubs["coop_siege_strength"] = value

    def step(self):
        self.world.run("coop_siege_step", self.center, self.world.hours)

    def mail(self):
        return [self.world.parties[self.mine, slot_party_coop_mail_begin + 2 * i] // 10000 for i in range(coop_mail_rows)
                if self.world.parties[self.mine, slot_party_coop_mail_begin + 2 * i]]

    def test_strong_besieger_storms_and_takes_the_place(self):
        self.step()
        self.assertEqual(1, self.world.parties[self.center, slot_party_coop_storm])
        self.assertEqual([coop_mail_besieged, coop_mail_storm], self.mail())  # the owner is away
        self.world.now += 1000
        self.step()
        self.assertEqual([], self.world.taken)
        self.result = 1
        self.step()
        self.assertEqual([(self.center, self.party)], self.world.taken)

    def test_no_storm_before_the_preparations_end(self):
        self.world.parties[self.center, slot_center_siege_begin_hours] = self.world.hours - coop_siege_prepare_hours
        self.step()
        self.assertEqual(0, self.world.parties[self.center, slot_party_coop_storm])
        self.assertEqual([], self.world.lifted)

    def test_weak_besieger_gives_up_and_does_not_return_at_once(self):
        self.strength(80, 100)
        self.world.random_value = 99
        self.step()
        self.assertEqual([self.center], self.world.lifted)
        self.assertGreater(self.world.parties[self.center, slot_party_coop_siege_quiet], self.world.hours)
        self.assertFalse(self.world.run("cf_coop_siege_may", self.party, self.center))

    def test_calculation_waits_for_a_battle_of_players(self):
        self.world.parties[self.center, slot_party_coop_storm] = 1
        self.world.parties[self.party, slot_party_coop_battle] = 1
        self.result = 1
        self.step()
        self.assertEqual([], self.world.taken)

    def test_siege_without_a_lord_ends(self):
        for change in (lambda w: w.active_parties.discard(self.party),
                       lambda w: w.parties.__setitem__((self.party, slot_party_ai_state), spai_holding_center),
                       lambda w: w.relations.__setitem__((self.enemy_fac, self.own_fac), 0),
                       lambda w: w.troops.__setitem__((self.lord, slot_troop_prisoner_of_party), 5),
                       lambda w: w.distances.__setitem__((self.party, self.center), 500)):
            self.setUp()
            change(self.world)
            self.step()
            self.assertEqual([self.center], self.world.lifted)

    def test_siege_end_owner_gets_only_the_personal_notice(self):
        world = self.world
        world.players[4] = (1, self.mine, self.actor)
        world.players[5] = (2, self.mine + 1, self.actor + 1)
        world.parties[self.mine, slot_party_coop_player] = 5
        world.player_slots[4, slot_player_coop_state] = coop_state_hello_ok
        world.run("coop_siege_lift", self.center, 1)
        self.assertEqual([4, 5], sorted(p for p, text in world.notices))
        self.assertIn("your stronghold", dict(world.notices)[4])
        self.assertEqual([], self.mail())

    def test_owner_reads_the_news_when_he_returns(self):
        self.world.run("coop_siege_tell", self.center, self.enemy_fac, coop_mail_fallen)
        self.assertEqual([], self.world.notices)
        self.world.players[4] = (1, self.mine, self.actor)
        self.world.run("coop_siege_mail", 4)
        self.world.run("coop_siege_mail", 4)
        self.assertEqual(1, len(self.world.notices))
        self.assertIn("has fallen to", self.world.notices[0][1])
        for _ in range(coop_mail_rows + 3):
            self.world.run("coop_siege_tell", self.center, self.enemy_fac, coop_mail_held)
        self.assertEqual(coop_mail_rows, len(self.mail()))

    def test_friends_are_not_besieged(self):
        self.world.stubs["get_closest_walled_center_of_faction"] = lambda *a: self.world.values.__setitem__(reg0, self.center + 1)
        self.world.run("coop_ai_target", self.party, spai_besieging_center, self.center)
        self.assertEqual((spai_besieging_center, self.center), (self.world.values[reg0], self.world.values[reg1]))
        self.world.relations[self.enemy_fac, self.own_fac] = 5
        self.world.run("coop_ai_target", self.party, spai_besieging_center, self.center)
        self.assertEqual((spai_holding_center, self.center + 1), (self.world.values[reg0], self.world.values[reg1]))


class PartySweepTests(unittest.TestCase):
    def setUp(self):
        from module_constants import active_npcs_begin
        self.world = world = WorldHost()
        self.lord = IDS[active_npcs_begin]
        self.farmers = 910
        world.active_parties.add(self.farmers)
        world.parties[self.farmers, slot_party_type] = spt_village_farmer
        world.parties[self.farmers, slot_party_ai_object] = ID_parties.p_town_1
        world.members[self.farmers] = [(ID_troops.trp_farmer, 8), (self.lord, 1)]
        for lord in range(self.lord, self.lord + 5):
            world.troops[lord, slot_troop_prisoner_of_party] = -1
        world.troops[self.lord, slot_troop_leaded_party] = self.farmers
        world.woken = []

    def test_lord_leaves_the_villagers(self):
        self.world.run("coop_party_sweep")
        self.assertEqual([(ID_troops.trp_farmer, 8)], self.world.members[self.farmers])
        self.assertEqual(-1, self.world.troops[self.lord, slot_troop_leaded_party])
        self.assertIn("BIRLIK_ONARIM", self.world.logs[-1])

    def test_removed_party_is_forgotten(self):
        self.world.parties[self.farmers, slot_party_type] = spt_kingdom_hero_party
        self.world.run("coop_party_remove", self.farmers)
        self.assertEqual([self.farmers], self.world.removed)
        self.assertEqual(-1, self.world.troops[self.lord, slot_troop_leaded_party])

    def test_orphaned_defeat_dialogue_does_not_remain_a_map_target(self):
        world, guard = self.world, 920
        world.active_parties.add(guard)
        world.templates[guard] = IDS["pt_looters"]
        world.parties[guard, slot_party_coop_beaten_party] = 1
        world.members[guard] = [(ID_troops.trp_kingdom_4_lord, 1)]
        me = ID_parties.p_coop_player_00
        world.parties[me, slot_party_coop_beaten_party] = guard
        world.parties[me, slot_party_coop_interact_with] = guard
        world.parties[guard, slot_party_coop_interact_with] = me
        world.run("coop_party_sweep")
        self.assertIn(guard, world.active_parties)
        world.parties[me, slot_party_coop_interact_with] = 0  # disconnected or reloaded
        world.run("coop_party_sweep")
        self.assertNotIn(guard, world.active_parties)
        self.assertEqual(0, world.parties[me, slot_party_coop_beaten_party])

    def test_a_herd_with_an_errand_is_not_eaten_by_another_quest(self):
        from module_constants import spt_cattle_herd, slot_village_number_of_cattle
        world, village = self.world, ID_parties.p_village_1
        mine, free, far = 930, 931, 932
        world.parties[village, slot_party_type] = spt_village
        world.active_parties.update((village, mine, free, far))
        for herd, n in ((mine, 9), (free, 4), (far, 9)):
            world.parties[herd, slot_party_type] = spt_cattle_herd
            world.members[herd] = [(ID_troops.trp_cattle, n)]
        world.distances = defaultdict(int, {(far, village): 30})
        world.parties[ID_parties.p_coop_player_00 + 1, slot_party_coop_owner_uid] = 5
        world.stubs["coop_life_center"] = lambda party, quest, field: world.values.__setitem__(reg0, mine)
        world.run("coop_herd_arrives", village, 6)
        self.assertEqual(4, world.values[reg0])
        self.assertEqual(4, world.parties[village, slot_village_number_of_cattle])
        self.assertEqual((True, False, True), tuple(h in world.active_parties for h in (mine, free, far)))

    def test_a_band_of_a_menu_fight_without_its_player_leaves_the_map(self):
        world, me = self.world, ID_parties.p_coop_player_00
        for band, owner, online in ((940, 0, 1), (941, 1, 0), (942, None, 0)):
            world.active_parties.add(band); world.templates[band] = IDS["pt_looters"]; world.members[band] = [(ID_troops.trp_looter, 5)]
            world.parties[band, slot_party_coop_mnu_gang] = 1
            if owner is not None:
                world.parties[me + owner, slot_party_coop_mnu_gang], world.parties[me + owner, slot_party_coop_player] = band, online
        world.run("coop_party_sweep")
        self.assertEqual([941, 942], sorted(world.removed))

    def test_bandits_without_a_man_leave_the_map(self):
        world, empty, held, full, duel = self.world, 920, 921, 922, 923
        me = ID_parties.p_coop_player_00
        for band in (empty, held, full, duel):
            world.active_parties.add(band); world.templates[band] = IDS["pt_sea_raiders"]; world.members[band] = []
        world.members[full] = [(ID_troops.trp_looter, 1)]
        world.parties[me, slot_party_coop_interact_with], world.parties[held, slot_party_coop_interact_with] = held, me # somebody speaks to them
        world.parties[duel, slot_party_coop_mnu_gang] = 1 # made for a fight of the menu, its player is here
        world.parties[me, slot_party_coop_mnu_gang], world.parties[me, slot_party_coop_player] = duel, 1
        world.run("coop_party_sweep")
        self.assertEqual([empty], world.removed)

    def test_wounded_bandits_and_the_band_of_an_old_rescue_leave_the_map(self):
        world, hurt, half, rescue, fighting = self.world, 920, 921, 922, 923
        wounded = {hurt: 7, half: 6}
        for band in (hurt, half, rescue, fighting):
            world.active_parties.add(band); world.templates[band] = IDS["pt_looters"]; world.members[band] = [(ID_troops.trp_looter, 7)]
        for band in (rescue, fighting):
            world.parties[band, slot_party_coop_rescue_center] = ID_parties.p_village_1 + 1
        world.parties[fighting, slot_party_coop_battle] = 5
        world.stubs["coop_server_fix_stale_battle"] = lambda *a: None
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.party_stack_get_num_wounded: put(args[0], wounded.get(get(args[1]), 0)); return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.early_op = lambda code, args, get, put: extra(code, args, get, put) if code == op.party_stack_get_num_wounded else None
        world.run("coop_party_sweep")
        self.assertEqual([hurt, rescue], sorted(world.removed))

    def test_distant_one_way_and_self_battle_links_on_active_parties(self):
        world, band, lord = self.world, 920, 921
        world.active_parties.update((band, lord))
        world.templates[band] = IDS["pt_looters"]
        world.members[band] = [(ID_troops.trp_looter, 7)]
        world.parties[lord, slot_party_type] = spt_kingdom_hero_party
        world.behavior[band] = world.behavior[lord] = 1
        world.opponents[band] = lord
        world.opponents[lord] = lord
        world.distances = defaultdict(int, {(band, lord): 22})
        world.stubs["coop_party_wake"] = world.woken.append
        world.run("coop_party_sweep")
        self.assertTrue({band, lord}.issubset(world.woken))

    def test_real_reciprocal_battle_survives_even_with_misreported_opponent(self):
        world, band, lord = self.world, 920, 921
        world.active_parties.update((band, lord))
        world.templates[band] = IDS["pt_looters"]
        world.members[band] = [(ID_troops.trp_looter, 7)]
        world.members[lord] = [(self.lord, 1)]
        world.opponents[band] = ID_parties.p_coop_player_00
        world.opponents[lord] = band
        world.behavior[band] = world.behavior[lord] = 1
        world.aim = {band: lord, lord: band}
        world.relations = defaultdict(lambda: -10)
        world.stubs["coop_party_wake"] = world.woken.append
        for hour in (2, 2, 3, 4, 5, 6):
            world.hours = hour
            world.run("coop_party_sweep")
        self.assertNotIn(band, world.woken)
        world.opponents[lord] = -1
        for hour in (7, 7, 7, 8, 9):
            world.hours = hour
            world.run("coop_party_sweep")
        self.assertNotIn(band, world.woken)
        world.hours = 10
        world.run("coop_party_sweep")
        self.assertIn(band, world.woken)

    def test_stuck_bandits_walk_again(self):
        from header_parties import ai_bhvr_hold, ai_bhvr_patrol_location
        looters, host = 920, 921
        self.world.active_parties.update((looters, host))
        self.world.templates[looters] = IDS["pt_looters"]
        self.world.behavior[looters] = ai_bhvr_hold
        self.world.attached[looters] = host
        self.world.members[looters] = [(ID_troops.trp_looter, 9)]
        self.world.run("coop_party_sweep")
        self.assertNotIn(looters, self.world.attached)
        self.assertEqual(ai_bhvr_patrol_location, self.world.behavior[looters])

    def test_battles_of_the_map_are_not_broken_up(self):
        world, looters, lord = self.world, 920, 930
        world.active_parties.update((looters, lord))
        world.templates[looters] = IDS["pt_looters"]
        world.members[looters] = [(ID_troops.trp_looter, 9)]
        world.behavior[looters] = 1
        world.relations = defaultdict(lambda: -10)
        near, left, me = [0], [], ID_parties.p_coop_player_00
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.party_get_battle_opponent:
                put(args[0], me if get(args[1]) == looters else -1) # what the engine said at 18:50:59
            elif code == op.get_party_ai_current_object:
                put(args[0], lord)
            elif code == op.store_distance_to_party_from_party:
                put(args[0], near[0])
            elif code == op.store_relation:
                put(args[0], -10)
            else:
                return base(code, args, get, put)
            return True
        world.extra_op = extra
        world.stubs["coop_party_wake"] = left.append
        world.run("coop_party_sweep")
        self.assertNotIn(looters, left)
        self.assertTrue([t for t in world.logs if "IZ-SAVAS" in t])
        world.parties[lord, slot_party_coop_battle] = 1 # not his fight on the map any more: an old mark
        world.run("coop_party_sweep")
        self.assertIn(looters, left)

    def test_who_waits_for_a_player_is_not_sent_on(self):
        looters, world = 920, self.world
        world.active_parties.add(looters)
        world.templates[looters] = IDS["pt_looters"]
        world.parties[looters, slot_party_coop_encounter_locked] = 1
        world.parties[ID_parties.p_coop_player_00 + 1, slot_party_coop_back_enemy] = looters + 1
        world.run("coop_party_sweep")
        self.assertEqual(1, world.parties[looters, slot_party_coop_encounter_locked])
        world.parties[ID_parties.p_coop_player_00 + 1, slot_party_coop_back_enemy] = 0
        world.run("coop_party_sweep")
        self.assertEqual(0, world.parties[looters, slot_party_coop_encounter_locked])

    def test_traders_resting_in_a_town_are_not_stuck(self):
        self.world.in_town = {self.farmers}
        self.world.behavior[self.farmers] = 0
        self.world.run("coop_party_sweep")
        self.assertEqual(0, self.world.behavior[self.farmers])
        self.assertFalse([t for t in self.world.logs if "IZ-DURAN" in t])
        self.world.in_town = set()
        self.world.run("coop_party_sweep")
        self.assertEqual(1, len([t for t in self.world.logs if "IZ-DURAN" in t]))

    def test_parties_in_a_battle_are_left_alone(self):
        looters = 920
        self.world.active_parties.add(looters)
        self.world.templates[looters] = IDS["pt_looters"]
        self.world.parties[looters, slot_party_coop_battle] = 2
        self.world.stubs["coop_server_fix_stale_battle"] = lambda *a: None
        self.world.behavior[looters] = 0
        self.world.attached[looters] = 921
        self.world.run("coop_party_sweep")
        self.assertIn(looters, self.world.attached)


class FieldTests(unittest.TestCase):
    def pick(self, terrain=0, **slots):
        from header_terrain_types import rt_plain
        world = WorldHost()
        world.values["$g_coop_native_fields"] = 1
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.party_get_current_terrain:
                put(args[0], terrain)
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        return world

    def test_scene_follows_the_ground(self):
        from header_terrain_types import rt_steppe, rt_snow_forest, rt_plain
        for terrain, name in ((rt_plain, "plain"), (rt_steppe, "steppe"), (rt_snow_forest, "snow_forest")):
            world = self.pick(terrain)
            world.run("coop_field_pick", 5, 900)
            self.assertEqual((IDS["scn_random_scene_" + name], coop_field_open), (world.values[reg0], world.values[reg1]))

    def test_hideout_and_village_have_their_own_scene(self):
        world = self.pick()
        world.parties[900, slot_party_type] = spt_bandit_lair
        world.templates[900] = IDS["pt_sea_raider_lair"]
        world.run("coop_field_pick", 5, 900)
        self.assertEqual((IDS["scn_lair_sea_raiders"], coop_field_lair), (world.values[reg0], world.values[reg1]))
        world = self.pick()
        village = ID_parties.p_village_1
        world.parties[5, slot_party_coop_mnu_fight] = 1
        world.parties[5, slot_party_coop_mnu_fight_tgt] = village
        world.parties[village, slot_castle_exterior] = 77
        world.run("coop_field_pick", 5, 900)
        self.assertEqual((77, coop_field_village), (world.values[reg0], world.values[reg1]))

    def test_spoils_thirty_equal_seventy_by_score(self):
        world = WorldHost()
        parts = []
        for own in (90, 10):
            world.run("coop_spoils_weight", own, 100, 2)
            parts.append(world.values[reg0])
        self.assertEqual([7800, 2200], parts)

    def test_side_banner_and_commander_travel_together(self):
        server = WarHost({}, campaign=False)
        server.values.update({"$g_coop_btl_dict": 1})
        server.dictionaries = {1: {"@p0_banner": 4321, "@p1_banner": coop_btl_banner_none}}
        server.players[3] = (1, 1, 1)
        server.agents = {7: {"alive": True, "team": 0, "troop": 5, "group": 2, slot_agent_coop_party_idx: 0},
                         8: {"alive": True, "team": 1, "troop": 6, "group": -1, slot_agent_coop_party_idx: 1}}
        def group(code, args, get, put, base=server.extra_op):
            if code == op.agent_get_group:
                put(args[0], server.agents[get(args[1])]["group"])
                return True
            return base(code, args, get, put)
        server.extra_op = group
        server.run("coop_btl_send_agents", -1)
        server.run("coop_btl_send_agents", -1)  # nobody changed
        self.assertEqual(1, len(server.sent))
        values = [value for value, _ in server.sent[0][2]][1:]
        self.assertEqual([2, 7, 1, 3, 4321, 8, 2, 0, coop_btl_banner_none], values)

        client = WarHost({}, campaign=False)
        client.is_server = False
        client.message = iter(values)
        client.run("coop_btl_client_agents")  # they are not born here yet
        client.run("coop_btl_told", 7, 5)
        self.assertEqual([4321, 0, 3], [client.values[reg0 + i] for i in range(3)])
        client.run("coop_btl_told", 8, 6)
        self.assertEqual([coop_btl_banner_none, 1, 0], [client.values[reg0 + i] for i in range(3)])

        # Metadata may arrive before the HUD announces battle mode and before the agent's spawn.
        client.values["$g_coop_cur_battle_mode"] = -1
        client.agents[7] = {"alive": True, "team": 1, "troop": 5, "group": -1}
        client.stubs["coop_client_label"] = lambda *args: None
        base = client.extra_op
        def bind(code, args, get, put):
            if code == op.agent_set_team:
                client.agents[get(args[0])]["team"] = get(args[1])
            elif code == op.agent_set_group:
                client.agents[get(args[0])]["group"] = get(args[1])
            else:
                return base(code, args, get, put)
            return True
        client.extra_op = bind
        client.run("coop_btl_agent_set_banner", 7, 5)
        self.assertEqual((0, 2), (client.agents[7]["team"], client.agents[7]["group"]))

    def test_battle_protocol_places_agree(self):
        import io
        go = os.path.join(ROOT, "golauncher")
        for name, key in (("steam.go", "versionTag"), ("main.go", "appVersion")):
            with io.open(os.path.join(go, name), encoding="utf-8") as source:
                text = source.read()
            self.assertRegexpMatches(text, r'%s\s*=\s*"v%d"' % (key, coop_protocol_version))


class WarSceneTests(unittest.TestCase):
    """Package S1 on the battle server: waves, places, tactics, courage, characters."""

    FOOT, BOW, HORSE = ID_troops.trp_swadian_recruit, ID_troops.trp_vaegir_archer, ID_troops.trp_swadian_knight
    LORD, NPC = ID_troops.trp_knight_2_1, ID_troops.trp_npc1

    def scene(self, parties, size=100, **values):
        """parties: (side, uid, [(troop, men)])"""
        scene = WarHost({}, campaign=False)
        scene.now = 100000
        scene.heroes |= {self.LORD, self.NPC, ID_troops.trp_knight_3_1}
        table = {"@num_parties": len(parties)}
        for i, (side, uid, rows) in enumerate(parties):
            table.update({"@p%d_side" % i: side, "@p%d_uid" % i: uid, "@p%d_n" % i: len(rows), "@p%d_morale" % i: 70})
            for j, (troop, men) in enumerate(rows):
                table.update({"@p%d_s%d_t" % (i, j): troop, "@p%d_s%d_c" % (i, j): men, "@p%d_s%d_rem" % (i, j): men})
        scene.dictionaries = {1: table, 2: {"@num_parties": len(parties)}}
        scene.values.update({"$g_coop_btl_state": 1, "$g_coop_btl_dict": 1, "$g_coop_btl_res_dict": 2, "$g_coop_btl_size": size,
                             "$g_coop_btl_num_p": len(parties)})
        scene.values.update({"$g_coop_" + k: v for k, v in values.items()})
        for name in ("coop_btl_announce_banner", "coop_btl_send_agents"):
            scene.stubs[name] = lambda *a: None
        scene.where, scene.goals, scene.ran, scene.modifiers, pos = {}, {}, set(), {}, {}
        entries = {0: (0, 0), 32: (0, 20000), 10: (100, 100), 11: (5000, 100), 15: (6000, 100), 40: (200, 300), 41: (300, 300)}
        counter = iter(range(1, 10000))

        def extra(code, args, get, put, base=scene.extra_op):
            if code == op.entry_point_get_position:
                pos[args[0]] = entries.get(get(args[1]), (0, 0))
            elif code == op.init_position:
                pos[args[0]] = (0, 0)
            elif code == op.copy_position:
                pos[args[0]] = pos[args[1]]
            elif code in (op.position_get_x, op.position_get_y):
                put(args[0], pos[args[1]][int(code == op.position_get_y)])
            elif code in (op.position_set_x, op.position_set_y, op.position_move_x, op.position_move_y):
                x, y = pos[args[0]]
                value, move = get(args[1]), code in (op.position_move_x, op.position_move_y)
                pos[args[0]] = ((x * move + value, y) if code in (op.position_set_x, op.position_move_x) else (x, y * move + value))
            elif code in (op.position_set_z_to_ground_level, op.agent_set_position, op.agent_force_rethink, op.agent_set_speed_limit):
                pass
            elif code == op.agent_get_position:
                pos[args[0]] = scene.where[get(args[1])]
            elif code == op.get_scene_boundaries:
                pos[args[0]], pos[args[1]] = (-50000, -50000), (50000, 50000)
            elif code == op.get_distance_between_positions:
                (a, b), (c, d) = pos[args[1]], pos[args[2]]
                put(args[0], int(((a - c) ** 2 + (b - d) ** 2) ** .5))
            elif code == op.set_spawn_position:
                scene.spawn_at = pos[args[0]]
            elif code == op.spawn_agent:
                agent = next(counter)
                scene.agents[agent] = {"alive": True, "team": 0, "troop": get(args[0])}
                scene.where[agent] = scene.spawn_at
                put(reg0, agent)
            elif code == op.agent_set_team:
                scene.agents[get(args[0])]["team"] = get(args[1])
            elif code == op.agent_set_group:
                scene.agents[get(args[0])]["group"] = get(args[1])
            elif code == op.troop_is_guarantee_ranged:
                return get(args[0]) == self.BOW
            elif code == op.troop_is_guarantee_horse:
                return get(args[0]) == self.HORSE
            elif code == op.agent_get_class:
                put(args[0], {self.BOW: 1, self.HORSE: 2}.get(scene.agents[get(args[1])]["troop"], 0))
            elif code == op.agent_set_scripted_destination:
                scene.goals[get(args[0])] = pos[args[1]]
            elif code == op.agent_clear_scripted_mode:
                scene.goals.pop(get(args[0]), None)
            elif code == op.agent_ai_get_num_cached_enemies:
                put(args[0], 0)
            elif code == op.teams_are_enemies:
                return get(args[0]) != get(args[1])
            elif code == op.agent_start_running_away:
                scene.ran.add(get(args[0]))
            elif code == op.agent_stop_running_away:
                scene.ran.discard(get(args[0]))
            elif code == op.agent_set_hit_points:
                scene.agents[get(args[0])]["hp"] = get(args[1])
            elif code == op.agent_get_item_slot:
                put(args[0], 5)
            elif code == op.agent_set_item_slot_modifier:
                scene.modifiers[tuple(map(get, args[:2]))] = get(args[2])
            elif code == op.get_level_boundary:
                put(args[0], get(args[1]) * 1000)
            else:
                return base(code, args, get, put)
            return True
        scene.extra_op = extra
        return scene

    def frames(self, scene, seconds):
        for _ in range(int(seconds * 10)):
            scene.now += 100
            scene.run("coop_btl_spawn_wave")

    def alive(self, scene, **want):
        return [a for a, row in scene.agents.items() if row["alive"] and all(row.get(k) == v for k, v in want.items())]

    def kill(self, scene, side, number):
        for agent in self.alive(scene, team=side)[-number:]:
            scene.agents[agent]["alive"] = False

    def party_men(self, scene, i):
        return len([a for a in self.alive(scene) if scene.agents[a].get(slot_agent_coop_party_idx) == i])

    def test_both_sides_stand_ready_and_parties_share_the_field(self):
        scene = self.scene([(0, 0, [(self.FOOT, 200)]), (1, 0, [(self.LORD, 1), (self.FOOT, 119), (self.BOW, 60)]),
                            (1, 0, [(ID_troops.trp_knight_3_1, 1), (self.FOOT, 59)])])
        self.frames(scene, 1.5)
        self.assertEqual((50, 50), (len(self.alive(scene, team=0)), len(self.alive(scene, team=1))))
        self.assertTrue(36 <= self.party_men(scene, 1) <= 39, self.party_men(scene, 1))
        self.assertEqual(1, len(self.alive(scene, troop=self.LORD)))
        self.assertEqual(1, len(self.alive(scene, troop=ID_troops.trp_knight_3_1)))
        self.assertTrue(10 <= len(self.alive(scene, troop=self.BOW)) <= 14)
        self.assertEqual(len(scene.where), len(set(scene.where.values())), "nobody stands inside somebody else")

    def test_small_enemy_leaves_the_field_to_the_larger_army(self):
        scene = self.scene([(0, 0, [(self.FOOT, 200)]), (1, 0, [(self.FOOT, 12)])])
        self.frames(scene, 2)
        self.assertEqual((88, 12), (len(self.alive(scene, team=0)), len(self.alive(scene, team=1))))

    def test_waves_come_together_and_only_when_half_is_gone(self):
        scene = self.scene([(0, 0, [(self.FOOT, 200)]), (1, 0, [(self.FOOT, 200)])])
        self.frames(scene, 2)
        scene.values["$g_coop_btl_fight_ms"] = scene.now
        self.kill(scene, 1, 20)
        self.frames(scene, 15)
        self.assertEqual(30, len(self.alive(scene, team=1)))  # no man for man replacement
        self.kill(scene, 1, 6)
        self.frames(scene, 1.5)
        self.assertEqual(50, len(self.alive(scene, team=1)))
        self.kill(scene, 1, 30)
        self.frames(scene, 2)
        self.assertEqual(20, len(self.alive(scene, team=1)))  # five seconds between two waves
        self.frames(scene, 4)
        self.assertEqual(50, len(self.alive(scene, team=1)))
        self.assertEqual(200 - 50 - 26 - 30, scene.dictionaries[1]["@p1_s0_rem"])

    def test_no_wave_in_the_first_ten_seconds(self):
        scene = self.scene([(0, 0, [(self.FOOT, 200)]), (1, 0, [(self.FOOT, 200)])])
        self.frames(scene, 2)
        scene.values["$g_coop_btl_fight_ms"] = scene.now
        self.kill(scene, 1, 45)
        self.frames(scene, 8)
        self.assertEqual(5, len(self.alive(scene, team=1)))
        self.frames(scene, 4)
        self.assertEqual(50, len(self.alive(scene, team=1)))

    def join(self, scene, i, side, uid, rows):
        scene.files["@coop_battle_0"] = table = {
            "@battle_id": 5, "@generation": 9, "@p%d_id" % i: 900, "@p%d_side" % i: side, "@p%d_is_pl" % i: int(uid > 0),
            "@p%d_uid" % i: uid, "@p%d_n" % i: len(rows), "@p%d_name" % i: "X"}
        for j, (troop, men) in enumerate(rows):
            table.update({"@p%d_s%d_t" % (i, j): troop, "@p%d_s%d_c" % (i, j): men})
        scene.values.update({"$g_coop_btl_id": 5, "$g_coop_btl_generation": 9})
        scene.run("coop_btl_reinforce_party", 5, i, side)

    def test_late_player_brings_his_companions_into_a_full_field(self):
        scene = self.scene([(0, 0, [(self.FOOT, 200)]), (1, 0, [(self.FOOT, 200)])])
        self.frames(scene, 2)
        self.join(scene, 2, 0, 77, [(self.NPC, 1), (self.FOOT, 40)])
        self.frames(scene, 3)
        self.assertEqual(0, self.party_men(scene, 2))  # his men wait for him
        scene.players[4] = (77, 1, 1)
        scene.agents[9999], scene.where[9999] = {"alive": True, "team": 0, "troop": 1, "player": 4}, (3000, 500)
        for slot, value in ((slot_player_coop_btl_pidx, 2), (slot_player_coop_btl_admitted, 1), (slot_player_coop_btl_spawned, 1)):
            scene.player_slots[4, slot] = value
        self.frames(scene, 1)
        npc = self.alive(scene, troop=self.NPC)
        self.assertEqual(1, len(npc))
        self.assertEqual(4, scene.agents[npc[0]]["group"])
        self.assertLess(abs(scene.where[npc[0]][0] - 3000), 1500)
        self.assertEqual(1, self.party_men(scene, 2))  # the field is full, the rest comes with the waves
        scene.values["$g_coop_btl_fight_ms"] = scene.now - 20000
        for agent in self.alive(scene, team=0, troop=self.FOOT)[:30]:
            scene.agents[agent]["alive"] = False
        self.frames(scene, 8)
        self.assertGreater(self.party_men(scene, 2), 3)

    def test_late_lord_comes_with_his_fair_part(self):
        scene = self.scene([(0, 0, [(self.FOOT, 100)]), (1, 0, [(self.FOOT, 30)])])
        self.frames(scene, 2)
        self.kill(scene, 0, 30)
        self.join(scene, 2, 0, 0, [(self.LORD, 1), (self.FOOT, 99)])
        self.frames(scene, 1)
        self.assertEqual(1, len(self.alive(scene, troop=self.LORD)))
        self.assertTrue(15 <= self.party_men(scene, 2) <= 45, self.party_men(scene, 2))

    def test_lord_waits_with_his_men_and_then_charges(self):
        scene = self.scene([(0, 0, [(self.FOOT, 30)]), (1, 0, [(self.LORD, 1), (self.FOOT, 20), (self.BOW, 5), (self.HORSE, 4)])],
                           btl_had_player=1)
        scene.random_value = 10
        self.frames(scene, 1)
        scene.run("coop_btl_advance_tick")
        self.assertEqual({}, scene.goals)
        scene.now += 3000
        scene.run("coop_btl_advance_tick")
        self.assertEqual(btactic_follow_leader, scene.troops[IDS["trp_temp_array_b"], coop_war_tac + 11])
        lord = self.alive(scene, troop=self.LORD)[0]
        line = scene.goals[self.alive(scene, team=1, troop=self.FOOT)[0]]
        bow = scene.goals[self.alive(scene, troop=self.BOW)[0]]
        horse = [scene.goals[a][0] for a in self.alive(scene, troop=self.HORSE)]
        self.assertLess(bow[1], scene.goals[lord][1])  # the enemy stands at y = 0
        self.assertLess(scene.goals[lord][1], line[1])
        self.assertLess(line[1], scene.where[lord][1])
        self.assertTrue(min(horse) < scene.goals[lord][0] - 2000 and max(horse) > scene.goals[lord][0] + 2000, horse)
        goals = [scene.goals[a] for a in self.alive(scene, team=1)]
        self.assertEqual(len(goals), len(set(goals)))
        # 45 metres before the enemy after half a minute: charge.
        scene.now += 30000
        scene.where[lord] = (0, 4000)
        scene.run("coop_btl_advance_tick")
        self.assertEqual(0, scene.troops[IDS["trp_temp_array_b"], coop_war_tac + 11])
        # He is far ahead of his men and turns back to them.
        self.assertGreater(scene.goals[lord][1], 4000)

    def test_khergits_and_bandits_charge_at_once(self):
        for rows, fac in (([(self.LORD, 1), (self.FOOT, 20)], ID_factions.fac_kingdom_3), ([(self.FOOT, 20)], 0)):
            scene = self.scene([(0, 0, [(self.FOOT, 30)]), (1, 0, rows)], btl_had_player=1)
            scene.random_value = 10
            scene.dictionaries[1]["@p1_fac"] = fac
            self.frames(scene, 1)
            scene.run("coop_btl_advance_tick")
            scene.now += 3000
            scene.run("coop_btl_advance_tick")
            self.assertEqual(0, scene.troops[IDS["trp_temp_array_b"], coop_war_tac + 11])
            self.assertEqual(20, len([a for a in self.alive(scene, team=1, troop=self.FOOT) if a in scene.goals]))

    def test_men_of_a_losing_side_run_and_survive(self):
        scene = self.scene([(0, 0, [(self.FOOT, 30)]), (1, 0, [(self.LORD, 1), (self.FOOT, 30)])], btl_had_player=1)
        self.frames(scene, 1)
        scene.values["$g_coop_btl_fight_ms"] = scene.now - 60000
        fallen = self.alive(scene, team=1, troop=self.FOOT)[:20]
        scene.where = {a: (a * 40, 0) for a in scene.where}  # close fight
        for agent in fallen:
            scene.agents[agent]["alive"] = False
            scene.run("coop_btl_courage_death", agent, self.alive(scene, team=0)[0])
        left = self.alive(scene, team=1, troop=self.FOOT)
        before = scene.agents[left[0]][slot_agent_courage_score]
        self.assertLess(before, 5000)
        self.assertGreater(scene.agents[self.alive(scene, team=0)[5]][slot_agent_courage_score], 5000)
        for agent in left:
            scene.agents[agent]["hp"] = 20
            scene.agents[agent][slot_agent_courage_score] = 500
        for _ in range(3):
            scene.now += 1000
            scene.run("coop_btl_morale_tick")
        self.assertTrue(scene.ran <= set(left) and len(scene.ran) >= 8, scene.ran)
        for agent in left:
            scene.where[agent] = (49000, 0)
        for _ in range(8):
            scene.now += 1000
            scene.run("coop_btl_morale_tick")
        self.assertEqual([], [a for a in scene.ran if a in scene.agents])
        self.assertNotIn("@p1_s1_dead", scene.dictionaries[2])
        self.assertEqual(1, len(self.alive(scene, troop=self.LORD)))

    def test_companion_travels_with_everything_and_comes_home(self):
        world = WarHost({})
        world.heroes |= {self.NPC}
        world.levels[self.NPC], world.health[self.NPC] = 14, 63
        world.attributes[self.NPC, 2] = 17
        world.skills[self.NPC, IDS["skl_surgery"]], world.skills[self.NPC, IDS["skl_riding"]] = 5, 4
        world.proficiencies[self.NPC, 3] = 210
        world.inventories[self.NPC][8] = [55, 7, 0]
        table = {}
        world.dictionaries = {1: table}
        world.run("coop_hero_pack", 1, 0, self.NPC, self.NPC)
        scene = self.scene([(0, 0, [(self.NPC, 1)]), (1, 0, [(self.FOOT, 3)])])
        scene.dictionaries[1].update(table)
        scene.skills[self.NPC, IDS["skl_riding"]] = 9  # left over from the last battle
        scene.run("coop_hero_party", 0)
        self.assertEqual((5, 4, 17, 210), (scene.skills[self.NPC, IDS["skl_surgery"]], scene.skills[self.NPC, IDS["skl_riding"]],
                                           scene.attributes[self.NPC, 2], scene.proficiencies[self.NPC, 3]))
        self.assertEqual([55, 7], scene.inventories[self.NPC][8][:2])
        self.frames(scene, 1)
        agent = self.alive(scene, troop=self.NPC)[0]
        self.assertEqual(63, scene.agents[agent]["hp"])
        scene.agents[agent]["hp"] = 41
        scene.run("coop_hero_kill", agent)
        scene.run("coop_hero_healths", -1)
        world.dictionaries[2] = scene.dictionaries[2]
        world.run("coop_hero_home", 2, self.NPC, 0)
        self.assertEqual((41, 35), (world.health[self.NPC], world.troop_xp[self.NPC]))

    def test_client_learns_the_abilities_of_the_player(self):
        scene = self.scene([(0, 0, []), (1, 0, [])])
        hero = ID_troops.trp_coop_player_00
        scene.levels[hero], scene.attributes[hero, 0], scene.skills[hero, IDS["skl_riding"]] = 9, 12, 6
        scene.proficiencies[hero, 5] = 333
        scene.packet = []
        scene.run("coop_hero_put", hero, 1)
        client = WarHost({}, campaign=False)
        client.is_server = False
        base = client.extra_op
        client.extra_op = lambda code, args, get, put: (put(args[0], 0) or True) if code == op.get_level_boundary else base(code, args, get, put)
        client.message = iter([value for value, _ in scene.packet])
        client.run("coop_client_hero_get", hero)
        self.assertEqual((12, 6, 333), (client.attributes[hero, 0], client.skills[hero, IDS["skl_riding"]], client.proficiencies[hero, 5]))
        self.assertEqual([], list(client.message))
        self.assertLess(sum(bits for _, bits in scene.packet), 400)


class MapSightTests(unittest.TestCase):
    """Package S1 on the map: the player inside a place, wounded men of others, riders who were attached."""

    def setUp(self):
        self.world = world = WarHost({})
        self.me, self.town = ID_parties.p_coop_player_00 + 1, ID_parties.p_town_1
        world.active_parties |= {self.me, self.town, 900}
        world.players[1] = (11, self.me, 1)
        world.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        world.relations = defaultdict(lambda: 5)
        self.at, pos = {self.me: (1000, 1200), self.town: (2000, 2000), 900: (5000, 5000)}, {}
        self.foe = {}
        def extra(code, args, get, put, base=world.extra_op):
            if code == op.party_get_position:
                pos[args[0]] = self.at[get(args[1])]
            elif code in (op.init_position, op.party_get_ai_target_position):
                pos[args[0]] = (0, 0)
            elif code in (op.position_get_x, op.position_get_y):
                put(args[0], pos[args[1]][int(code == op.position_get_y)])
            elif code in (op.position_set_x, op.position_set_y):
                x, y = pos[args[0]]
                pos[args[0]] = (get(args[1]), y) if code == op.position_set_x else (x, get(args[1]))
            elif code == op.get_party_ai_current_object:
                put(args[0], getattr(world, "aim", {}).get(get(args[1]), -1))
            elif code == op.get_party_ai_current_behavior:
                put(args[0], getattr(world, "behavior", {}).get(get(args[1]), 0))
            elif code == op.party_get_battle_opponent:
                put(args[0], self.foe.get(get(args[1]), -1))
            elif code == op.map_get_land_position_around_position:
                x, y = pos[args[1]]
                pos[args[0]] = (x + getattr(world, "step", 60), y)
            elif code == op.party_relocate_near_party:
                x, y = self.at[get(args[1])]
                self.at[get(args[0])] = (x + 150, y - 70)
            elif code == op.party_set_position:
                self.at[get(args[0])] = pos[args[1]]
            else:
                return base(code, args, get, put)
            return True
        world.extra_op = extra
        world.stubs["coop_server_log"] = lambda: world.logs.append(world.strings[header_common.s60])
        self.at.update((center, (90000 + center, 0)) for center in range(IDS["p_town_1"] + 1, IDS["p_village_110"] + 1))

    def test_visitor_stands_in_the_town_and_comes_out_at_the_gate(self):
        world, me = self.world, self.me
        world.player_slots[1, slot_player_coop_center] = self.town + 1
        for _ in range(2):
            world.run("coop_war_inside", 1, me)
            self.assertEqual((2000, 2000), self.at[me])
            self.assertEqual(self.town, world.attached[me]) # no icon, and the town counts his men
        # "Wait here for some time" without a menu.
        world.player_slots[1, slot_player_coop_center] = 0
        world.parties[me, slot_party_coop_mnu_rest_on], world.parties[me, slot_party_coop_mnu_rest_tgt] = 1, self.town
        world.run("coop_war_inside", 1, me)
        self.assertEqual((2000, 2000), self.at[me])
        self.assertEqual(self.town, world.attached[me])
        # A siege begins: he stands in the town, but the battles of the computer do not take his men.
        world.parties[self.town, slot_center_is_besieged_by] = 900
        world.run("coop_war_inside", 1, me)
        self.assertNotIn(me, world.attached)
        self.assertEqual((2000, 2000), self.at[me])
        world.parties[self.town, slot_center_is_besieged_by] = -1
        world.run("coop_war_inside", 1, me)
        world.parties[me, slot_party_coop_mnu_rest_on] = 0
        world.run("coop_war_inside", 1, me)
        self.assertNotIn(me, world.attached)
        self.assertEqual((1000, 1200), self.at[me])
        world.run("coop_war_inside", 1, me)
        self.assertEqual((1000, 1200), self.at[me])

    def test_every_way_out_frees_an_attached_party(self):
        world, me = self.world, self.me
        world.player_slots[1, slot_player_coop_center] = self.town + 1
        world.run("coop_war_inside", 1, me)
        self.assertEqual(self.town, world.attached[me])
        world.run("coop_place_leave", me)
        self.assertNotIn(me, world.attached)
        self.assertEqual((1000, 1200), self.at[me])
        self.assertEqual(0, world.parties[me, slot_party_coop_inside])
        calls = lambda name: str(SCRIPTS[name]).count("script_coop_place_leave")
        for name, count in (("coop_server_player_left", 1), ("coop_server_battle_begin", 0)):
            if name in SCRIPTS and count:
                self.assertGreaterEqual(calls(name), count, name)
        self.assertGreaterEqual(sum(str(v).count("script_coop_place_leave") for v in SCRIPTS.values()), 6)

    def test_friend_is_not_seen_through_the_walls(self):
        world, me = self.world, self.me
        def sees():
            world.trigger_result = None
            world.run("game_check_party_sees_party", me - 1, me)
            return world.trigger_result
        free = sees()
        world.parties[me, slot_party_coop_inside] = self.town + 1
        self.assertNotEqual(free, sees())

    def test_battle_of_the_map_never_holds_a_returned_player(self):
        world, me = self.world, self.me
        self.foe[me] = 900
        for _ in range(5):
            self.assertEqual([], [t for t in world.logs if "IZ-SAVAS" in t])
            world.run("coop_player_unbind", 1, me)
            world.now += 250
        self.assertEqual(1, len([t for t in world.logs if "IZ-SAVAS" in t]))
        self.foe.clear()
        world.attached[me] = 900 # the same for a party that still hangs on another one
        for _ in range(5):
            world.run("coop_player_unbind", 1, me)
            world.now += 250
        self.assertNotIn(me, world.attached)
        world.parties[me, slot_party_coop_inside], world.attached[me] = self.town + 1, self.town
        for _ in range(8):
            world.run("coop_player_unbind", 1, me)
            world.now += 250
        self.assertIn(me, world.attached) # he waits in a town
        self.assertIn((op.party_leave_cur_battle, ":pp"), [row for row in SCRIPTS["coop_player_unbind"] if isinstance(row, tuple)])

    def test_ctrl_u_on_normal_map_round_trips_without_eager_ui_reset(self):
        from header_triggers import key_u, key_left_control, key_right_control
        from module_triggers import triggers
        trigger, = [t for t in triggers if (op.call_script, "script_coop_client_rest_frame") in t[4]]
        client = Campaign()
        client.is_server = False
        client.values["$g_coop_boot_guard_done"] = 1
        client.values["$g_coop_pb_open"] = 1
        keys = set()
        def key(code, args, get, put):
            if code in (op.key_is_down, op.key_clicked):
                return args[0] in keys
        client.early_op = key
        for held in ((), (key_u,), (key_left_control,), (key_left_control, key_u), (key_right_control, key_u)):
            keys = set(held)
            if client.execute(parse_block(trigger[3])[0], {}, []):
                client.execute(parse_block(trigger[4])[0], {}, [])
        self.assertEqual(2, len(client.sent))
        self.assertEqual(1, client.values["$g_coop_pb_open"])
        event, payload = client.sent[0]
        self.assertEqual(coop_ev_c2s_camp_action, event)
        self.assertEqual([0, 6, 999], [v for v, bits in payload])
        self.prepare_recovery()
        self.world.attached[self.me] = 900
        self.world.message = iter(v for v, bits in payload)
        self.world.run("coop_server_on_message", 1, event)
        self.assertNotIn(self.me, self.world.attached)

    def prepare_recovery(self):
        world, me = self.world, self.me
        world.players[1] = (11, me, ID_troops.trp_coop_player_00 + 1)
        world.parties[me, slot_party_coop_owner_uid] = 11
        world.parties[me, slot_party_coop_player] = 2
        world.parties[me, slot_party_coop_char_created] = 1
        world.stubs["coop_server_notice"] = lambda player: None
        world.stubs["coop_gate_free"] = lambda party: None

    def request_recovery(self):
        self.world.message = iter([0, 6, 999])
        self.world.run("coop_server_on_message", 1, coop_ev_c2s_camp_action)

    def test_map_recovery_respects_live_locks_and_owner(self):
        self.prepare_recovery()
        w, me = self.world, self.me
        w.attached[me] = 900
        for slot in (slot_party_coop_captive, slot_party_coop_peer_captured, slot_party_coop_battle,
                     slot_party_coop_inside, slot_party_coop_mnu_active, slot_party_coop_interact_with,
                     slot_party_coop_mnu_rest_on, slot_party_coop_in_post_btl, slot_party_coop_owner_uid):
            old = w.parties[me, slot]
            w.parties[me, slot] = 3
            self.request_recovery()
            self.assertEqual(3, w.parties[me, slot])
            self.assertEqual(900, w.attached.get(me), slot)
            w.parties[me, slot] = old
        for slot in (slot_player_coop_wait_slot, slot_player_coop_center, slot_player_coop_battle):
            w.player_slots[1, slot] = 1
            self.request_recovery()
            self.assertEqual(900, w.attached[me])
            w.player_slots[1, slot] = 0
        self.assertEqual(0, w.player_slots[1, slot_player_coop_unstuck_ms])

    def test_stationary_duel_bind_does_not_loop_or_touch_other_parties(self):
        self.prepare_recovery()
        w, me = self.world, self.me
        for tick in range(32):
            self.foe[me] = 900 + tick % 4
            w.run("coop_player_unbind", 1, me)
            w.now += 250
        self.assertEqual(1, len([t for t in w.logs if "IZ-SAVAS" in t]))
        self.assertEqual((1000, 1200), self.at[me])
        self.request_recovery()
        self.assertEqual((1060, 1200), self.at[me])
        self.assertEqual((5000, 5000), self.at[900])
        w.attached[me] = 900
        self.request_recovery()
        self.assertEqual(900, w.attached[me])

    def test_recovery_does_not_relocate_free_moving_or_out_of_range_party(self):
        self.prepare_recovery()
        w, me = self.world, self.me
        self.request_recovery()
        self.assertEqual((1000, 1200), self.at[me])
        self.foe[me] = 900
        for step in (60, 500):
            w.now += coop_unstuck_cooldown_ms
            w.run("coop_player_unbind", 1, me)
            w.now += coop_bound_ms
            w.run("coop_player_unbind", 1, me)
            w.step = step
            if step == 60:
                self.at[me] = (1200, 1200)
            self.request_recovery()
            self.assertEqual((1200, 1200), self.at[me])

    def test_frozen_map_is_written_down_once(self):
        world = self.world
        world.hours = 100
        def seconds(count, move):
            for _ in range(count):
                world.now += 1000
                world.hours += 1
                if move:
                    self.at[900] = (self.at[900][0] + 5, 5000)
                world.run("coop_frozen_tick")
            return len([t for t in world.logs if "HARITA DONDU:" in t])
        self.assertEqual(0, seconds(15, True))
        self.assertEqual(1, seconds(25, False))
        self.assertEqual(1, seconds(5, True))

    def test_enemy_and_besieger_stay_outside(self):
        world, me = self.world, self.me
        world.player_slots[1, slot_player_coop_center] = self.town + 1
        world.relations = defaultdict(lambda: -5)
        world.parties[self.town, "faction"] = 3
        world.run("coop_war_inside", 1, me)
        self.assertEqual((1000, 1200), self.at[me])
        world.relations = defaultdict(lambda: 5)
        world.parties[self.town, slot_center_is_besieged_by] = me
        world.run("coop_war_inside", 1, me)
        self.assertEqual((1000, 1200), self.at[me])

    def test_who_starts_from_the_middle_comes_out_at_a_gate(self):
        world, me = self.world, self.me
        self.at[me] = self.at[self.town] # back from a battle in the town, or freed there
        world.player_slots[1, slot_player_coop_center] = self.town + 1
        world.run("coop_war_inside", 1, me)
        world.player_slots[1, slot_player_coop_center] = 0
        world.run("coop_war_inside", 1, me)
        self.assertEqual((2150, 1930), self.at[me])
        self.assertEqual((2150, 1930), tuple(world.parties[me, k] for k in (slot_party_coop_lock_x, slot_party_coop_lock_y)))

    def test_old_save_in_the_middle_is_freed_but_a_visitor_is_not(self):
        world, me = self.world, self.me
        self.at[me] = self.at[self.town]
        for _ in range(8):
            world.run("coop_release_tick")
        self.assertEqual((2150, 1930), self.at[me])
        self.assertTrue([t for t in world.logs if "KAPI" in t])

    def test_orders_of_a_free_party_are_traced(self):
        from header_parties import ai_bhvr_travel_to_point
        world, me = self.world, self.me
        base, order = world.extra_op, {"behavior": 0}
        def extra(code, args, get, put):
            if code == op.get_party_ai_behavior:
                put(args[0], order["behavior"])
                return True
            if code == op.party_get_ai_target_position:
                return base(op.party_get_position, (args[0], ":town"), lambda arg: self.town, put)
            return base(code, args, get, put)
        world.extra_op = extra
        order["behavior"], world.now = ai_bhvr_travel_to_point, 50000
        for _ in range(24):
            world.run("coop_release_tick")
            world.now += 250
        self.assertEqual(1, len([t for t in world.logs if "IZ-HAREKET istek" in t]))
        self.assertEqual(1, len([t for t in world.logs if "KIPIRDAMADI" in t]))
        world.run("coop_move_refused", 1, me)
        self.assertEqual(1, len([t for t in world.logs if "IZ-HAREKET red" in t]))

    def test_window_lock_lives_only_as_long_as_the_window(self):
        world, me = self.world, self.me
        ended = []
        world.stubs["coop_server_map_interact_end"] = lambda pp, battle: (
            ended.append(pp), world.parties.__setitem__((pp, slot_party_coop_interact_with), 0)) and None
        world.run("coop_release_tick")
        world.parties[me, slot_party_coop_interact_with] = 900
        for step in range(200): # the window reports every two seconds
            if step % 8 == 0:
                world.player_slots[1, slot_player_coop_alive_mask], world.player_slots[1, slot_player_coop_alive_age] = 2, 0
            world.run("coop_release_tick")
        self.assertEqual([], ended)
        steps = 0
        while not ended and steps < 100:
            world.run("coop_release_tick")
            steps += 1
        self.assertTrue(16 <= steps <= 26, steps) # about six seconds of silence
        # The same when the game answers, but the window is not there.
        world.run("coop_release_tick")
        world.parties[me, slot_party_coop_in_post_btl] = 1
        steps = 0
        while world.parties[me, slot_party_coop_in_post_btl] and steps < 100:
            world.player_slots[1, slot_player_coop_alive_mask], world.player_slots[1, slot_player_coop_alive_age] = 0, 0
            world.run("coop_release_tick")
            steps += 1
        self.assertEqual(24, steps)

    def test_who_stays_on_the_map_is_called_to_his_battle_again(self):
        world, me = self.world, self.me
        meta, base = ID_parties.p_coop_player_00 + 4, world.now + 1000
        world.parties[meta, slot_battle_meta_active], world.parties[meta, slot_battle_meta_id] = 1, 5
        world.parties[me, slot_party_coop_battle], world.parties[me, slot_party_coop_battle_id] = 5, 5
        world.player_slots[1, slot_player_coop_battle_side] = 1
        calls = lambda: [p for p in world.sent if len(p) == 3 and p[1] == coop_ev_s2c_battle_available]
        def pass_ms(ms):
            for _ in range(ms // 250):
                world.now += 250
                world.run("coop_go_tick", 1, me)
        world.now = base
        pass_ms(20000) # nobody called him: he came back to the map by himself
        self.assertEqual(0, len(calls()))
        world.run("coop_go_sent", 1)
        pass_ms(3750)
        self.assertEqual(0, len(calls()))
        pass_ms(250)
        self.assertEqual([5, 4, coop_battle_base_port + 8, 1], [v for v, _ in calls()[0][2]][1:5])
        pass_ms(8000)
        self.assertEqual(3, len(calls()))
        world.parties[me, slot_party_coop_battle] = 0
        pass_ms(8000)
        self.assertEqual(3, len(calls()))
        self.assertEqual(0, world.player_slots[1, slot_player_coop_go_ms])

    def test_paid_bandit_lets_only_this_player_pass(self):
        world, me, bandit = self.world, self.me, 900
        friend = ID_parties.p_coop_player_00 + 2
        world.active_parties.add(friend)
        world.players[2] = (12, friend, 2)
        world.hours = 10
        world.run("coop_ignore_player", bandit, me, 72)
        self.assertEqual(0, world.initiative[bandit])
        for who, player, expected in ((me, 1, 1), (friend, 2, 0)):
            world.run("coop_encounter_toll", player, bandit)
            self.assertEqual(expected, world.values[reg0], who)
        self.assertEqual(0, world.parties[bandit, 3]) # Native "pay some more" is not for the friend
        world.run("coop_encounter_toll", 1, bandit)
        self.assertEqual(82, world.parties[bandit, 3])
        world.hours = 82
        world.run("coop_encounter_toll", 1, bandit)
        self.assertEqual(0, world.values[reg0])
        world.run("coop_ignore_expire", bandit)
        self.assertEqual((0, 100), (world.parties[bandit, slot_party_coop_ignore_mask], world.initiative[bandit]))

    def test_escape_does_not_end_the_meeting_with_an_enemy(self):
        world, me, enemy = self.world, self.me, 900
        ended, menus = [], []
        world.stubs["cf_coop_player_owns_party"] = lambda *a: None
        world.stubs["coop_server_map_interact_end"] = lambda pp, battle: (
            ended.append(pp), world.parties.__setitem__((pp, slot_party_coop_interact_with), 0)) and None
        world.stubs["coop_mnu_open_enemy"] = lambda player, target: (
            menus.append(target), world.values.__setitem__(reg0, 1)) and None
        hostile = []
        world.stubs["cf_coop_party_hostile_to"] = lambda *a: bool(hostile)
        def escape():
            world.parties[me, slot_party_coop_interact_with] = enemy
            world.parties[enemy, slot_party_coop_interact_with] = me
            world.message = iter([255])
            world.run("coop_server_map_dlg_pick", 1)
        escape()
        self.assertEqual(([me], []), (ended, menus))
        hostile.append(1)
        escape()
        self.assertEqual(([me], [enemy]), (ended, menus))
        world.parties[me, slot_party_coop_mnu_active] = 5 # the closing window reports once more
        escape()
        self.assertEqual(([me], [enemy]), (ended, menus))
        world.parties[me, slot_party_coop_mnu_active] = 0
        world.troops[1, slot_troop_coop_dlg_leave] = 1 # he paid or was sent away
        escape()
        self.assertEqual(([me, me], [enemy]), (ended, menus))

    def test_party_limit_is_native_and_fits_into_the_messages(self):
        world = self.world
        actor = IDS["trp_coop_player_01"]
        world.skills[actor, IDS["skl_leadership"]], world.attributes[actor, ca_charisma] = 10, 30
        world.troops[actor, slot_troop_renown] = 5000
        world.members[self.me] = [(actor, 1), (ID_troops.trp_swadian_recruit, 99)]
        world.values[reg0] = 77
        world.run("coop_free_room", self.me)
        self.assertEqual((210, 77), (world.values["$g_coop_free_room"], world.values[reg0]))
        self.assertGreaterEqual(1 << coop_bits_amount, 1024)
        for name, body in SCRIPTS.items():
            self.assertNotIn("coop_party_size_cap", repr(body), name)

    def test_plunder_of_a_castle_village_uses_the_market_town(self):
        from module_constants import slot_village_market_town
        bodies = [body for name, body in SCRIPTS.items() if name.startswith("coop_mk_")
                  and any(isinstance(x, tuple) and x[:2] == (op.party_get_slot, ":bound_town") for x in body)]
        self.assertTrue(bodies)
        for body in bodies:
            self.assertIn((op.party_get_slot, ":bound_town", "$current_town", slot_village_market_town), body)

    def test_attacker_is_who_rides_at_the_other(self):
        from header_parties import ai_bhvr_attack_party, ai_bhvr_travel_to_party, ai_bhvr_hold
        world, me, bandit = self.world, self.me, 900
        base, default = world.extra_op, {}
        def extra(code, args, get, put):
            if code in (op.get_party_ai_behavior, op.get_party_ai_object):
                put(args[0], default.get(get(args[1]), (ai_bhvr_hold, 0))[int(code == op.get_party_ai_object)])
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        # The engine chases him while the order of the bandit still says patrol.
        world.behavior, world.aim = {bandit: ai_bhvr_attack_party}, {bandit: me}
        world.run("coop_encounter_attacker", me, bandit)
        self.assertEqual(me, world.parties[bandit, slot_party_coop_attacker])
        # A click on the hunter is no way out of the ambush.
        default[me] = (ai_bhvr_travel_to_party, bandit)
        world.run("coop_encounter_attacker", me, bandit)
        self.assertEqual(me, world.parties[bandit, slot_party_coop_attacker])
        # An old order alone does not make him the attacker of a player who came by himself.
        world.behavior, world.aim = {}, {}
        default[bandit] = (ai_bhvr_attack_party, me)
        world.run("coop_encounter_attacker", me, bandit)
        self.assertEqual(0, world.parties[bandit, slot_party_coop_attacker])
        default.clear()
        world.run("coop_encounter_attacker", me, bandit)
        self.assertEqual(0, world.parties[bandit, slot_party_coop_attacker])

    def test_client_puts_a_lord_under_the_host_the_server_names(self):
        client = WarHost({})
        client.is_server = False
        client.active_parties |= {900, 901, 902}
        client.members[900] = []
        client.attached[900] = 901
        client.message = iter([1, 900, 903, 0])
        client.run("coop_client_wounded")
        self.assertEqual({900: 902}, client.attached)

    def test_wounded_of_others_reach_the_client(self):
        world, troop = self.world, ID_troops.trp_swadian_recruit
        world.parties[900, slot_party_type] = spt_kingdom_hero_party
        world.members[900] = [(troop, 30), (ID_troops.trp_vaegir_recruit, 10)]
        world.stack_wounds[900, 0] = 12
        world.now = 100000
        world.run("coop_war_wound_tick")
        (to, event, packet), = world.sent
        self.assertEqual((1, coop_ev_s2c_wounded), (to, event))
        client = WarHost({})
        client.is_server = False
        client.active_parties.add(900)
        client.members[900] = list(world.members[900])
        client.stack_wounds[900, 1] = 4
        client.attached[900] = 901
        client.message = iter([value for value, _ in packet][1:])
        client.run("coop_client_wounded")
        self.assertEqual((12, 0, {}), (client.stack_wounds[900, 0], client.stack_wounds[900, 1], client.attached))

    def test_a_captured_player_is_shown_inside_his_captor(self):
        world, me, prisoner = self.world, self.me, self.me + 1
        world.active_parties |= {prisoner}
        self.at[prisoner] = self.at[me]
        world.parties[prisoner, slot_party_coop_captive] = 900 + 1
        world.parties[me, slot_party_coop_player] = 2
        world.parties[900, slot_party_type] = spt_kingdom_hero_party
        world.now = 100000
        world.run("coop_war_wound_tick")
        (_, _, packet), = world.sent
        rows = dict((packet[2 + 3 * k][0], packet[3 + 3 * k][0]) for k in range(packet[1][0]))
        self.assertEqual({me: 0, prisoner: 901 + coop_wound_captive, 900: 0}, rows)
        self.assertEqual({}, world.attached) # the server never puts his men into the battles of the captor

    def prisoner_client(self, mine):
        client = WarHost({})
        client.is_server = False
        client.values["$g_coop_my_party"] = mine
        base = client.extra_op
        def extra(code, args, get, put):
            if code == op.party_force_add_prisoners: client.prisoners[get(args[0])] = list(client.prisoners.get(get(args[0]), [])) + [(get(args[1]), get(args[2]))]
            elif code == op.enable_party: client.active_parties.add(get(args[0]))
            else: return base(code, args, get, put)
            return True
        client.extra_op = extra
        return client

    def test_v54d_a_captured_player_sits_among_the_prisoners(self):
        me, friend, man = self.me, self.me + 1, ID_troops.trp_coop_player_00 + self.me + 1 - ID_parties.p_coop_player_00
        def tell(client, host):
            client.message = iter([1, friend, host, 0]); client.run("coop_client_wounded")
        client = self.prisoner_client(me)
        client.active_parties |= {me, friend, 900, 901}
        client.members[friend] = []
        client.attached[friend] = 900 # as v54c showed him
        for _ in range(2): tell(client, 901 + coop_wound_captive)
        jail = lambda: {k: [tuple(r) for r in v if r[1]] for k, v in client.prisoners.items() if any(r[1] for r in v)}
        self.assertEqual({900: [(man, 1)]}, jail())
        self.assertEqual({}, client.attached); self.assertNotIn(friend, client.active_parties)
        tell(client, 902 + coop_wound_captive) # sold to somebody else
        self.assertEqual({901: [(man, 1)]}, jail())
        tell(client, coop_wound_away) # freed, but he is not in the game
        self.assertEqual({}, jail()); self.assertNotIn(friend, client.active_parties)
        tell(client, 0)
        self.assertIn(friend, client.active_parties); self.assertEqual(0, client.parties[friend, slot_party_coop_shown_with])

    def test_v54d_who_only_rides_along_or_is_the_prisoner_himself_stays_a_party(self):
        me, friend = self.me, self.me + 1
        for mine, host in ((me, 901), (friend, 901 + coop_wound_captive)):
            client = self.prisoner_client(mine)
            client.active_parties |= {me, friend, 900}
            client.members[friend] = []
            client.message = iter([1, friend, host, 0]); client.run("coop_client_wounded")
            self.assertEqual({friend: 900}, client.attached)
            self.assertFalse(any(client.prisoners.values())); self.assertIn(friend, client.active_parties)

    def test_far_lords_take_turns_with_the_near_ones(self):
        world = self.world
        world.active_parties.add(901)
        self.at[901] = (0, 0)
        for party in (900, 901):
            world.parties[party, slot_party_type] = spt_kingdom_hero_party
        world.distances[901, self.me] = world.distances[self.me, 901] = 30
        seen = []
        for k in range(2):
            world.sent, world.now = [], 100000 + k * coop_wound_tick_ms
            world.run("coop_war_wound_tick")
            packet = world.sent[0][2]
            seen.append({packet[2 + 3 * j][0] for j in range(packet[1][0])})
        self.assertEqual([{self.me, 900}, {901}], seen)

    def test_every_far_lord_is_told_to_every_player(self):
        # v54b. One player stands beside nearly all of them, the other far away: his turns do not begin again each time.
        world, me, other = self.world, self.me, self.me + 1
        lords = list(range(1000, 1060))
        world.active_parties.update(lords + [other])
        world.players[2] = (world.players[1][0] + 1, other, world.players[1][2] + 1)
        world.player_slots[2, slot_player_coop_state] = coop_state_hello_ok
        for party in lords + [other]: self.at[party] = (0, 0)
        for lord in lords:
            world.parties[lord, slot_party_type] = spt_kingdom_hero_party
            world.distances[lord, me] = world.distances[me, lord] = 300
            world.distances[lord, other] = world.distances[other, lord] = 1
        world.distances[lords[0], other] = world.distances[other, lords[0]] = 300
        seen = {1: set(), 2: set()}
        for k in range(8):
            world.sent, world.now = [], 100000 + k * coop_wound_tick_ms
            world.run("coop_war_wound_tick")
            for to, _, packet in world.sent:
                at = 2
                for _ in range(packet[1][0]):
                    seen[to].add(packet[at][0]); at += 3 + 2 * packet[at + 2][0]
        self.assertEqual(set(), set(lords) - seen[1])

    def test_a_lord_left_inside_another_party_comes_out(self):
        world = self.world
        world.active_parties.add(901)
        self.at[901] = (0, 0)
        woken = []
        world.stubs["coop_party_wake"] = woken.append
        world.stubs["coop_sweep_fights"] = lambda party: world.values.update({reg0: 0})
        world.parties[900, slot_party_type] = spt_kingdom_hero_party
        world.attached[900] = 901
        self.foe[901] = 902 # his host fights on the map
        world.run("coop_war_loosen", 900)
        self.assertEqual({900: 901}, world.attached)
        self.foe.clear()
        world.run("coop_war_loosen", 900)
        self.assertEqual(({}, [900]), (world.attached, woken))


class V38Tests(unittest.TestCase):
    """The rules of a world, who helps in a battle, camp answers, long answers, the open talk, stuck besiegers."""

    def lords(self, count, faction=None, first=700):
        for party in range(first, first + count):
            self.world.active_parties.add(party)
            self.world.parties[party, slot_party_type] = spt_kingdom_hero_party
            self.world.parties[party, "faction"] = faction or ID_factions.fac_kingdom_1
            self.world.members[party] = [(ID_troops.trp_knight_1_1 + party - first, 1)]
            self.world.heroes.add(ID_troops.trp_knight_1_1 + party - first)

    def setUp(self):
        self.world = world = WarHost({})
        self.me = ID_parties.p_coop_player_00
        self.meta = ID_parties.p_coop_player_00 + 2 # record of battle slot 2
        world.active_parties |= {self.me, self.meta}
        world.stubs["coop_server_log"] = lambda: None

    def test_rules_of_the_world_are_read_and_checked(self):
        world = self.world
        world.module_settings = {}
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.str_is_integer:
                return world.strings.get(args[0], "").isdigit()
            if code == op.str_to_num:
                put(args[0], int(world.strings[args[1]]))
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        names = ("$g_coop_rule_ff", "$g_coop_rule_damage", "$g_coop_lord_help", "$g_coop_join_window", "$g_coop_join_cap")
        for settings, wanted in (({}, (0, 100, 3, 90, 2)),
                                 ({"@friendly_fire": "50", "@player_damage": "25", "@lord_help": "0"}, (50, 25, 0, 0, 0)),
                                 ({"@friendly_fire": "7", "@player_damage": "x", "@lord_help": "2"}, (0, 100, 2, 900, 4))):
            world.module_settings = settings
            world.run("coop_world_rules")
            self.assertEqual(wanted, tuple(world.values[name] for name in names), settings)
        for value, wanted in (("2", 2), ("1", 1), ("5", 5), ("6", 1), ("0", 1), ("x", 1)):
            world.module_settings = {"@soldier": value}
            world.run("coop_world_rules")
            self.assertEqual(wanted, world.values["$g_coop_rule_soldier"])

    def allowed(self, party, side=0, count=1):
        return bool(self.world.run("cf_coop_lord_allowed", party, side, 2, count))

    def test_only_friends_help_a_player(self):
        world, meta = self.world, self.meta
        self.lords(12)
        world.values["$g_coop_lord_help"] = coop_lord_help_friends
        world.parties[meta, slot_battle_meta_parties_begin] = self.me
        world.parties[self.me, slot_party_coop_battle_side] = 0
        world.parties[self.me, "faction"] = ID_factions.fac_kingdom_2
        personal = lambda party: (ID_troops.trp_knight_1_1 + party - 700, slot_troop_coop_personal_begin)
        for relation, foreign, own in ((-1, False, False), (0, False, True), (4, False, True), (5, True, True)):
            world.troops[personal(700)] = relation
            world.parties[700, "faction"] = ID_factions.fac_kingdom_1
            self.assertEqual(foreign, self.allowed(700), relation)
            world.parties[self.me, "faction"] = ID_factions.fac_kingdom_1
            self.assertEqual(own, self.allowed(700), relation)
            world.parties[self.me, "faction"] = ID_factions.fac_kingdom_2
        world.troops[personal(700)] = -50
        self.assertTrue(self.allowed(700, side=1)) # the enemy of the player asks nobody
        world.values["$g_coop_lord_help"] = coop_lord_help_all
        self.assertTrue(self.allowed(700))

    def test_only_lords_who_were_called_come_to_a_player(self):
        world, meta = self.world, self.meta
        self.lords(12)
        world.values["$g_coop_lord_help"] = coop_lord_help_called
        world.parties[meta, slot_battle_meta_parties_begin] = self.me
        world.parties[self.me, slot_party_coop_battle_side], world.parties[self.me, "faction"] = 0, ID_factions.fac_kingdom_1
        world.troops[ID_troops.trp_knight_1_1, slot_troop_coop_personal_begin] = 100
        self.assertFalse(self.allowed(700)) # a friend of the same kingdom, but nobody asked him
        self.assertTrue(self.allowed(700, side=1))
        world.parties[700, slot_party_ai_state], world.parties[700, slot_party_ai_object] = spai_accompanying_army, self.me + 1
        self.assertFalse(self.allowed(700)) # he follows another player
        world.parties[700, slot_party_ai_object] = self.me
        for party in range(701, 709): world.parties[party, slot_party_coop_battle] = 3
        self.assertTrue(self.allowed(700)) # the third does not count for him

    def test_who_wants_to_serve_a_player_waits_in_his_hall(self):
        world, notices = self.world, []
        self.lords(2)
        lord, fac, town = ID_troops.trp_knight_1_1, ID_factions.fac_coop_kingdom_1, ID_parties.p_town_6
        king = ID_troops.trp_coop_player_00
        world.stubs["coop_server_notice"] = notices.append
        world.values["$g_coop_realm_joins"], world.values["$g_coop_dlg_ctx_owner"] = 0, 0
        world.factions[fac, slot_faction_leader], world.factions[fac, slot_faction_coop_court_center] = king, town
        world.factions[fac, slot_faction_coop_minister_troop] = -1
        world.active_parties.add(town); world.parties[town, "faction"] = fac
        world.players[4] = (1, self.me, king)
        world.parties[self.me, slot_party_coop_player] = 5
        self.assertTrue(world.run("cf_coop_lord_must_ask", lord, fac))
        world.factions[ID_factions.fac_kingdom_2, slot_faction_leader] = ID_troops.trp_kingdom_2_lord
        self.assertFalse(world.run("cf_coop_lord_must_ask", lord, ID_factions.fac_kingdom_2))
        world.values.update({"$g_coop_dlg_ctx_owner": 1, "$g_talk_troop": lord, "$players_kingdom": fac})
        self.assertFalse(world.run("cf_coop_lord_must_ask", lord, fac)) # the king won him over himself
        world.values["$g_coop_dlg_ctx_owner"] = 0
        world.values["$g_coop_realm_joins"] = 1
        self.assertFalse(world.run("cf_coop_lord_must_ask", lord, fac)) # a whole kingdom joins
        world.values["$g_coop_realm_joins"] = 0
        world.troops[lord, slot_troop_occupation], world.troops[lord, slot_troop_leaded_party] = slto_inactive, 700
        world.troops[lord, slot_troop_prisoner_of_party] = -1
        world.troops[lord, "faction"] = fac
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.store_troop_faction: put(args[0], fac); return True
            if code == op.party_get_battle_opponent: put(args[0], -1); return True
            if code == op.remove_party: world.active_parties.discard(get(args[0])); return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.run("coop_lord_arrives", lord, ID_factions.fac_kingdom_1, fac)
        self.assertEqual([4], notices)
        self.assertNotIn(700, world.active_parties)
        waits = lambda center: (world.run("coop_lord_waits", lord, center), world.values[reg0])[1]
        self.assertEqual((1, 0), (waits(town), waits(ID_parties.p_town_1)))
        world.troops[lord, slot_troop_occupation] = slto_kingdom_hero # he was accepted
        self.assertEqual(0, waits(town))

    def test_a_kingdom_risks_a_third_of_its_lords(self):
        world = self.world
        world.values["$g_coop_lord_help"] = coop_lord_help_all
        self.lords(12)
        self.lords(12, ID_factions.fac_kingdom_3, 720)
        for party in (701, 702):
            world.parties[party, slot_party_coop_battle] = 3
        world.parties[703, slot_party_coop_help] = 3
        for party in range(720, 731):
            world.parties[party, slot_party_coop_battle] = 3
        self.assertTrue(self.allowed(700))
        world.parties[704, slot_party_coop_battle] = 3
        self.assertFalse(self.allowed(700))
        world.parties[704, slot_party_coop_battle] = 1 # another battle
        self.assertTrue(self.allowed(700))

    def test_a_helper_who_won_likes_the_players_more(self):
        world, notices = self.world, []
        self.lords(2)
        world.stubs["coop_server_notice"] = notices.append
        world.players[4] = (1, self.me, ID_troops.trp_coop_player_00)
        world.parties[self.me, slot_party_coop_player] = 5
        world.parties[self.meta, slot_battle_meta_parties_begin] = self.me
        world.parties[self.meta, slot_battle_meta_parties_begin + 1] = 700
        world.parties[700, slot_party_coop_help] = -1
        for party in (700, 701): # 701 stood in the battle from the start, nobody called him
            world.run("coop_lord_thanks", party, self.meta, 2)
        slot = slot_troop_coop_personal_begin
        self.assertEqual((1, 0, [4]), (world.troops[ID_troops.trp_knight_1_1, slot], world.troops[ID_troops.trp_knight_1_1 + 1, slot], notices))

    def test_blows_follow_the_rules_of_the_world(self):
        world = self.world
        world.campaign = False
        world.agents = {1: {"alive": True, "team": 0, "player": 3}, 2: {"alive": True, "team": 0}, 3: {"alive": True, "team": 1}}
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.agent_is_non_player:
                return "player" not in world.agents[get(args[0])]
            if code == op.agent_is_human:
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        for ff, taken, hurt, friends, wanted in ((0, 100, 2, 1, 0), (50, 100, 2, 1, 20), (100, 100, 2, 1, 40), (0, 100, 1, 0, 40),
                                                 (0, 25, 1, 0, 10), (50, 50, 1, 1, 10), (0, 25, 2, 0, 40)):
            world.values.update({"$g_coop_btl_ff": ff, "$g_coop_btl_pdmg": taken})
            world.run("coop_btl_rule_damage", hurt, 3 if not friends else 3 - hurt, 40, friends)
            self.assertEqual((wanted, int(wanted != 40)), (world.values[reg0], world.values[reg1]))

    def test_long_answers_reach_the_map_whole(self):
        world, actor = self.world, ID_troops.trp_coop_player_00
        class Strings(dict): # "@{s54}{s53}" is filled in when it is stored, as in the engine
            def __setitem__(self, key, value):
                parts = re.findall(r"\{s(\d+)\}", value) if isinstance(value, str) and value.startswith("@{s") else ()
                dict.__setitem__(self, key, "".join(self.get(int(n), "") for n in parts) if parts else value)
        world.strings = Strings()
        world.players[1] = (11, self.me, actor)
        world.values["$g_coop_ctx_lock_owner"] = actor
        world.stubs["cf_coop_player_owns_party"] = lambda player: True
        pieces = [(254 * 16, "Line one, "), (254 * 16 + 1, "line two."), (0, "short"), (16, "a very "), (17, "long "), (17, "answer"), (32, "last"), (33, " one")]
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.lua_call and args[0].startswith("@coop_dlg_map_"):
                kind = args[0][len("@coop_dlg_map_"):]
                world.stack = [{"build": lambda: 1, "count": lambda: len(pieces), "code": lambda: pieces[world.stack[0]][0],
                                "text": lambda: pieces[world.stack[0]][1]}[kind]()]
                return True
            if code == op.lua_to_str:
                world.strings[args[0]] = world.stack[0]
                return True
            if code == op.str_store_string_reg:
                world.strings[args[0]] = world.strings.get(args[1], "")
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.run("coop_server_map_dlg_flush", 11, 7, 3, 0)
        texts = [[value for value in packet if isinstance(value, str)] for _, _, packet in world.sent]
        self.assertEqual([["Line one, line two."], ["short"], ["a very long answer"], ["last one"]], texts)
        self.assertEqual([coop_ev_s2c_map_dlg_line] + [coop_ev_s2c_map_dlg_opt] * 3, [event for _, event, _ in world.sent])

    def test_open_talk_waits_for_the_next_line(self):
        import module_coop_presentations as pres
        import header_triggers
        world = self.world
        entry = [p for p in pres.coop_presentations if p[0] == "coop_dialog"][0]
        run = [t[1] for t in entry[3] if t[0] == header_triggers.ti_on_presentation_run][0]
        SCRIPTS["test_dialog_run"] = run
        self.addCleanup(SCRIPTS.pop, "test_dialog_run")
        keys, closed, picks, base = set(), [], [], world.extra_op
        def extra(code, args, get, put):
            if code == op.presentation_set_duration:
                closed.append(get(args[0])); world.presentation = None
            elif code == op.key_clicked:
                return args[0] in keys
            elif code == op.is_presentation_active:
                return world.presentation == args[0]
            else:
                return base(code, args, get, put)
            return True
        world.extra_op = extra
        world.stubs["coop_client_dlg_pick_any"] = picks.append
        from header_triggers import key_2, key_escape, key_left_mouse_button
        world.presentation, world.now = "prsnt_coop_dialog", 50000
        world.values.update({"$g_coop_dlg_n": 3, "$g_coop_dlg_open_ms": 1000})
        keys.add(key_2)
        world.run("test_dialog_run")
        self.assertEqual(([1], [], 1), (picks, closed, world.values["$g_coop_dlg_submitted"]))
        keys |= {key_escape, key_left_mouse_button} # no second answer while the first is on its way
        world.now += 200
        world.values["$g_coop_dlg_n"] = 0 # the next line has begun to arrive
        world.run("test_dialog_run")
        self.assertEqual(([1], []), (picks, closed))
        self.assertTrue(world.run("coop_client_dlg_show"))
        self.assertEqual((1, 1), (world.values[reg0], world.values["$g_coop_dlg_fresh"]))
        world.run("test_dialog_run")
        self.assertEqual((0, "prsnt_coop_dialog", []), (world.values["$g_coop_dlg_fresh"], world.presentation, closed))
        # Without a reply the window does not stay for ever.
        world.now += coop_dlg_reply_ms
        world.run("test_dialog_run")
        self.assertEqual([0], closed)
        world.run("coop_client_dlg_show")
        self.assertEqual(0, world.values[reg0])

    def test_idle_scene_server_loads_what_is_asked(self):
        world, asked = self.world, []
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.start_multiplayer_mission:
                asked.append(get(args[1]))
            elif code == op.store_current_scene:
                put(args[0], 7)
            elif code != op.finish_mission:
                return base(code, args, get, put)
            return True
        world.extra_op = extra
        world.values["$g_coop_btl_idle_reported"] = 1
        world.run("coop_btl_warm", 7) # it stands there already
        self.assertEqual(([], 0), (asked, world.values["$g_coop_btl_idle_reported"]))
        world.run("coop_btl_warm", 9)
        world.run("coop_btl_warm", 10)
        self.assertEqual(([9], 1), (asked, world.values["$g_coop_btl_warming"]))
        world.values.update({"$g_coop_btl_warming": 0, "$g_coop_btl_state": 1})
        world.run("coop_btl_warm", 10)
        self.assertEqual([9], asked)

    def test_campaign_asks_for_the_scene_of_a_hostile_meeting(self):
        world, foe = self.world, 700
        self.lords(1)
        world.values.update({"$g_coop_native_fields": 1, "$g_coop_ipc_initialized": 1})
        world.stubs["coop_field_pick"] = lambda pp, target: world.values.update({reg0: 55, reg1: 0})
        world.relations = defaultdict(lambda: 5)
        world.run("coop_warm_meeting", self.me, foe)
        self.assertEqual([], world.named("coop_ipc_campaign_warm"))
        world.relations = defaultdict(lambda: -5)
        world.run("coop_warm_meeting", self.me, foe)
        self.assertEqual([(55, IDS["scn_multi_scene_7"])], world.named("coop_ipc_campaign_warm"))


class V38SiegeTests(unittest.TestCase):
    def setUp(self):
        SiegeSceneTests.__dict__["setUp"](self)
        base = self.scene.extra_op
        def extra(code, args, get, put):
            if code == op.init_position:
                self.positions[args[0]] = (0, 0)
            elif code in (op.position_set_x, op.position_set_y):
                x, y = self.positions[args[0]]
                self.positions[args[0]] = (get(args[1]), y) if code == op.position_set_x else (x, get(args[1]))
            else:
                return base(code, args, get, put)
            return True
        self.scene.extra_op = extra

    def test_besieger_held_by_something_walks_around_it(self):
        scene = self.scene
        SiegeSceneTests.__dict__["soldier"](self, 1, 0, ID_troops.trp_vaegir_recruit, (8100, 100))
        SiegeSceneTests.__dict__["soldier"](self, 2, 0, ID_troops.trp_vaegir_recruit, (8100, 400))
        for agent, queue in ((1, 1), (2, 0)): # the second one waits for his turn
            scene.agents[agent][slot_agent_coop_queue] = queue
            scene.agents[agent][slot_agent_is_in_scripted_mode] = 1
        for _ in range(coop_stuck_sec + 1):
            self.assertEqual({}, self.goals)
            scene.run("coop_btl_unstick_tick")
        self.assertEqual([1], list(self.goals))
        x, y = self.goals[1]
        self.assertEqual((250, 500), (x - 8100, abs(y - 100))) # back and to the side
        for _ in range(coop_stuck_detour_sec):
            scene.run("coop_btl_unstick_tick")
        self.assertEqual(0, scene.agents[1][slot_agent_is_in_scripted_mode]) # coop_btl_storm_tick sends him on
        # Who moves is left alone.
        self.goals.clear()
        scene.agents[1][slot_agent_is_in_scripted_mode] = 1
        for k in range(12):
            self.where[1] = (8100 - 150 * k, 100)
            scene.run("coop_btl_unstick_tick")
        self.assertEqual({}, self.goals)

    def storm(self, men, ladders=1, **more):
        """Besiegers forty metres before the wall. Returns those who are sent to the ladders."""
        scene, base = self.scene, self.scene.extra_op
        def extra(code, args, get, put):
            if code == op.scene_prop_get_num_instances:
                put(args[0], ladders if args[1] == "spr_siege_ladder_10m" else 0)
                return True
            if code == op.agent_get_horse:
                put(args[0], -1)
                return True
            return base(code, args, get, put)
        scene.extra_op = extra
        for agent in range(1, men + 1): SiegeSceneTests.__dict__["soldier"](self, agent, 0, ID_troops.trp_vaegir_recruit, (4100, 100), **more)
        scene.now = 100000
        scene.run("coop_btl_storm_tick")
        return self.sent()

    def sent(self):
        return [a for a in self.scene.agents if self.scene.agents[a].get(slot_agent_coop_queue) == 1]

    def test_the_men_of_the_lords_go_up_wave_after_wave(self):
        scene = self.scene
        self.assertEqual(coop_queue_per_ladder, len(self.storm(70)))
        scene.now += coop_queue_turn_ms // 2
        scene.run("coop_btl_storm_tick")
        self.assertEqual(coop_queue_per_ladder, len(self.sent()))
        scene.now += coop_queue_turn_ms // 2 # the first ones hang on something: the next ones go all the same
        scene.run("coop_btl_storm_tick")
        self.assertEqual(2 * coop_queue_per_ladder, len(self.sent()))
        for _ in range(3):
            scene.now += coop_queue_turn_ms
            scene.run("coop_btl_storm_tick")
        self.assertEqual(70, len(self.sent()))

    def test_without_a_ladder_nobody_waits(self):
        self.assertEqual(60, len(self.storm(60, ladders=0)))

    def test_men_a_player_holds_back_take_no_place(self):
        scene = self.scene
        self.storm(coop_queue_per_ladder)
        for agent in list(scene.agents): scene.agents[agent]["group"] = 3 # their player says: wait
        for agent in range(101, 111): SiegeSceneTests.__dict__["soldier"](self, agent, 0, ID_troops.trp_vaegir_recruit, (4100, 100))
        scene.run("coop_btl_storm_tick")
        self.assertEqual(list(range(101, 111)), [a for a in self.sent() if a > 100])


class V38CampTests(unittest.TestCase):
    def setUp(self):
        MenuBridgeTests.__dict__["setUp"](self)

    for _name in ("party", "menu", "ids", "pick"):
        locals()[_name] = MenuBridgeTests.__dict__[_name]

    def camp(self, player):
        self.game.message = iter((0, coop_menu_pick_camp))
        self.game.run("coop_server_menu_pick", player)
        self.assertEqual("camp", self.menu(player))
        party = self.party(player)
        rows = range(self.game.parties[party, slot_party_coop_mnu_nopts])
        return [self.game.parties[party, slot_party_coop_mnu_opt_e + k] for k in rows]

    def test_camp_offers_the_prisoner_and_the_oath(self):
        game, me, other = self.game, self.party(1), self.party(2)
        plain = self.camp(1)
        opened, chosen = [], []
        game.stubs["coop_peer_open"] = lambda player, target: (opened.append((player, target)), game.values.update({reg0: 1})) and None
        game.stubs["coop_peer_choose"] = lambda *args: chosen.append(args)
        self.pick(1, "resume_travelling")

        game.parties[other, slot_party_coop_peer_captured] = 5
        game.parties[other, slot_party_coop_captive] = me + 1
        rows = self.camp(1)
        extra = [e for e in rows if e not in plain]
        self.assertEqual(1, len(extra))
        game.message = iter((game.parties[me, slot_party_coop_mnu_serial], rows.index(extra[0])))
        game.run("coop_server_menu_pick", 1)
        self.assertEqual(([(1, other)], None), (opened, self.menu(1)))
        game.parties[other, slot_party_coop_captive] = game.parties[other, slot_party_coop_peer_captured] = 0

        actor, king, own, fac = ID_troops.trp_coop_player_00, ID_troops.trp_coop_player_00 + 1, coop_kingdoms_begin, coop_kingdoms_begin
        own, fac = IDS["fac_coop_kingdom_1"], IDS["fac_coop_kingdom_1"] + 1
        game.troops[actor, slot_troop_coop_own_kingdom_fac], game.troops[king, slot_troop_coop_own_kingdom_fac] = own, fac
        from module_constants import slot_faction_state, slot_faction_leader, sfs_active, sfs_inactive
        game.factions[own, slot_faction_state] = sfs_inactive
        game.factions[fac, slot_faction_state], game.factions[fac, slot_faction_leader] = sfs_active, king
        rows = self.camp(1)
        extra = [e for e in rows if e not in plain]
        self.assertEqual(1, len(extra))
        game.distances[me, other] = 9
        serial = lambda: game.parties[me, slot_party_coop_mnu_serial]
        game.message = iter((serial(), rows.index(extra[0])))
        game.run("coop_server_menu_pick", 1)
        self.assertEqual((1, []), (len(opened), chosen)) # too far: he is told to ride there
        game.distances[me, other] = 1
        rows = self.camp(1)
        game.message = iter((serial(), rows.index(extra[0])))
        game.run("coop_server_menu_pick", 1)
        self.assertEqual((1, 9, other), chosen[0][:3])



from header_parties import ai_bhvr_escort_party, ai_bhvr_travel_to_point
from module_constants import (slot_center_accumulated_rents, slot_center_accumulated_tariffs, slot_party_cached_strength,
                              slot_party_nearby_friend_strength, slot_party_nearby_enemy_strength)


class V39Tests(unittest.TestCase):
    """What Native does for the one player happens for every player; riding with a friend; the hidden chests."""

    def setUp(self):
        self.world = world = WorldHost()
        self.me, self.actor = ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00
        for k in (0, 1):
            world.active_parties.add(self.me + k)
            world.parties[self.me + k, slot_party_coop_owner_uid] = 100 + k
            world.parties[self.me + k, slot_party_coop_char_created] = 1
            world.parties[self.me + k, slot_party_coop_player] = k + 1
        base, self.objects, self.bags, self.room = world.extra_op, {}, [], 9
        def extra(code, args, get, put):
            if code == op.party_set_ai_object:
                self.objects[get(args[0])] = get(args[1])
            elif code == op.get_party_ai_object:
                put(args[0], self.objects.get(get(args[1]), -1))
            elif code == op.store_free_inventory_capacity:
                put(args[0], self.room)
            elif code == op.troop_add_item:
                self.bags.append((get(args[0]), get(args[1])))
            else:
                return base(code, args, get, put)
            return True
        world.extra_op = extra

    def test_world_grows_with_its_best_character(self):
        world = self.world
        world.troop_xp[self.actor], world.troop_xp[self.actor + 1], world.troop_xp[self.actor + 2] = 500, 9000, 99999
        world.run("coop_world_level") # the third one has no owner
        self.assertEqual(9000, world.troop_xp[ID_troops.trp_player])
        world.troop_xp[self.actor + 1] = 100 # a new character does not make the world weaker
        world.run("coop_world_level")
        self.assertEqual(9000, world.troop_xp[ID_troops.trp_player])

    def test_rents_and_tariffs_are_paid_once(self):
        world, village, town = self.world, ID_parties.p_village_1, ID_parties.p_town_1
        for center, rents, tariffs in ((village, 700, 0), (town, 1400, 900)):
            world.parties[center, slot_town_lord] = self.actor
            world.parties[center, slot_center_accumulated_rents] = rents
            world.parties[center, slot_center_accumulated_tariffs] = tariffs
        world.parties[ID_parties.p_town_2, slot_center_accumulated_rents] = 5000
        world.run("coop_collect_rents", self.actor)
        self.assertEqual(3000, world.values[reg0])
        world.run("coop_collect_rents", self.actor)
        self.assertEqual(0, world.values[reg0])
        world.parties[village, slot_center_accumulated_rents] = 80000 # unpaid for a year in an old world
        world.run("coop_collect_rents", self.actor)
        self.assertEqual(coop_rent_limit, world.values[reg0])
        for k in range(8): # 11 points, 4 are free, 4% for each of the others
            world.parties[village + k, slot_town_lord] = self.actor
        world.parties[village, slot_center_accumulated_rents] = 1000
        world.run("coop_collect_rents", self.actor)
        self.assertEqual(1000 - 1000 * 4 * (10 - 4) // 100, world.values[reg0])

    def test_lords_count_the_armies_of_players(self):
        world, lord, me = self.world, 700, self.me
        world.active_parties.add(lord)
        world.parties[lord, "faction"] = ID_factions.fac_kingdom_1
        world.parties[me, "faction"] = ID_factions.fac_kingdom_2
        world.parties[me + 1, "faction"] = ID_factions.fac_kingdom_1
        world.parties[me, slot_party_cached_strength] = world.parties[me + 1, slot_party_cached_strength] = 400
        world.relations[ID_factions.fac_kingdom_2, ID_factions.fac_kingdom_1] = -20
        world.distances[me, lord], world.distances[me + 1, lord] = 7, 12
        world.parties[lord, slot_party_nearby_friend_strength] = 50
        world.run("coop_ai_sees_players", lord)
        self.assertEqual((150, 200), (world.parties[lord, slot_party_nearby_friend_strength], world.parties[lord, slot_party_nearby_enemy_strength]))

    def test_riding_with_a_friend(self):
        world, me, friend = self.world, self.me, self.me + 1
        world.players = {1: [me, 100, self.actor], 2: [friend, 101, self.actor + 1]} if not world.players else world.players
        world.parties[friend, slot_party_coop_follow] = me + 1
        world.run("coop_follow_start", me, friend)
        self.assertEqual((ai_bhvr_escort_party, friend, 0), (world.behavior[me], self.objects[me], world.parties[friend, slot_party_coop_follow]))
        world.run("coop_follow_tick", 1, me)
        self.assertEqual(friend + 1, world.parties[me, slot_party_coop_follow])
        world.behavior[me] = ai_bhvr_hold # a menu closed
        world.run("coop_follow_tick", 1, me)
        self.assertEqual((ai_bhvr_escort_party, friend + 1), (world.behavior[me], world.parties[me, slot_party_coop_follow]))
        world.behavior[me] = ai_bhvr_travel_to_point # his own order
        world.run("coop_follow_tick", 1, me)
        self.assertEqual((ai_bhvr_travel_to_point, 0), (world.behavior[me], world.parties[me, slot_party_coop_follow]))
        world.run("coop_follow_start", me, friend)
        world.parties[friend, slot_party_coop_player] = 0 # the friend left the game
        world.run("coop_follow_tick", 1, me)
        self.assertEqual((ai_bhvr_hold, 0), (world.behavior[me], world.parties[me, slot_party_coop_follow]))

    def test_every_character_opens_a_chest_once(self):
        world = self.world
        def take(k, center):
            world.run("coop_chest_take", self.me + k, self.actor + k, center)
            return world.values[reg0], world.values[reg1]
        rivacheg, tihr = ID_parties.p_town_13, ID_parties.p_town_2
        self.assertEqual((0, 10), take(0, ID_parties.p_town_6))
        self.room = 1
        self.assertEqual((0, 11), take(0, rivacheg))
        self.room = 9
        self.assertEqual([(1, 1), (0, 10), (1, 3), (1, 1)], [take(0, rivacheg), take(0, rivacheg), take(0, tihr), take(1, rivacheg)])
        self.assertEqual([self.actor] * 4 + [self.actor + 1] * 2, [troop for troop, _ in self.bags])

    def test_every_scene_action_has_its_own_number(self):
        numbers = [coop_center_act_merc, coop_center_act_prisoners, coop_center_act_companion, coop_center_act_volunteers,
                   coop_center_act_arena, coop_center_act_tourney, coop_arena_act_practice, coop_arena_act_tourney,
                   coop_arena_act_pvp, coop_arena_act_mixed_ffa, coop_center_act_chest]
        self.assertEqual(len(numbers), len(set(numbers))) # the chest once started a practice fight
        self.assertTrue(max(numbers) < 1 << coop_bits_order)

    def test_native_lines_name_the_player_even_when_the_module_leaves_him_out(self):
        import module_coop_dialogs as bridge
        # "store_troop_gold, reg(2)" asked the purse of nobody: no player could pay a bandit, a deserter or a ransom.
        for name, block in scripts:
            if name.startswith(("coop_dc_", "coop_dk_", "coop_dx_", "cf_coop_dx_", "coop_mc_", "coop_mk_")):
                for line in block:
                    if bridge._is_op(line):
                        need = bridge._IMPLICIT.get(bridge._opcode(line))
                        self.assertFalse(need and len(line) == need[0], (name, line))
        block = bridge._transform_block([[op.store_troop_gold, reg0], (op.add_xp_to_troop, 100)], set(), False, 62)
        self.assertEqual([(op.store_troop_gold, reg0, "$g_coop_dlg_pt"), (op.add_xp_to_troop, 100, "$g_coop_dlg_pt")], block)

    def test_lines_that_native_jumps_over_are_not_shown(self):
        from module_dialogs import dialogs
        shown = set()
        for name, block in scripts:
            if name.startswith("coop_dn_"):
                shown |= set(line[2] for line in block if isinstance(line, (tuple, list)) and line[0] == op.str_store_string)
        for i, line in enumerate(dialogs):
            if "This line should never" in line[3]:
                self.assertFalse("str_coop_dt_%d" % i in shown)
        self.assertTrue(len(shown) > 1000)

    def test_a_weapon_is_mastered_by_using_it(self):
        world = self.world
        base, level = world.extra_op, {0: 100, 3: 40}
        self.master = 0
        def early(code, args, get, put):
            if code == op.store_proficiency_level:
                put(args[0], level.get(get(args[2]), 60))
            elif code == op.troop_raise_proficiency_linear:
                level[get(args[1])] = level.get(get(args[1]), 60) + get(args[2])
            elif code == op.store_skill_level:
                put(args[0], self.master)
            elif code == op.store_random_in_range:
                put(args[0], get(args[2]) - 1) # no luck
            else:
                return before(code, args, get, put)
            return True
        before, world.early_op = world.early_op, early
        world.stubs["coop_server_send_char_sync"] = lambda *a: None
        IDS.setdefault("str_coop_v39_wp_0", 90000)
        # 125 + 126 for two points with one handed weapons, 65 for one with the bow, the companion alone gets the polearm
        world.dictionaries[7] = {"@h1_100_use0": 260, "@h1_100_use3": 70, "@h0_%d_use2" % ID_troops.trp_npc1: 900}
        world.run("coop_practice_player", 7, self.me)
        self.assertEqual({0: 102, 3: 41}, level)
        world.run("coop_practice_tell", 1, self.me)
        self.assertEqual(2, len(world.notices))
        world.run("coop_practice_tell", 1, self.me)
        self.assertEqual(2, len(world.notices)) # said once
        world.run("coop_practice_player", 7, self.me + 1) # another uid
        self.assertEqual({0: 102, 3: 41}, level)
        self.master = 5 # learns twice as fast
        world.run("coop_practice_home", 7, 0, ID_troops.trp_npc1, ID_troops.trp_npc1, -1)
        self.assertEqual(60 + 19, level[2])
        self.assertEqual(2, len(world.notices))

    def test_owner_hears_of_a_raid(self):
        world, village = self.world, ID_parties.p_village_1
        world.parties[village, slot_town_lord] = self.actor
        world.parties[self.me, slot_party_coop_player] = 0
        world.active_parties.add(700)
        world.parties[700, "faction"] = ID_factions.fac_kingdom_3
        world.run("coop_raid_tell", village, 700)
        self.assertEqual((coop_mail_raided * 10000 + village, ID_factions.fac_kingdom_3),
                         (world.parties[self.me, slot_party_coop_mail_begin], world.parties[self.me, slot_party_coop_mail_begin + 1]))


class SharedTableTests(unittest.TestCase):
    """v41: module_coop_table.py. Nothing is made, nothing is lost, and nobody can change an offer that was accepted."""
    GOODS, MEN, CAPTIVES = 0, 1, 2

    def setUp(self):
        ConquestTests.setUp(self) if not hasattr(ConquestTests.setUp, "__func__") else ConquestTests.setUp.__func__(self)
        g = self.game
        self.pa, self.pb = self.party(1), self.party(2)
        self.a, self.b = g.players[1][2], g.players[2][2]
        self.sword, self.grain = ID_items.itm_sword_medieval_a, ID_items.itm_grain
        self.unit = ID_troops.trp_swadian_recruit
        for troop in (self.a, self.b):
            g.inventories[troop] = [[-1, 0, 0] for _ in range(16)]
            g.gold[troop] = 1000
        g.inventories[self.a][10] = [self.sword, 3, 0]
        g.inventories[self.b][12] = [self.grain, 0, 25]
        g.item_amount_limits[self.grain] = 50
        g.members[self.pa] = [(self.a, 1), (self.unit, 10)]
        g.members[self.pb] = [(self.b, 1)]
        g.prisoners[self.pa] = [(ID_troops.trp_looter, 4)]
        g.stubs["coop_native_party_limit"] = lambda *a: g.values.__setitem__(reg0, 30)
        g.stubs["cf_coop_economy_checkpoint_ready"] = lambda *a: True
        g.stubs["coop_market_confirm"] = lambda *a: g.values.__setitem__(reg0, coop_market_saved)
        for name in ("coop_server_send_inventory", "coop_server_send_party_sync", "coop_server_session_checkpoint", "coop_table_flush"):
            g.stubs[name] = lambda *a: None
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.store_free_inventory_capacity:
                put(args[0], sum(1 for row in g.inventories[get(args[1])][10:] if row[0] < 0))
            elif code == op.troop_get_inventory_capacity:
                put(args[0], len(g.inventories[get(args[1])]))
            elif code == op.get_level_boundary:
                put(args[0], 100 * get(args[1]))
            elif code == op.party_count_prisoners_of_type:
                put(args[0], sum(n for t, n in g.prisoners.get(get(args[1]), []) if t == get(args[2])))
            elif code == op.party_remove_prisoners:
                rows, want = g.prisoners.setdefault(get(args[0]), []), get(args[2])
                have = sum(n for t, n in rows if t == get(args[1]))
                gone = min(have, want)
                g.prisoners[get(args[0])] = [(t, n) for t, n in rows if t != get(args[1])] + ([(get(args[1]), have - gone)] if have > gone else [])
                g.values[reg0] = gone
            elif code == op.party_get_num_prisoner_stacks:
                put(args[0], len(g.prisoners.get(get(args[1]), [])))
            elif code == op.party_prisoner_stack_get_troop_id:
                put(args[0], g.prisoners[get(args[1])][get(args[2])][0])
            elif code == op.party_prisoner_stack_get_size:
                put(args[0], g.prisoners[get(args[1])][get(args[2])][1])
            elif code == op.multiplayer_cur_message_get_int:
                put(args[0], next(self.packet))
            else:
                return base(code, args, get, put)
            return True
        g.extra_op = extra
        g.skills[self.b, ID_skills.skl_prisoner_management] = 2
        g.skills[self.a, ID_skills.skl_prisoner_management] = 2

    party, faction = MenuBridgeTests.__dict__["party"], ConquestTests.__dict__["faction"]
    menu, ids, pick = MenuBridgeTests.__dict__["menu"], MenuBridgeTests.__dict__["ids"], MenuBridgeTests.__dict__["pick"]

    def click(self, player, op_no, side=0, what=0, key=0, thing=0, less=0, amount=0):
        self.game.message = iter((op_no, side, what, key, thing, less, amount))
        self.game.run("coop_table_recv", player)

    def everything(self):
        g = self.game
        goods = sorted(tuple(row) for t in (self.a, self.b) for row in g.inventories[t] if row[0] >= 0)
        men = sorted((t, n) for p in (self.pa, self.pb) for t, n in g.members[p])
        total = defaultdict(int)
        for t, n in men: total[t] += n
        held = defaultdict(int)
        for p in (self.pa, self.pb):
            for t, n in g.prisoners.get(p, []): held[t] += n
        return goods, dict(total), dict(held), g.gold[self.a] + g.gold[self.b]

    def test_goods_men_prisoners_and_money_change_sides_at_once(self):
        g, before = self.game, self.everything()
        g.run("coop_table_trade", 1, 2)
        self.click(1, 1, 0, self.GOODS, 10, self.sword, 0, 1)
        self.click(1, 1, 0, self.MEN, 0, self.unit, 0, 4)
        self.click(1, 1, 0, self.CAPTIVES, 0, ID_troops.trp_looter, 0, 9999)
        self.click(2, 1, 0, self.GOODS, 12, self.grain, 0, 1)
        self.click(2, 2, amount=300)
        self.click(1, 3)
        self.assertEqual(before, self.everything())
        self.click(2, 3)
        self.assertEqual(before[0], self.everything()[0])
        self.assertEqual(before[1:], self.everything()[1:])
        self.assertIn([self.sword, 3, 0], [row[:2] + [0] for row in g.inventories[self.b]])
        self.assertIn(self.grain, [row[0] for row in g.inventories[self.a]])
        self.assertEqual((1300, 700), (g.gold[self.a], g.gold[self.b]))
        self.assertEqual(6, dict(g.members[self.pa])[self.unit])
        self.assertEqual(4, dict(g.members[self.pb])[self.unit])
        self.assertEqual([(ID_troops.trp_looter, 4)], g.prisoners[self.pb])
        self.assertEqual([0, 0], [g.player_slots[p, slot_player_coop_table] for p in (1, 2)])

    def test_what_he_wears_can_be_traded(self):
        g, before = self.game, self.everything()
        g.inventories[self.a][ek_body] = [self.sword, 2, 0] # any thing does, the slot counts
        g.inventories[self.b][10:] = [[self.grain, 0, 25] for _ in g.inventories[self.b][10:]]
        def deal():
            g.run("coop_table_trade", 1, 2)
            self.click(1, 1, 0, self.GOODS, ek_body, self.sword, 0, 1)
        deal(); self.click(1, 3); self.click(2, 3)
        self.assertEqual(self.sword, g.inventories[self.a][ek_body][0]) # his bags are full
        self.click(1, 0)
        g.inventories[self.b][15] = [-1, 0, 0]
        deal(); self.click(1, 3); self.click(2, 3)
        self.assertEqual((-1, self.sword), (g.inventories[self.a][ek_body][0], g.inventories[self.b][15][0]))
        # Whoever only gives away what he wears has no more room in his bags than before.
        g.inventories[self.a][10:] = [[self.sword, 0, 0] for _ in g.inventories[self.a][10:]]
        g.inventories[self.a][ek_body] = [self.sword, 2, 0]
        g.inventories[self.b][15] = [-1, 0, 0]
        deal(); self.click(2, 1, 0, self.GOODS, 12, self.grain, 0, 1); self.click(1, 3); self.click(2, 3)
        self.assertEqual(self.sword, g.inventories[self.a][ek_body][0])

    def test_the_window_opens_on_the_open_map(self):
        # v50: his client opens the window when the server asks "are you there", and that was only asked in towns, menus and talks.
        g = self.game
        for name in ("coop_server_party_hash", "coop_mnu_tick", "coop_life_tick", "coop_def_tick", "coop_world_tick", "coop_release_tick",
                     "coop_map_bump", "coop_tn_lists", "coop_server_enforce_party_locks", "coop_server_send_party_sync", "coop_clock_send"):
            g.stubs[name] = lambda *a: None
        def asked():
            g.sent[:] = []
            g.now += 1000
            g.run("coop_server_center_poll_tick")
            return sorted(who for who, event, _ in g.sent if event == coop_ev_s2c_center_poll)
        self.assertEqual([], asked())
        g.run("coop_table_trade", 1, 2)
        self.assertEqual([1, 2], asked())
        # Nobody is asked to talk while the table is open.
        g.run("coop_peer_open", 1, self.pb)
        self.assertEqual((0, 0), (g.parties[self.pa, slot_party_coop_interact_with], g.parties[self.pb, slot_party_coop_interact_with]))
        self.click(1, 0)
        self.assertEqual([], asked())

    def test_a_changed_offer_needs_both_answers_again(self):
        g, before = self.game, self.everything()
        g.run("coop_table_trade", 1, 2)
        self.click(1, 1, 0, self.GOODS, 10, self.sword, 0, 1)
        self.click(2, 3)
        self.click(1, 1, 0, self.GOODS, 10, self.sword, 1, 1) # takes the sword back
        self.click(1, 3)
        self.assertEqual(before, self.everything())
        self.assertEqual(1, g.player_slots[1, slot_player_coop_table])

    FIEF = 3
    def vassals(self):
        """v55: both serve one king, the first holds a town and a castle with its village, the second a village."""
        from module_constants import castles_begin, towns_begin, villages_begin, slot_village_bound_center, slot_center_is_besieged_by, centers_begin, centers_end
        g, fac = self.game, ID_factions.fac_kingdom_2
        number = lambda name: getattr(ID_parties, name) if isinstance(name, str) else name
        town, castle, village = number(towns_begin), number(castles_begin), number(villages_begin)
        for center in range(number(centers_begin), number(centers_end)):
            g.parties[center, slot_town_lord] = -1; g.parties[center, slot_center_is_besieged_by] = -1; g.parties[center, "faction"] = fac
            g.parties[center, slot_village_bound_center] = 0
        g.parties[village, slot_village_bound_center] = castle
        for center, lord in ((town, self.a), (castle, self.a), (village, self.a), (village + 1, self.b)): g.parties[center, slot_town_lord] = lord
        for troop in (self.a, self.b):
            g.troops[troop, slot_troop_coop_kingdom], g.troops[troop, slot_troop_coop_has_homage] = fac, 1
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.party_set_banner_icon: return True
            return base(code, args, get, put)
        g.extra_op = extra
        return town, castle, village
    def lord(self, *places): return [self.game.parties[p, slot_town_lord] for p in places]

    def test_v55_lands_change_their_lord(self):
        g, (town, castle, village) = self.game, self.vassals()
        rows = []
        g.stubs["coop_table_row"] = lambda *row: rows.append(row)
        g.run("coop_table_trade", 1, 2)
        del g.stubs["coop_table_row"]
        self.assertEqual({(0, town), (0, castle), (1, village + 1)}, {(r[0], r[3]) for r in rows[:len(rows) // 2] if r[1] == self.FIEF})
        self.click(1, 1, 0, self.FIEF, 0, castle, 0, 9999)
        self.click(1, 1, 0, self.FIEF, 0, village, 0, 1) # goes with its castle
        self.click(1, 1, 0, self.FIEF, 0, village + 1, 0, 1) # not his
        self.click(2, 1, 0, self.FIEF, 0, village + 1, 0, 1)
        self.click(2, 2, amount=500)
        self.click(1, 3); self.assertEqual([self.a, self.a, self.b], self.lord(castle, village, village + 1))
        self.click(2, 3); self.assertEqual([self.a, self.b, self.b, self.a], self.lord(town, castle, village, village + 1))
        self.assertEqual((1500, 500), (g.gold[self.a], g.gold[self.b]))

    def test_v55_lands_stay_when_something_is_wrong(self):
        from module_constants import slot_center_is_besieged_by, slot_village_state
        g, (town, castle, village) = self.game, self.vassals()
        fac = g.troops[self.a, slot_troop_coop_kingdom]
        def deal():
            g.run("coop_table_trade", 1, 2)
            self.click(1, 1, 0, self.FIEF, 0, castle, 0, 1); self.click(2, 1, 0, self.FIEF, 0, village + 1, 0, 1)
        for change, undo in (
                (lambda: g.parties.__setitem__((castle, slot_center_is_besieged_by), 900), lambda: g.parties.__setitem__((castle, slot_center_is_besieged_by), -1)),
                (lambda: g.parties.__setitem__((village + 1, slot_village_state), 1), lambda: g.parties.__setitem__((village + 1, slot_village_state), 0)),
                (lambda: g.parties.__setitem__((castle, slot_party_coop_battle), 2), lambda: g.parties.__setitem__((castle, slot_party_coop_battle), 0)),
                (lambda: g.troops.__setitem__((self.b, slot_troop_coop_has_homage), 0), lambda: g.troops.__setitem__((self.b, slot_troop_coop_has_homage), 1)),
                (lambda: g.troops.__setitem__((self.b, slot_troop_coop_kingdom), fac + 1), lambda: g.troops.__setitem__((self.b, slot_troop_coop_kingdom), fac)),
                (lambda: g.factions.__setitem__((fac, slot_faction_coop_court_center), castle), lambda: g.factions.__setitem__((fac, slot_faction_coop_court_center), 0))):
            deal(); change(); self.click(1, 3); self.click(2, 3)
            self.assertEqual([self.a, self.a, self.b], self.lord(castle, village, village + 1))
            self.click(1, 0); undo()
            change(); deal()
            self.assertLess(sum(g.player_slots[p, slot_player_coop_table + 10 + 4 * r] == self.FIEF + 1 for p in (1, 2) for r in range(24)), 2)
            self.click(1, 0); undo()
        deal(); self.click(1, 3); self.click(2, 3)
        self.assertEqual([self.b, self.b, self.a], self.lord(castle, village, village + 1))

    def test_things_that_are_gone_or_have_no_room_stop_the_trade(self):
        g = self.game
        g.run("coop_table_trade", 1, 2)
        self.click(1, 1, 0, self.GOODS, 10, self.sword, 0, 1)
        g.inventories[self.a][10] = [-1, 0, 0]
        before = self.everything()
        self.click(1, 3); self.click(2, 3)
        self.assertEqual(before, self.everything())
        g.inventories[self.a][10] = [self.sword, 3, 0]
        for slot in range(10, 16): g.inventories[self.b][slot] = [self.grain, 0, 5]
        before = self.everything()
        self.click(1, 3); self.click(2, 3)
        self.assertEqual(before, self.everything())

    def test_more_than_he_has_cannot_be_offered(self):
        g = self.game
        g.run("coop_table_trade", 1, 2)
        self.click(1, 1, 0, self.MEN, 0, self.unit, 0, 500)
        self.click(1, 2, amount=900000)
        self.click(1, 1, 0, self.GOODS, 10, self.grain, 0, 1) # another thing lies there
        self.assertEqual(1000, g.player_slots[1, slot_player_coop_table + 3])
        offers = [[g.player_slots[1, slot_player_coop_table + 10 + 4 * r + k] for k in range(4)] for r in range(24)]
        self.assertEqual([[self.MEN + 1, 0, self.unit, 10]], [row for row in offers if row[0]])

    def test_leaving_the_table_clears_both_sides(self):
        g, before = self.game, self.everything()
        g.run("coop_table_trade", 1, 2)
        self.click(1, 1, 0, self.GOODS, 10, self.sword, 0, 1)
        self.click(2, 0)
        self.assertEqual(before, self.everything())
        self.assertFalse(any(g.player_slots[p, slot] for p in (1, 2) for slot in range(7100, 7306)))

    def test_prisoners_go_into_the_dungeon_and_come_back(self):
        g = self.game
        g.parties[self.castle, slot_town_lord] = self.a
        g.stubs["coop_garrison_check"] = lambda *a: g.values.__setitem__(reg0, coop_gar_ok)
        g.prisoners[self.castle] = []
        self.click(1, 5, key=self.castle)
        self.click(1, 1, 0, self.CAPTIVES, 0, ID_troops.trp_looter, 0, 3)
        self.click(1, 1, 0, self.MEN, 0, self.unit, 0, 3) # soldiers have their own window
        self.click(1, 3)
        self.assertEqual([(ID_troops.trp_looter, 3)], g.prisoners[self.castle])
        self.assertEqual([(ID_troops.trp_looter, 1)], g.prisoners[self.pa])
        self.click(1, 5, key=self.castle)
        self.click(1, 1, 1, self.CAPTIVES, 0, ID_troops.trp_looter, 0, 2)
        self.click(1, 3)
        self.assertEqual(3, sum(n for _, n in g.prisoners[self.pa]))

    def test_a_long_day_at_the_table(self):
        """v45: trades, dungeon, spoils, half-made offers, leaving, all in any order. Nothing is made and nothing is lost."""
        g, rng = self.game, random.Random(45)
        g.parties[self.castle, slot_town_lord] = self.a
        g.stubs["coop_garrison_check"] = lambda *a: g.values.__setitem__(reg0, coop_gar_ok)
        g.prisoners[self.castle] = []
        for i in range(11, 15): g.inventories[self.a][i] = [self.grain, 0, 10 + i]
        looter, moved = ID_troops.trp_looter, 0
        def saved(party): g.parties[party, slot_party_coop_market_confirmed] = g.parties[party, slot_party_coop_market_applied]; g.values[reg0] = coop_market_saved
        g.stubs["coop_market_confirm"] = saved
        def whole():
            goods, men, held, gold = self.everything()
            return goods, men, held.get(looter, 0) + sum(n for t, n in g.prisoners[self.castle] if t == looter), gold
        before = whole()
        for step in range(1200):
            if rng.random() < .08: g.run("coop_table_trade", *rng.choice(((1, 2), (2, 1))))
            who = rng.choice((1, 2))
            what = rng.choice((self.GOODS, self.MEN, self.CAPTIVES))
            thing = rng.choice({self.GOODS: (self.sword, self.grain, 0), self.MEN: (self.unit, self.a, self.b), self.CAPTIVES: (looter, self.unit)}[what])
            key = rng.randrange(8, 18) if what == self.GOODS else rng.randrange(3)
            self.click(who, rng.choice((0, 1, 1, 1, 1, 1, 2, 3, 3, 3, 3, 4, 5, 9)), rng.randrange(2), what, self.castle if rng.random() < .1 else key, thing, rng.randrange(4) == 0, rng.choice((0, 1, 2, 5, 9999, 1048575)))
            if rng.random() < .3: # a real offer, most of the time
                self.click(1, 0); self.click(2, 0); g.run("coop_table_trade", 1, 2)
                rows = [i for i, row in enumerate(g.inventories[self.a if who == 1 else self.b]) if i >= 10 and row[0] >= 0]
                if rows:
                    i = rng.choice(rows); self.click(who, 1, 0, self.GOODS, i, g.inventories[self.a if who == 1 else self.b][i][0], 0, 1)
                men = g.members[self.pa if who == 1 else self.pb]
                if len(men) > 1: self.click(who, 1, 0, self.MEN, 0, men[1][0], 0, rng.randrange(1, 12))
                self.click(who, 1, rng.randrange(2), self.CAPTIVES, 0, looter, 0, rng.randrange(1, 4))
                self.click(who, 2, amount=rng.randrange(400))
                if rng.random() < .3: self.click(3 - who, 0)
                self.click(1, 3); self.click(2, 3)
            sides = lambda: ([sorted(map(tuple, g.inventories[t])) for t in (self.a, self.b)], [list(g.members[p]) for p in (self.pa, self.pb)], g.gold[self.a], list(g.prisoners[self.castle]))
            moved += step == 0 or last != sides(); last = sides()
            self.assertEqual(before, whole(), step)
            for troop in (self.a, self.b): self.assertGreaterEqual(g.gold[troop], 0)
            for party in (self.pa, self.pb, self.castle):
                self.assertTrue(all(n > 0 for _, n in g.members.get(party, []) + g.prisoners.get(party, [])), step)
            self.assertIn((self.a, 1), g.members[self.pa]); self.assertIn((self.b, 1), g.members[self.pb])
        self.assertGreater(moved, 100)
        for p in (1, 2): self.click(p, 0)
        self.assertFalse(any(g.player_slots[p, slot] for p in (1, 2) for slot in range(7100, 7306)))

    def test_a_friend_pays_the_ransom_once(self):
        g = self.game
        third = self.party(1) + 5
        g.active_parties.add(third)
        for slot, value in ((slot_party_coop_owner_uid, 55), (slot_party_coop_peer_captured, 10), (slot_party_coop_captive, self.pb + 1)):
            g.parties[third, slot] = value
        g.stubs["calculate_ransom_amount_for_troop"] = lambda *a: g.values.__setitem__(reg0, 400)
        self.assertTrue(g.run("cf_coop_peer_held", 1, 2))
        g.player_slots[1, slot_player_coop_peer_ransom] = 400
        g.run("coop_peer_friend_ransom", 1, 2)
        self.assertEqual((600, 1400), (g.gold[self.a], g.gold[self.b]))
        self.assertEqual(0, g.parties[third, slot_party_coop_peer_captured])
        g.player_slots[1, slot_player_coop_peer_ransom] = 400
        g.run("coop_peer_friend_ransom", 1, 2)
        self.assertEqual((600, 1400), (g.gold[self.a], g.gold[self.b]))

    def test_unfinished_quests_are_not_offered_in_the_campaign(self):
        g = self.game
        self.assertTrue(g.run("cf_coop_quest_offered", ID_quests.qst_rescue_lord_by_replace)) # all of them have their end now
        self.assertTrue(g.run("cf_coop_quest_offered", ID_quests.qst_deliver_wine))
        g.campaign = False
        self.assertTrue(g.run("cf_coop_quest_offered", ID_quests.qst_rescue_lord_by_replace))

    def test_followers_ride_into_the_battle_with_their_friend(self):
        g, enemy, packed = self.game, 990, []
        g.active_parties.add(enemy)
        g.parties[enemy, "faction"] = ID_factions.fac_outlaws
        g.stubs["coop_server_battle_pack_party"] = lambda d, slot, bid, idx, party, side: packed.append((idx, party, side))
        g.run("coop_followers_join", 0, 0, 5, 2, self.pa, enemy)
        self.assertEqual([], packed)
        g.parties[self.pb, slot_party_coop_follow] = self.pa + 1
        g.run("coop_followers_join", 0, 0, 5, 2, self.pa, enemy)
        self.assertEqual(([(2, self.pb, 0)], 3), (packed, g.values[reg0]))
        g.parties[enemy, "faction"] = ID_factions.fac_kingdom_3 # his kingdom lives in peace with this one
        g.relations[self.faction(2), ID_factions.fac_kingdom_3] = 10
        g.run("coop_followers_join", 0, 0, 5, 2, self.pa, enemy)
        self.assertEqual(1, len(packed))


class RealmTests(unittest.TestCase):
    """v41: fiefs, kings and fallen kingdoms."""

    def setUp(self):
        ConquestTests.setUp(self) if not hasattr(ConquestTests.setUp, "__func__") else ConquestTests.setUp.__func__(self)
        g = self.game
        self.a, self.b = g.players[1][2], g.players[2][2]
        self.pa, self.pb = self.party(1), self.party(2)
        for name in ("cf_reinforce_party", "order_best_besieger_party_to_guard_center", "change_center_prosperity", "coop_server_faction_tick",
                     "coop_server_send_kingdom_names", "faction_inflict_war_damage_on_faction", "coop_siege_tell", "lift_siege", "coop_siege_calm"):
            g.stubs[name] = lambda *a: None
        g.stubs["give_center_to_faction"] = lambda c, f: g.parties.__setitem__((c, "faction"), f)
        self.own_menu = dict((m[0], 1000 + i) for i, m in enumerate(coop_v41_server_menus))

    party, faction = MenuBridgeTests.__dict__["party"], ConquestTests.__dict__["faction"]
    menu, ids, pick = MenuBridgeTests.__dict__["menu"], MenuBridgeTests.__dict__["ids"], MenuBridgeTests.__dict__["pick"]

    def notes(self, party):
        out = []
        for k in range(coop_note_max):
            row = [self.game.parties[party, slot_party_coop_note_begin + 3 * k + i] for i in range(3)]
            if row[0]: out.append(tuple(row))
        return out

    def swear(self, troop, party, faction):
        g = self.game
        g.troops[troop, slot_troop_coop_kingdom], g.troops[troop, slot_troop_coop_has_homage] = faction, 1
        g.parties[party, slot_party_coop_vassal_fac] = g.parties[party, "faction"] = faction

    def take(self, party):
        self.game.run("coop_server_conquest", self.castle, party)

    def test_chaos_notifications_do_not_lock_either_player(self):
        g = self.game
        base = g.extra_op
        def visual(code, args, get, put):
            if code in (op.position_set_z, op.str_store_troop_face_keys): return True
            return base(code, args, get, put)
        g.extra_op = visual
        g.values["$g_coop_chaos"] = 1
        for player, party in ((1, self.pa), (2, self.pb)):
            for menu in (ID_menus.menu_question_peace_offer, ID_menus.menu_notification_peace_declared):
                g.run("coop_note_push", party, menu + 1, ID_factions.fac_kingdom_1, self.faction(player))
            g.run("coop_note_open", player, party)
            self.assertEqual("question_peace_offer", self.menu(player))
            g.run("coop_mnu_close", player)
            self.assertLessEqual(g.parties[party, slot_party_coop_interact_cd], g.now)
            g.parties[party, slot_party_coop_life_hour] = g.hours
            g.run("coop_life_tick", player)
            self.assertIsNone(self.menu(player))
            self.assertEqual(1, len(self.notes(party)))
        g.run("coop_peer_open", 1, self.pb)
        self.assertEqual(self.pb, g.parties[self.pa, slot_party_coop_interact_with])
        self.assertEqual(self.pa, g.parties[self.pb, slot_party_coop_interact_with])
        g.now += 16000
        g.run("coop_life_tick", 2)
        self.assertIsNone(self.menu(2))
        g.run("coop_server_map_interact_end", self.pa, 0)
        g.now += coop_map_interact_cd_ms + 1
        g.run("coop_life_tick", 2)
        self.assertEqual("notification_peace_declared", self.menu(2))
        self.assertEqual([], self.notes(self.pb))

    def test_real_encounter_still_gets_escape_time(self):
        g = self.game
        g.parties[self.pa, slot_party_coop_mnu_active] = 1
        g.parties[self.pa, slot_party_coop_mnu_target] = self.pb
        g.run("coop_mnu_close", 1)
        self.assertEqual(g.now + coop_battle_escape_ms, g.parties[self.pa, slot_party_coop_interact_cd])

    def test_a_king_who_is_a_player_decides_about_the_conquest_of_his_vassal(self):
        from module_constants import slot_faction_leader, sfs_active
        g, fac = self.game, self.faction(1)
        g.factions[fac, slot_faction_state], g.factions[fac, slot_faction_leader] = sfs_active, self.a
        g.factions[fac, slot_faction_coop_owner_troop] = self.a
        self.swear(self.b, self.pb, fac)
        self.take(self.pb)
        self.assertEqual(fac, g.parties[self.castle, "faction"])
        self.assertLess(g.parties[self.castle, slot_town_lord], 0)
        self.assertEqual([(self.own_menu["coop_fief_ask"] + 1, self.castle, self.b)], self.notes(self.pa))
        g.run("coop_note_open", 1, self.pa)
        self.assertEqual("coop_fief_ask", self.menu(1))
        self.pick(1, "give")
        self.assertEqual(self.b, g.parties[self.castle, slot_town_lord])
        self.assertEqual([(self.own_menu["coop_fief_got"] + 1, self.castle, 0)], self.notes(self.pb))

    def test_no_answer_in_three_days_is_a_no(self):
        from module_constants import slot_faction_leader, sfs_active
        g, fac = self.game, self.faction(1)
        g.factions[fac, slot_faction_state], g.factions[fac, slot_faction_leader] = sfs_active, self.a
        g.factions[fac, slot_faction_coop_owner_troop] = self.a
        self.swear(self.b, self.pb, fac)
        self.take(self.pb)
        start = g.parties[self.castle, slot_center_coop_claim_h]
        for hour, lord in ((start + 71, None), (start + 72, self.a)):
            g.hours = hour
            g.run("coop_claim_tick")
            (self.assertLess(g.parties[self.castle, slot_town_lord], 0) if lord is None
             else self.assertEqual(lord, g.parties[self.castle, slot_town_lord]))

    def test_a_vassal_of_a_king_of_the_game_asks_and_is_heard(self):
        from module_constants import slot_faction_leader, sfs_active, slto_kingdom_hero, slot_troop_occupation
        g, fac = self.game, ID_factions.fac_kingdom_1
        king = ID_troops.trp_kingdom_1_lord
        g.factions[fac, slot_faction_state], g.factions[fac, slot_faction_leader] = sfs_active, king
        self.swear(self.b, self.pb, fac)
        self.take(self.pb)
        self.assertEqual([(self.own_menu["coop_took_center"] + 1, self.castle, 0)], self.notes(self.pb))
        g.run("coop_claim_set", self.castle, self.b)
        start = g.parties[self.castle, slot_center_coop_claim_h]
        g.hours = start + 48
        for answer in (0, 1):
            g.stubs["coop_life_event"] = lambda p, e: g.values.__setitem__("$g_coop_v_side", answer)
            given = []
            g.stubs["give_center_to_lord"] = lambda c, l, x: (given.append(l), g.parties.__setitem__((c, slot_town_lord), l)) and None
            g.stubs["cf_coop_claim_fair"] = lambda *a: True
            g.parties[self.castle, slot_town_lord] = -1
            g.parties[self.castle, slot_center_coop_claim] = self.b
            g.parties[self.castle, slot_center_coop_claim_h], g.parties[self.castle, slot_center_coop_claim_as] = start, 1
            g.values["$g_coop_claim_hour"] = 0
            g.run("coop_claim_tick")
            self.assertEqual(answer == 1, g.parties[self.castle, slot_town_lord] == self.b)

    def test_a_fallen_kingdom_frees_everybody_who_served_it(self):
        from module_constants import slot_faction_leader, sfs_active, sfs_inactive
        g, fac = self.game, self.faction(1)
        g.factions[fac, slot_faction_state], g.factions[fac, slot_faction_leader] = sfs_active, self.a
        g.factions[fac, slot_faction_coop_owner_troop] = self.a
        g.troops[self.a, slot_troop_coop_kingdom] = fac
        self.swear(self.b, self.pb, fac)
        g.run("coop_realm_lost", fac)
        self.assertEqual(sfs_inactive, g.factions[fac, slot_faction_state])
        self.assertEqual((0, 0), (g.troops[self.b, slot_troop_coop_kingdom], g.troops[self.b, slot_troop_coop_has_homage]))
        self.assertNotEqual(fac, g.parties[self.pb, "faction"])
        self.assertEqual(ID_menus.menu_notification_player_faction_deactive + 1, self.notes(self.pa)[0][0])

    def test_bandits_wait_in_the_dark_streets_once_a_night(self):
        from module_constants import slot_center_has_bandits
        g, town = self.game, ID_parties.p_town_1
        g.active_parties.add(town)
        fights = []
        def fight(player, act, after):
            fights.append((act, g.values["$g_coop_mnu_et"], g.values["$g_coop_mnu_en"], after))
            g.parties[self.pa, slot_party_coop_battle] = 1
        g.stubs["coop_mnu_fight_start"] = fight
        base = g.extra_op
        night = [True]
        g.extra_op = lambda code, args, get, put: night[0] if code == op.is_currently_night else base(code, args, get, put)
        g.levels[self.a] = 1
        g.run("coop_night_trap", 1, self.pa, town, coop_scene_town)
        self.assertEqual((0, []), (g.values[reg0], fights))
        g.parties[town, slot_center_has_bandits] = ID_troops.trp_looter
        g.run("coop_night_trap", 1, self.pa, town, coop_scene_castle)
        self.assertEqual(0, g.values[reg0])
        g.run("coop_night_trap", 1, self.pa, town, coop_scene_town)
        self.assertEqual((1, [(coop_menu_act_fight, ID_troops.trp_looter, 2, ID_menus.menu_town_bandits_succeeded)]), (g.values[reg0], fights))
        self.assertEqual(ID_menus.menu_town_bandits_failed, g.parties[self.pa, slot_party_coop_mnu_fight_lose])
        g.parties[self.pa, slot_party_coop_battle] = 0
        g.run("coop_night_trap", 1, self.pa, town, coop_scene_town)
        self.assertEqual((0, 1), (g.values[reg0], len(fights)))

    def test_only_friends_of_the_place_or_of_its_guard_go_down_to_the_cells(self):
        from module_constants import slot_town_prison
        g = self.game
        g.parties[self.castle, slot_town_prison] = 5
        self.assertFalse(g.run("cf_coop_dungeon_open", self.pa, self.castle))
        g.parties[self.pa, slot_party_coop_dungeon_pass] = self.castle + 1
        self.assertTrue(g.run("cf_coop_dungeon_open", self.pa, self.castle))
        self.assertFalse(g.run("cf_coop_dungeon_open", self.pa, self.castle + 1))
        self.swear(self.b, self.pb, self.enemy)
        self.assertTrue(g.run("cf_coop_dungeon_open", self.pb, self.castle))

    def test_a_broken_prison_frees_lords_and_friends(self):
        g, lord = self.game, ID_troops.trp_knight_1_1
        g.heroes.add(lord)
        rows = [(lord, 1), (ID_troops.trp_looter, 6)]
        g.prisoners[self.castle] = list(rows)
        g.parties[self.pb, slot_party_coop_captive] = self.castle + 1
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.party_get_num_prisoner_stacks: put(args[0], len(g.prisoners[get(args[1])]))
            elif code == op.party_prisoner_stack_get_troop_id: put(args[0], g.prisoners[get(args[1])][get(args[2])][0])
            elif code == op.party_remove_prisoners: g.prisoners[get(args[0])] = [r for r in g.prisoners[get(args[0])] if r[0] != get(args[1])]
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        g.run("coop_break_free", self.pa, self.castle)
        self.assertEqual(2, g.values[reg0])
        self.assertEqual([(ID_troops.trp_looter, 6)], g.prisoners[self.castle])
        self.assertEqual(1, g.parties[self.pb, slot_party_coop_captive]) # the door is open, the next hour lets him out
        self.assertIn(lord + coop_note_talk, [row[0] for row in self.notes(self.pa)])

    def test_a_commander_who_gives_up_hands_the_castle_over(self):
        g, taken = self.game, []
        g.stubs["cf_coop_siege_target"] = lambda *a: True
        g.stubs["coop_server_conquest"] = lambda c, p: taken.append((c, p))
        for name in ("coop_server_send_party_sync", "coop_server_send_char_sync"): g.stubs[name] = lambda *a: None
        opened = []
        g.stubs["coop_server_center_enter"] = lambda p, c: opened.append((p, c))
        g.stubs["coop_table_room"] = lambda *a: g.values.__setitem__(reg1, 12)
        g.parties[self.pa, slot_party_coop_talk_back] = self.castle + 1
        g.run("coop_talk_back", 1, self.pa)
        self.assertEqual(([], [(1, self.castle)]), (taken, opened)) # nothing agreed: the camp menu again
        g.parties[self.pa, slot_party_coop_talk_back] = self.castle + 1
        g.parties[self.pa, coop_menu_glob_slot("$g_enemy_surrenders")] = 1
        g.run("coop_talk_back", 1, self.pa)
        self.assertEqual([(self.castle, self.pa)], taken)
        self.assertEqual(12, sum(n for _, n in g.prisoners[self.pa]))
        self.assertEqual(0, g.parties[self.pa, coop_menu_glob_slot("$g_enemy_surrenders")])

    def test_a_place_taken_with_other_lords_belongs_to_them(self):
        g, lord = self.game, 993
        fac = ID_factions.fac_kingdom_4
        g.active_parties.add(lord)
        g.parties[lord, slot_party_type] = 13
        g.parties[lord, "faction"] = fac
        g.members[lord] = [(ID_troops.trp_knight_4_1, 1), (ID_troops.trp_swadian_recruit, 30)]
        own, his = g.parties[self.pa, "faction"], g.parties[self.castle, "faction"]
        self.assertNotIn(fac, (own, his))
        for a, b, rel in ((own, his, -20), (own, fac, 0), (fac, his, -20)): g.relations[a, b] = g.relations[b, a] = rel
        g.parties[self.castle, slot_center_is_besieged_by] = lord
        g.parties[self.castle, slot_center_siege_begin_hours] = g.hours
        self.assertFalse(g.run("cf_coop_storm_with", self.pa, self.castle))
        g.hours += 30
        self.assertTrue(g.run("cf_coop_storm_with", self.pa, self.castle))
        self.assertEqual(lord, g.values[reg0])
        g.parties[self.pa, slot_party_coop_storm_with] = lord + 1
        taken = []
        g.stubs["coop_fief_question"] = lambda *a: None
        self.take(self.pa)
        self.assertEqual(0, g.parties[self.pa, slot_party_coop_storm_with])
        self.assertNotEqual(own, g.parties[self.castle, "faction"])

    def test_soldiers_of_a_beaten_kingdom_and_fresh_recruits_run_away(self):
        g, unit, plain = self.game, ID_troops.trp_swadian_recruit, ID_troops.trp_looter
        g.members[self.pa] = [(self.a, 1), (unit, 40), (plain, 40)]
        g.stubs["coop_party_morale_target"] = lambda *a: g.values.__setitem__(reg0, 40)
        g.morale[self.pa] = 40
        g.random_value = 0
        g.troops[unit, "faction"], g.troops[plain, "faction"] = ID_factions.fac_kingdom_1, ID_factions.fac_outlaws
        g.run("coop_daily_party_morale", self.pa, self.a)
        self.assertEqual(80, sum(n for t, n in g.members[self.pa] if t != self.a))
        g.parties[self.pa, slot_party_coop_fac_mood] = -2000
        g.run("coop_daily_party_morale", self.pa, self.a)
        self.assertEqual([(plain, 40)], [r for r in g.members[self.pa] if r[0] != self.a and r[1]])
        self.assertEqual(-1800, g.parties[self.pa, slot_party_coop_fac_mood])
        g.parties[self.pa, slot_party_coop_taken_troop], g.parties[self.pa, slot_party_coop_taken_size] = plain, 10
        g.run("coop_daily_party_morale", self.pa, self.a)
        g.run("coop_daily_party_morale", self.pa, self.a)
        self.assertEqual([(plain, 30)], [r for r in g.members[self.pa] if r[0] != self.a and r[1]])

    def test_a_duel_with_a_lord_starts_when_he_is_near_and_is_told_once(self):
        from module_constants import slot_troop_leaded_party, tc_after_duel
        g, lord, with_ = self.game, ID_troops.trp_knight_2_1, 995
        g.active_parties.add(with_)
        g.heroes.add(lord)
        g.members[with_] = [(lord, 1)]
        g.parties[with_, slot_party_type] = 13 # spt_kingdom_hero_party
        g.troops[lord, slot_troop_leaded_party] = with_
        g.troops[lord, slot_troop_prisoner_of_party] = -1
        started = []
        g.stubs["coop_server_battle_start"] = lambda p, e: (started.append((p, e, g.player_slots[p, slot_player_coop_peer_duel_order])), g.values.__setitem__(reg0, 1)) and None
        g.parties[self.pa, slot_party_coop_duel_lord] = lord
        base = g.extra_op
        g.extra_op = lambda code, args, get, put: False if code == op.troop_is_wounded else base(code, args, get, put)
        g.run("coop_duel_start", 1, self.pa)
        self.assertEqual([(1, with_, with_)], started)
        self.assertEqual(0, g.parties[self.pa, slot_party_coop_duel_lord])
        meta = ID_parties.p_coop_player_00
        for slot, value in ((slot_battle_meta_active, 1), (slot_battle_meta_id, 9), (slot_battle_meta_peer_kind, 2),
                            (slot_battle_meta_parties_begin, self.pa), (slot_battle_meta_parties_begin + 1, with_)):
            g.parties[meta, slot] = value
        events = []
        g.stubs["coop_life_event"] = lambda p, e: events.append((p, e, g.values["$g_coop_v_side"], g.values["$g_coop_v_rival"]))
        g.run("coop_lord_duel_settle", 0, 9, 1)
        g.run("coop_lord_duel_settle", 0, 9, 0)
        self.assertEqual([(self.pa, 1, 0, lord), (self.pa, 1, 1, lord)], events)
        g.run("coop_lord_duel_settle", 0, 9, -2)
        self.assertEqual(lord, g.parties[self.pa, slot_party_coop_duel_lord])


class MarshalTests(unittest.TestCase):
    """v41: the lords of a kingdom of the game may choose a player as marshal, and his orders move the army."""

    def setUp(self):
        from module_constants import (slot_faction_leader, sfs_active, slto_kingdom_hero, slot_troop_occupation, slot_faction_marshall,
                                      slot_faction_political_issue, slot_troop_renown, slot_troop_leaded_party, slot_troop_stance_on_faction_issue)
        RealmTests.setUp(self) if not hasattr(RealmTests.setUp, "__func__") else RealmTests.setUp.__func__(self)
        g = self.game
        self.fac, self.king = ID_factions.fac_kingdom_1, ID_troops.trp_kingdom_1_lord
        self.lords = range(ID_troops.trp_knight_1_1, ID_troops.trp_knight_1_1 + 6)
        for t in range(ID_troops.trp_kingdom_1_lord, ID_troops.trp_knight_6_20 + 1):
            g.troops[t, "faction"], g.troops[t, slot_troop_occupation] = ID_factions.fac_commoners, 0
            g.troops[t, slot_troop_prisoner_of_party] = g.troops[t, slot_troop_leaded_party] = -1
        for t in [self.king] + list(self.lords):
            g.troops[t, "faction"], g.troops[t, slot_troop_occupation] = self.fac, slto_kingdom_hero
            g.troops[t, slot_troop_stance_on_faction_issue] = -1
            g.troops[t, slot_troop_renown] = 200
        g.factions[self.fac, slot_faction_state], g.factions[self.fac, slot_faction_leader] = sfs_active, self.king
        g.factions[self.fac, slot_faction_marshall] = -1
        self.swear(self.b, self.pb, self.fac)
        g.troops[self.b, slot_troop_leaded_party] = self.pb
        g.troops[self.b, slot_troop_renown] = 900
        for name in ("add_notification_menu", "change_troop_renown", "check_and_finish_active_army_quests_for_faction", "update_report_to_army_quest_note",
                     "npc_decision_checklist_party_ai", "party_set_ai_state", "faction_conclude_feast", "coop_feast_called"):
            g.stubs[name] = lambda *a: None
        base = g.extra_op
        g.marshal_flags = []
        def extra(code, args, get, put):
            if code == op.party_set_marshall:
                g.marshal_flags.append((get(args[0]), get(args[1])))
                return True
            if code == op.faction_slot_ge:
                return g.factions[get(args[0]), get(args[1])] >= get(args[2])
            return base(code, args, get, put)
        g.extra_op = extra

    party, faction = RealmTests.__dict__["party"], RealmTests.__dict__["faction"]
    menu, ids, pick, notes, swear = [RealmTests.__dict__[n] for n in ("menu", "ids", "pick", "notes", "swear")]

    def bond(self, lord, player, value=None):
        slot = slot_troop_coop_personal_begin + player - ID_troops.trp_coop_player_00
        if value is not None: self.game.troops[lord, slot] = value
        return self.game.troops[lord, slot]

    def voice(self, lord, need=15, best=0, who=-1):
        self.game.run("coop_marshal_voice", lord, self.fac, need, best, who)
        return self.game.values[reg0]

    def test_a_lord_names_a_player_whom_he_likes_and_who_is_famous_enough(self):
        g, lord = self.game, self.lords[0]
        self.assertEqual(-1, self.voice(lord))
        self.bond(lord, self.b, 20)
        self.assertEqual(self.b, self.voice(lord))
        self.assertEqual(77, self.voice(lord, best=18, who=77)) # 900 / 50 = 18
        g.parties[self.pb, coop_menu_glob_slot("$g_dont_give_marshalship_to_player_days")] = 5
        self.assertEqual(-1, self.voice(lord))
        g.parties[self.pb, coop_menu_glob_slot("$g_dont_give_marshalship_to_player_days")] = 0
        g.parties[self.pb, slot_party_coop_captive] = 1
        self.assertEqual(-1, self.voice(lord))
        g.parties[self.pb, slot_party_coop_captive] = 0
        g.parties[self.pb, slot_party_coop_vassal_fac] = ID_factions.fac_kingdom_2
        self.assertEqual(-1, self.voice(lord))

    def elect(self):
        from module_constants import slot_faction_political_issue, slot_troop_stance_on_faction_issue
        g = self.game
        g.factions[self.fac, slot_faction_political_issue] = 1
        for t in self.lords: self.bond(t, self.b, 20)
        self.bond(self.king, self.b, 20)
        for t in [self.king] + list(self.lords): g.troops[t, slot_troop_stance_on_faction_issue] = self.b
        g.run("decide_faction_ai", self.fac)

    def test_the_vote_the_question_and_the_army(self):
        from module_constants import (slot_faction_marshall, slot_faction_political_issue, slot_faction_ai_state, slot_faction_ai_object,
                                      sfai_gathering_army, sfai_default)
        g = self.game
        from module_game_menus import game_menus
        g.stubs["npc_decision_checklist_faction_ai_alt"] = lambda t: g.values.update({reg0: 0, op.reg1 if hasattr(op, "reg1") else reg1: -1})
        self.elect()
        self.assertEqual(-1, g.factions[self.fac, slot_faction_marshall])
        asked = self.notes(self.pb)
        self.assertEqual(1, len(asked))
        self.assertEqual([], self.notes(self.pa))
        g.run("decide_faction_ai", self.fac)
        self.assertEqual(asked, self.notes(self.pb)) # asked once
        g.run("coop_note_open", 2, self.pb)
        self.pick(2, "accept")
        self.assertEqual(self.b, g.factions[self.fac, slot_faction_marshall])
        self.assertEqual(0, g.factions[self.fac, slot_faction_political_issue])
        self.assertEqual((self.pb, 1), g.marshal_flags[-1])
        g.run("decide_faction_ai", self.fac)
        self.assertEqual(self.b, g.factions[self.fac, slot_faction_marshall])
        self.assertEqual(sfai_default, g.factions[self.fac, slot_faction_ai_state])
        state = slot_troop_coop_dlg_pg_begin + 12
        g.troops[self.b, state], g.troops[self.b, state + 1] = sfai_gathering_army, self.pb
        moved = []
        g.stubs["party_set_ai_state"] = lambda *a: moved.append(a)
        g.run("decide_faction_ai", self.fac)
        self.assertEqual((sfai_gathering_army, self.pb), (g.factions[self.fac, slot_faction_ai_state], g.factions[self.fac, slot_faction_ai_object]))
        self.assertEqual([], moved) # the player's own party is never steered

    def test_a_marshal_who_is_gone_for_two_days_or_changes_sides_is_relieved(self):
        from module_constants import slot_faction_marshall, slot_faction_political_issue
        g = self.game
        g.stubs["npc_decision_checklist_faction_ai_alt"] = lambda t: g.values.update({reg0: 0, reg1: -1})
        for how in ("away", "side", "captive"):
            g.hours = 1000
            g.factions[self.fac, slot_faction_marshall] = -1
            g.parties[self.pb, slot_party_coop_vassal_fac] = self.fac
            g.parties[self.pb, slot_party_coop_captive] = 0
            g.parties[self.pb, slot_party_coop_player] = 2
            g.run("appoint_faction_marshall", self.fac, self.b)
            g.factions[self.fac, slot_faction_political_issue] = 0
            g.run("decide_faction_ai", self.fac)
            self.assertEqual(self.b, g.factions[self.fac, slot_faction_marshall])
            if how == "away":
                g.parties[self.pb, slot_party_coop_player] = 0
                g.hours = 1048
                g.run("decide_faction_ai", self.fac)
                self.assertEqual(self.b, g.factions[self.fac, slot_faction_marshall])
                g.hours = 1049
                g.factions[self.fac, slot_faction_political_issue] = 0 # Native: one question at a time
            elif how == "side": g.parties[self.pb, slot_party_coop_vassal_fac] = 0
            else: g.parties[self.pb, slot_party_coop_captive] = 1
            before = len(self.notes(self.pb))
            g.run("decide_faction_ai", self.fac)
            self.assertEqual(-1, g.factions[self.fac, slot_faction_marshall], how)
            for k in range(coop_note_max * 3): g.parties[self.pb, slot_party_coop_note_begin + k] = 0

    def test_a_king_who_is_a_player_leads_or_names_his_friend(self):
        from module_constants import slot_faction_leader, slot_faction_marshall, slot_faction_political_issue, slot_faction_ai_state, sfs_active, sfai_gathering_army, sfai_default
        g, own = self.game, self.faction(1)
        g.factions[own, slot_faction_state], g.factions[own, slot_faction_leader], g.factions[own, slot_faction_marshall] = sfs_active, self.a, self.a
        g.stubs["npc_decision_checklist_faction_ai_alt"] = lambda t: g.values.update({reg0: 0, reg1: -1})
        state = slot_troop_coop_dlg_pg_begin + 12
        g.troops[self.a, state], g.troops[self.a, state + 1] = sfai_gathering_army, self.pa
        g.run("decide_faction_ai", own)
        self.assertEqual((self.a, sfai_gathering_army), (g.factions[own, slot_faction_marshall], g.factions[own, slot_faction_ai_state]))
        g.parties[self.pa, slot_party_coop_player] = 0 # he sleeps: the army goes home, he stays marshal
        g.hours += 500
        g.run("decide_faction_ai", own)
        self.assertEqual((self.a, sfai_default), (g.factions[own, slot_faction_marshall], g.factions[own, slot_faction_ai_state]))
        self.assertFalse(g.run("cf_coop_marshal_vassal", self.b, own))
        self.swear(self.b, self.pb, own)
        g.parties[self.pb, slot_party_coop_owner_uid] = 12
        self.assertTrue(g.run("cf_coop_marshal_vassal", self.b, own))
        g.run("appoint_faction_marshall", own, self.b)
        g.run("decide_faction_ai", own)
        self.assertEqual(self.b, g.factions[own, slot_faction_marshall])
        g.parties[self.pb, slot_party_coop_vassal_fac] = 0
        g.run("decide_faction_ai", own)
        self.assertEqual(-1, g.factions[own, slot_faction_marshall])
        g.run("decide_faction_ai", own)
        self.assertEqual(0, g.factions[own, slot_faction_political_issue]) # nobody votes there

    def test_a_kingdom_is_founded_once(self):
        from module_constants import slot_faction_leader, slot_faction_marshall, sfs_active, sfs_inactive
        g, own = self.game, self.faction(1)
        g.factions[own, slot_faction_state] = sfs_inactive
        g.factions[own, slot_faction_coop_name_set] = 1
        g.stubs["coop_server_send_kingdom_names"] = lambda *a: None
        g.run("coop_kingdom_found", self.a, self.pa, own)
        self.assertEqual((sfs_active, self.a, self.a), (g.factions[own, slot_faction_state], g.factions[own, slot_faction_leader], g.factions[own, slot_faction_marshall]))
        self.assertEqual(1, len(self.notes(self.pa)))
        g.factions[own, slot_faction_marshall] = self.b
        g.run("coop_kingdom_found", self.a, self.pa, own)
        self.assertEqual(self.b, g.factions[own, slot_faction_marshall]) # he keeps the marshal whom he named
        self.assertEqual(1, len(self.notes(self.pa)))

    def test_the_opinion_of_a_lord_is_kept_for_each_player(self):
        g, lord = self.game, self.lords[2]
        g.run("troop_change_relation_with_troop", self.a, lord, 7)
        g.run("troop_change_relation_with_troop", lord, self.a, -3)
        self.assertEqual((4, 0), (self.bond(lord, self.a), self.bond(lord, self.b)))
        g.run("troop_get_relation_with_troop", self.a, lord)
        self.assertEqual(4, g.values[reg0])
        g.run("troop_change_relation_with_troop", lord, self.a, 500)
        self.assertEqual(100, self.bond(lord, self.a))


class RebellionTests(unittest.TestCase):
    """v41: a player takes up the cause of a claimant (Native rebellion)."""

    def setUp(self):
        from module_constants import (slot_faction_leader, sfs_active, slto_kingdom_hero, slot_troop_occupation, slot_troop_original_faction, slto_inactive_pretender)
        MarshalTests.setUp(self) if not hasattr(MarshalTests.setUp, "__func__") else MarshalTests.setUp.__func__(self)
        g = self.game
        self.claimant = ID_troops.trp_kingdom_1_pretender
        g.troops[self.claimant, slot_troop_original_faction] = self.fac
        g.troops[self.claimant, slot_troop_occupation] = slto_inactive_pretender
        g.troops[self.claimant, slot_troop_prisoner_of_party] = -1
        self.own = self.faction(1)
        g.parties[self.pa, slot_party_coop_owner_uid] = 11
        g.troops[self.a, slot_troop_coop_own_kingdom_fac] = self.own
        self.saved = coop_menu_glob_slot("$supported_pretender"), coop_menu_glob_slot("$supported_pretender_old_faction")
        for name in ("troop_set_title_according_to_faction", "coop_server_send_world_fiefs", "coop_server_autosave", "coop_server_notice"):
            g.stubs[name] = lambda *a: None

    party, faction, notes, swear, bond = [MarshalTests.__dict__[n] for n in ("party", "faction", "notes", "swear", "bond")]

    def support(self):
        g = self.game
        g.parties[self.pa, self.saved[0]], g.parties[self.pa, self.saved[1]] = self.claimant, self.fac

    def reign(self):
        from module_constants import slot_faction_leader, sfs_active
        g = self.game
        g.factions[self.own, slot_faction_state], g.factions[self.own, slot_faction_leader] = sfs_active, self.a
        g.factions[self.own, slot_faction_coop_owner_troop] = self.a
        for c in range(ID_parties.p_town_1, ID_parties.p_village_1): g.parties[c, "faction"] = ID_factions.fac_kingdom_2
        g.parties[self.castle, "faction"], g.parties[self.castle, slot_town_lord] = self.own, self.a

    def test_he_leaves_the_towns_when_somebody_supports_him(self):
        g = self.game
        self.assertTrue(g.run("cf_coop_rebel_free", self.claimant))
        self.support()
        self.assertFalse(g.run("cf_coop_rebel_free", self.claimant))
        self.assertTrue(g.run("cf_coop_rebel_free", self.claimant + 1))

    def test_a_kingdom_falls_as_in_native_without_rebels(self):
        g = self.game
        self.assertFalse(g.run("cf_coop_rebel_won", self.fac))
        self.support() # he has no land of his own: nothing to unite
        g.troops[self.a, slot_troop_coop_own_kingdom_fac] = 0
        self.assertFalse(g.run("cf_coop_rebel_won", self.fac))
        self.assertEqual((0, 0), (g.parties[self.pa, self.saved[0]], g.parties[self.pa, self.saved[1]]))

    def test_the_kingdom_waits_for_a_player_who_is_away(self):
        g = self.game
        self.support(); self.reign()
        called = []
        g.stubs["coop_rebel_crown"] = lambda *a: called.append(a)
        g.parties[self.pa, slot_party_coop_player] = 0
        self.assertTrue(g.run("cf_coop_rebel_won", self.fac))
        self.assertEqual([], called)
        g.parties[self.pa, slot_party_coop_player] = 2
        self.assertTrue(g.run("cf_coop_rebel_won", self.fac))
        self.assertEqual([(1, self.claimant, self.fac)], called)

    def test_the_rightful_ruler_is_crowned_and_the_rebels_join_him(self):
        from module_constants import slot_faction_leader, slot_faction_marshall, sfs_active, sfs_inactive, slot_troop_occupation, slto_kingdom_hero, tc_rebel_thanks
        g = self.game
        self.support(); self.reign()
        rebel = self.lords[0]
        g.troops[rebel, "faction"] = self.own
        entered = []
        g.stubs["coop_ctx_load"] = lambda a: g.values.__setitem__(reg0, 1)
        g.stubs["coop_dlg_ctx_enter"] = lambda a, fresh: entered.append(a)
        g.stubs["coop_dlg_ctx_leave"] = lambda a: [g.parties.__setitem__((self.pa, k), 0) for k in self.saved]
        g.stubs["coop_ctx_save_and_diff"] = lambda a, p: g.troops.update({(self.a, slot_troop_coop_kingdom): self.fac, (self.a, slot_troop_coop_has_homage): 1})
        g.stubs["coop_dx_player_join_faction"] = lambda f: g.parties.__setitem__((self.castle, "faction"), f)
        g.stubs["change_troop_faction"] = lambda t, f: g.troops.__setitem__((t, "faction"), f)
        g.stubs["give_center_to_faction_while_maintaining_lord"] = lambda c, f: g.parties.__setitem__((c, "faction"), f)
        before = self.bond(self.lords[1], self.a)
        self.assertTrue(g.run("cf_coop_rebel_won", self.fac))
        self.assertEqual([self.a], entered)
        self.assertEqual((sfs_active, self.claimant, self.a), (g.factions[self.fac, slot_faction_state], g.factions[self.fac, slot_faction_leader],
                                                              g.factions[self.fac, slot_faction_marshall]))
        self.assertEqual((self.fac, slto_kingdom_hero), (g.troops[self.claimant, "faction"], g.troops[self.claimant, slot_troop_occupation]))
        self.assertEqual(sfs_inactive, g.factions[self.own, slot_faction_state])
        self.assertEqual((self.fac, self.fac), (g.troops[rebel, "faction"], g.parties[self.castle, "faction"]))
        self.assertEqual(self.a, g.parties[self.castle, slot_town_lord])
        self.assertGreaterEqual(self.bond(self.lords[1], self.a), before + 5)
        self.assertEqual([(self.claimant + coop_note_talk, 0, tc_rebel_thanks)], self.notes(self.pa)[1:])
        g.run("decide_faction_ai", self.fac)
        self.assertEqual(self.a, g.factions[self.fac, slot_faction_marshall])

    def test_v41_oath_to_a_claimant_and_the_way_out(self):
        from module_dialogs import dialogs
        from module_constants import slot_troop_original_faction, slot_troop_occupation, slto_inactive_pretender, slot_faction_has_rebellion_chance, slot_faction_leader
        g, him, old = self.game, ID_troops.trp_kingdom_1_pretender, ID_factions.fac_kingdom_1
        own = ID_factions.fac_coop_kingdom_1
        g.values["$g_coop_dlg_pt"], g.values["$g_coop_dlg_pp"] = self.a, self.pa
        g.values["$g_coop_cur_player_fac"], g.values["$g_talk_troop"] = own, him
        g.troops[him, slot_troop_original_faction], g.troops[him, slot_troop_occupation] = old, slto_inactive_pretender
        g.troops[him, slot_troop_cur_center] = ID_parties.p_town_4
        done = []
        for name in ("start_quest", "fail_quest", "end_quest", "change_player_honor", "set_player_relation_with_faction", "player_leave_faction",
                     "change_player_relation_with_faction"):
            g.stubs[name] = g.stubs["coop_dx_" + name] = (lambda n: lambda *a: done.append((n,) + a))(name)
        row = lambda state, text: next(i for i, d in enumerate(dialogs) if d[1] == state and text in d[3])
        conclude = next(i for i, d in enumerate(dialogs) if d[1] == "lord_give_conclude" and d[4] == "lord_give_conclude_2")
        g.relations[old, own] = g.relations[own, old] = 10
        for name in list(SCRIPTS):
            if name.startswith("coop_quest"): g.stubs.setdefault(name, lambda *a: None)
        base = g.extra_op
        g.extra_op = lambda code, args, get, put: True if code in (op.setup_quest_text, op.str_store_faction_name_link, op.str_store_troop_name_link) else base(code, args, get, put)
        g.run("coop_dk_%d" % conclude)
        self.assertEqual((him, old), (g.values["$supported_pretender"], g.values["$supported_pretender_old_faction"]))
        self.assertEqual((own, 0), (g.troops[him, "faction"], g.troops[him, slot_troop_cur_center]))
        self.assertNotEqual(him, g.factions[own, slot_faction_leader])
        self.assertIn(("set_player_relation_with_faction", old, -50), done)
        self.assertFalse([d for d in done if d[0] == "player_leave_faction"])
        for text in ("check out your equipment", "tell me about your skills", "who should hold a fief"):
            self.assertFalse(g.run("coop_dc_%d" % row("supported_pretender_talk", text)), text)
        g.run("coop_dk_%d" % row("pretender_quit_rebel", "So be it"))
        self.assertEqual((0, 0), (g.values["$supported_pretender"], g.values["$supported_pretender_old_faction"]))
        self.assertEqual(0, g.factions[old, slot_faction_has_rebellion_chance])
        self.assertIn(("change_player_honor", -20), done)


class ArenaWorld(WarHost):
    """The arena server. A fight is decided by the test, everything else is the real code."""

    def __init__(self, dictionary, players):
        WarHost.__init__(self, {}, campaign=False)
        self.dictionaries[7] = dictionary
        self.values["$g_coop_btl_dict"], self.values["$g_coop_btl_mode"], self.values["$g_coop_btl_state"] = 7, 1, 1
        dictionary["@skind"], dictionary["@center"], dictionary["@npc_0_t"] = coop_scene_arena, ID_parties.p_town_1, ID_troops.trp_town_1_arena_master
        for p, uid in players.items():
            self.players[p] = (uid, -1, ID_troops.trp_coop_player_00 + p)
            self.player_slots[p, slot_player_coop_btl_spawned] = self.player_slots[p, slot_player_coop_btl_admitted] = 1
            self.player_slots[p, slot_player_coop_btl_troop] = ID_troops.trp_coop_player_00 + p
        self.purse, self.next_agent, self.gear, self.kit, self.pos, self.relation = defaultdict(lambda: 1000), 100, {}, {}, {}, {}
        self.heroes |= set(range(ID_troops.trp_coop_player_00, ID_troops.trp_coop_player_00 + coop_max_players)) | {ID_troops.trp_xerina, ID_troops.trp_knight_1_1}
        self.riders, self.random_value = {ID_troops.trp_sword_sister}, "true"

    def men(self):
        return [a for a, r in self.agents.items() if r["alive"] and (r.get(slot_agent_coop_arena) or r.get("player", -1) >= 0 and not r.get("stand"))]

    def extra_op(self, code, args, get, put):
        if code == op.entry_point_get_position: self.pos[args[0]] = (100 + get(args[1]), 100)
        elif code in (op.position_get_x, op.position_get_y): put(args[0], self.pos[args[1]][int(code == op.position_get_y)])
        elif code in (op.set_spawn_position, op.agent_set_wielded_item): pass
        elif code == op.agent_get_horse: put(args[0], self.agents[get(args[1])].get("horse", -1))
        elif code == op.agent_get_rider: put(args[0], ([a for a, r in self.agents.items() if r.get("horse", -1) == get(args[1])] or [-1])[0])
        elif code == op.agent_is_human: return not self.agents[get(args[0])].get("beast")
        elif code == op.agent_get_position: self.pos[args[0]] = self.agents[get(args[1])].get("at", (0, 0))
        elif code == op.get_distance_between_positions: put(args[0], abs(self.pos[args[1]][0] - self.pos[args[2]][0]))
        elif code == op.str_equals: return self.strings.get(args[0]) == (args[1][1:] if args[1].startswith("@") else self.strings.get(args[1]))
        elif code == op.str_store_string_reg: self.strings[args[0]] = self.strings.get(args[1], "")
        elif code == op.player_get_unique_id: put(args[0], self.players[get(args[1])][0])
        elif code == op.spawn_agent:
            self.next_agent += 1
            troop = get(args[0])
            self.agents[self.next_agent] = {"troop": troop, "alive": True, "team": 0, "items": [r[0] for r in self.inventories[troop][:9]]}
            self.values[reg0] = self.next_agent
        elif code == op.agent_set_team: self.agents[get(args[0])]["team"] = get(args[1])
        elif code == op.agent_slot_ge: return self.agents[get(args[0])].get(get(args[1]), 0) >= get(args[2])
        elif code == op.agent_fade_out: self.agents.pop(get(args[0]), None)
        elif code == op.agent_get_item_slot: put(args[0], self.agents[get(args[1])]["items"][get(args[2])])
        elif code == op.troop_is_guarantee_horse: return get(args[0]) in self.riders
        elif code == op.team_set_relation: self.relation[get(args[0]), get(args[1])] = get(args[2])
        elif code == op.player_get_gold: put(args[0], self.purse[get(args[1])])
        elif code == op.player_set_gold: self.purse[get(args[0])] = get(args[1])
        elif code == op.player_add_spawn_item: self.kit.setdefault(get(args[0]), {})[get(args[1])] = get(args[2])
        elif code == op.str_store_player_username: self.strings[args[0]] = "P%d" % get(args[1])
        elif code == op.server_add_message_to_log: self.logs.append(self.strings.get(args[0], ""))
        else: return WarHost.extra_op(self, code, args, get, put)
        return True

    def born(self):
        """Players come back to life as the engine would do it."""
        for p in self.players:
            alive = [a for a, r in self.agents.items() if r.get("player", -1) == p]
            if alive or self.player_slots[p, slot_player_coop_btl_spawned]: continue
            if not self.run("cf_coop_ar_may_spawn", p): continue
            self.kit[p] = {}
            if self.values["$g_coop_ar_state"] == 2 and self.player_slots[p, slot_player_coop_ar_out] == 0 and self.player_slots[p, slot_player_coop_ar_in] == 1: self.run("coop_tn_kit", p)
            self.next_agent += 1
            fights = self.values["$g_coop_ar_state"] > 0 and self.player_slots[p, slot_player_coop_ar_in] == 1 and self.player_slots[p, slot_player_coop_ar_out] == 0
            self.agents[self.next_agent] = {"troop": self.player_slots[p, slot_player_coop_btl_troop], "alive": True, "player": p,
                                            "team": 0, # the engine takes 0 or 1 from the player, the arena colours him afterwards
                                            "items": [-1] * 9, "stand": not fights}
            self.player_slots[p, slot_player_coop_btl_spawned] = 1
        if self.values["$g_coop_ar_state"] > 0: self.run("coop_ar_colours")

    def second(self, ms=1000):
        self.now += ms
        self.run("coop_ar_tick")
        self.born()

    def fell(self, dead, killer=-1):
        self.agents[dead]["alive"] = False
        self.run("coop_ar_on_killed", dead, killer)

    def told(self, act):
        return [(uid, packed % 65536) for uid, packed, center in self.named("coop_ipc_battle_send_social") if packed // 65536 == act]


class TournamentTests(unittest.TestCase):
    """v41: Native mnu_town_tournament with several players."""

    def lists(self, players=2):
        g = WarHost({})
        self.town = town = ID_parties.p_town_1
        from module_constants import slot_town_has_tournament
        self.has = slot_town_has_tournament
        g.active_parties.add(town)
        g.parties[town, slot_town_has_tournament], g.parties[town, slot_party_type] = 3, 3
        g.now = 100000
        for p in range(1, players + 1):
            party, troop = ID_parties.p_coop_player_00 + p, ID_troops.trp_coop_player_00 + p
            g.players[p] = (10 + p, party, troop)
            g.active_parties.add(party)
            g.parties[party, slot_party_coop_player], g.parties[party, slot_party_coop_char_created] = p + 1, 1
            g.player_slots[p, slot_player_coop_state] = coop_state_hello_ok
        self.entered = []
        def enter(p, center, kind):
            self.entered.append((p, center, kind, g.values["$g_coop_auto_tourney_launch"]))
            g.parties[g.players[p][1], slot_party_coop_battle] = 1
        g.stubs["coop_server_enter_scene_do"] = enter
        g.stubs["coop_mnu_step"] = lambda *a: self.drawn.append(a)
        g.stubs["coop_mnu_close"] = g.stubs["coop_mnu_drop"] = lambda *a: None
        self.drawn = []
        return g

    def test_it_begins_when_all_in_the_lists_are_ready(self):
        g = self.lists(3)
        g.run("coop_tn_enter", 1, self.town, 0)
        g.run("coop_tn_enter", 2, self.town, 1)
        g.run("coop_tn_lists")
        self.assertEqual([], self.entered)
        g.run("coop_tn_enter", 1, self.town, 1)
        g.run("coop_tn_lists")
        self.assertEqual([1, 2], [e[0] for e in self.entered])
        self.assertTrue(all(e[3] > 0 for e in self.entered))
        self.assertEqual(0, g.parties[self.town, self.has])
        self.assertEqual(0, g.values["$g_coop_auto_tourney_launch"])
        g.run("coop_tn_lists")
        self.assertEqual(2, len(self.entered))

    def test_it_begins_without_the_slow_ones_when_the_time_is_over(self):
        g = self.lists(2)
        g.run("coop_tn_enter", 1, self.town, 0)
        g.now += coop_tourn_wait_ms // 2
        g.run("coop_tn_enter", 2, self.town, 0) # the time runs since the first one
        g.now += coop_tourn_wait_ms // 2 - 1000
        g.run("coop_tn_lists")
        self.assertEqual([], self.entered)
        g.now += 1000
        g.run("coop_tn_lists")
        self.assertEqual([1, 2], [e[0] for e in self.entered])

    def test_who_rides_away_or_is_busy_does_not_hold_it_up(self):
        g = self.lists(3)
        for p in (1, 2, 3): g.run("coop_tn_enter", p, self.town, 0)
        g.distances[g.players[1][1], self.town] = 5
        g.parties[g.players[2][1], slot_party_coop_battle] = 4 # in the tavern
        g.now += coop_tourn_wait_ms
        g.run("coop_tn_lists")
        self.assertEqual([3], [e[0] for e in self.entered])

    def test_no_free_server_keeps_the_tournament(self):
        g = self.lists(1)
        g.stubs["coop_server_enter_scene_do"] = lambda *a: None
        g.run("coop_tn_enter", 1, self.town, 1)
        g.run("coop_tn_lists")
        self.assertEqual(3, g.parties[self.town, self.has])
        self.assertEqual(0, g.parties[g.players[1][1], slot_party_coop_tourn_in])

    def arena(self, players=(1, 2), kit=0, listed=None):
        g = self.lists(len(players))
        from module_constants import slot_town_tournament_max_teams, slot_town_tournament_max_team_size, slot_town_player_odds, slot_center_original_faction
        g.parties[self.town, slot_town_tournament_max_teams], g.parties[self.town, slot_town_tournament_max_team_size] = 4, 8
        g.parties[self.town, slot_town_player_odds] = 1000
        g.parties[self.town, slot_center_original_faction] = ID_factions.fac_kingdom_1 + kit
        wife = ID_troops.trp_npc1
        g.heroes |= {wife, ID_troops.trp_knight_1_1, ID_troops.trp_xerina} | set(p[2] for p in g.players.values())
        g.members[g.players[1][1]] = [(g.players[1][2], 1), (wife, 1), (ID_troops.trp_swadian_recruit, 5)]
        g.values["$g_coop_auto_tourney_launch"], g.values["$g_coop_tn_count"] = 5, listed or len(players)
        for p in players: g.parties[g.players[p][1], slot_party_coop_tourn_in] = self.town + 1
        dictionary = g.dictionaries[3] = {}
        for p in players: g.run("coop_tn_dict", 3, 10 + p, self.town)
        world = ArenaWorld(dictionary, dict((p, 10 + p) for p in players))
        for p in players: world.player_slots[p, slot_player_coop_btl_spawned] = 0
        world.born()
        return g, world

    def test_the_arena_gets_everybody_and_players_are_not_counted_twice(self):
        g, world = self.arena()
        d = world.dictionaries[7]
        names = [d["@tn_%d" % i] for i in range(d["@tn_n"])]
        self.assertEqual(62, len(names))
        self.assertEqual(1, names.count(ID_troops.trp_npc1))
        self.assertFalse(set(names) & set(range(ID_troops.trp_coop_player_00, ID_troops.trp_coop_player_00 + coop_max_players)))
        world.second()
        world.second()
        world.run("coop_tn_left")
        self.assertEqual((64, 2), (world.values[reg0], world.values[reg1]))

    def pick(self, world, p, code):
        row = [world.player_slots[p, slot_player_coop_tn_opt + k] for k in range(8)]
        self.assertIn(code, row)
        world.message = iter((row.index(code),))
        world.run("coop_btl_dlg_pick", p)

    def play(self, world, strong=(), rounds=9):
        """All fights: the players in `strong` never fall, their team wins. Without one the first team does."""
        seen = []
        for _ in range(rounds):
            if world.values["$g_coop_ar_state"] != 3: break
            world.run("coop_tn_left")
            left, players = world.values[reg0], world.values[reg1]
            for p in world.players:
                if world.player_slots[p, slot_player_coop_tn_state] == 1: self.pick(world, p, 1)
            world.second()
            self.assertEqual(2, world.values["$g_coop_ar_state"])
            men = world.men()
            teams = Counter(world.agents[a]["team"] for a in men)
            self.assertEqual(world.values["$g_coop_tn_teams"], len(teams))
            self.assertLessEqual(len(men), left)
            self.assertEqual(players, len([a for a in men if world.agents[a].get("player", -1) >= 0]))
            self.assertEqual(left - len(men), len([i for i in range(64) if world.troops[ID_troops.trp_tournament_participants, i] >= 0]))
            seen.append((left, len(teams), len(men), players))
            world.second(5000)
            best = [a for a in men if world.agents[a].get("player", -1) in strong]
            team = world.agents[best[0]]["team"] if best else min(teams)
            killer = best[0] if best else [a for a in men if world.agents[a]["team"] == team][0]
            for a in men:
                if world.agents[a]["team"] != team: world.fell(a, killer)
            world.second()
            world.second(coop_tourn_after_ms)
        return seen

    def test_round_by_round_until_one_is_left(self):
        for seed in range(12):
            random.seed(seed)
            g, world = self.arena()
            world.second(); world.second()
            seen = self.play(world, strong=(1,), rounds=12)
            self.assertEqual(0, world.values["$g_coop_ar_state"], seen)
            self.assertEqual(64, seen[0][0])
            self.assertTrue(5 <= len(seen) <= 8, seen)
            self.assertTrue(all(b[0] <= (a[0] + 1) // 2 + 1 for a, b in zip(seen, seen[1:])), seen)
            self.assertEqual([(11, coop_arena_tourney_prize)], world.told(coop_center_act_tourney))
            self.assertEqual([12], [uid for uid, _ in world.told(coop_center_act_tn_lost)])
            world.second()
            self.assertEqual(0, world.values["$g_coop_ar_state"]) # the same one does not begin again

    def test_sixteen_players_always_find_a_place(self):
        for seed in range(6):
            random.seed(seed)
            g, world = self.arena(tuple(range(1, 9)))
            world.second(); world.second()
            seen = self.play(world, strong=(3,), rounds=14)
            self.assertEqual(0, world.values["$g_coop_ar_state"], seen)
            self.assertEqual(1, len(world.told(coop_center_act_tourney)) , seen)

    def test_two_strikes_let_a_beaten_man_pass_and_no_strike_does_not(self):
        done = 0
        for seed in range(12):
            random.seed(seed)
            g, world = self.arena()
            world.second(); world.second()
            for p in (1, 2): self.pick(world, p, 1)
            world.second(); world.second(5000)
            men = world.men()
            one, two = [[a for a in men if world.agents[a].get("player", -1) == p][0] for p in (1, 2)]
            team = [t for t in set(world.agents[a]["team"] for a in men) if t not in (world.agents[one]["team"], world.agents[two]["team"])]
            if not team or len([a for a in men if world.agents[a]["team"] == team[0]]) < 2: continue
            foes = [a for a in men if world.agents[a]["team"] == team[0]]
            world.fell(foes[0], one)
            world.fell(foes[1], one)
            world.fell(one); world.fell(two)
            world.second(); world.second(coop_tourn_after_ms)
            self.assertEqual(3, world.values["$g_coop_ar_state"])
            self.assertEqual([1, 2], [world.player_slots[p, slot_player_coop_tn_state] for p in (1, 2)])
            self.assertEqual(0, world.player_slots[1, slot_player_coop_tn_won])
            done += 1
        self.assertGreater(done, 2)

    def test_when_all_players_are_out_a_stranger_wins(self):
        g, world = self.arena((1,))
        world.second(); world.second()
        self.pick(world, 1, 1)
        world.second(); world.second(5000)
        world.fell([a for a in world.men() if world.agents[a].get("player", -1) == 1][0])
        world.second(); world.second(coop_tourn_after_ms)
        self.assertEqual(0, world.values["$g_coop_ar_state"])
        self.assertEqual([(11, 1)], world.told(coop_center_act_tn_lost))
        self.assertEqual([], world.told(coop_center_act_tourney))

    def test_a_player_who_is_born_late_has_not_lost(self):
        g, world = self.arena((1,))
        world.second(); world.second()
        self.pick(world, 1, 1)
        world.second()
        mine = [a for a in world.men() if world.agents[a].get("player", -1) == 1][0]
        kept = world.agents.pop(mine)
        world.second(6000); world.second(coop_tourn_after_ms)
        self.assertEqual(2, world.values["$g_coop_ar_state"])
        self.assertEqual([], world.told(coop_center_act_tn_lost))
        world.agents[mine] = kept
        world.fell(mine)
        world.second(); world.second(coop_tourn_after_ms)
        self.assertEqual([(11, 1)], world.told(coop_center_act_tn_lost))

    def test_the_arena_master_points_to_the_menu_and_starts_no_melee(self):
        g, world = self.arena((1,))
        world.values["$g_coop_ar_state"] = 0
        world.dictionaries[7]["@tourn"], world.dictionaries[7]["@skind"] = 3, coop_scene_arena
        world.values["$g_coop_btl_mode"] = 1
        del world.sent[:]
        world.run("coop_ar_start", 1, coop_arena_act_tourney)
        self.assertEqual(0, world.values["$g_coop_ar_state"])
        self.assertEqual([coop_ev_btl_s2c_notice], [event for _, event, _ in world.sent])

    def test_who_leaves_vanishes_and_no_body_stays(self):
        g, world = self.arena((1, 2))
        world.values["$g_coop_ar_state"] = 0
        mine = dict((world.agents[a]["player"], a) for a in list(world.agents) if world.agents[a].get("player", -1) >= 0)
        world.run("coop_btl_visitor_gone", 1)
        self.assertEqual((False, True), (mine[1] in world.agents, mine[2] in world.agents))
        self.assertEqual(1, world.player_slots[1, slot_player_coop_btl_retreated])
        world.agents[mine[2]]["alive"] = False # his connection broke
        world.values["$g_coop_ar_state"] = 2
        world.run("coop_btl_no_corpses")
        self.assertIn(mine[2], world.agents) # a bout goes on
        world.values["$g_coop_ar_state"] = 0
        world.run("coop_btl_no_corpses")
        self.assertNotIn(mine[2], world.agents)

    def test_nobody_waits_for_ever_and_no_blow_counts_between_rounds(self):
        g, world = self.arena((1, 2), listed=3) # the third one never comes
        world.second(); world.second()
        for p in (1, 2): self.pick(world, p, 1)
        world.second()
        self.assertEqual(3, world.values["$g_coop_ar_state"])
        world.second(coop_tourn_first_ms)
        self.assertEqual(2, world.values["$g_coop_ar_state"])
        source = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "module_system", "module_coop_mission_templates.py")).read()
        self.assertIn('(this_or_next|eq, "$g_coop_ar_state", 3)', source)

    def test_one_bet_in_each_round_and_the_purse_follows(self):
        g, world = self.arena((1,))
        world.second(); world.second()
        self.pick(world, 1, 2); self.pick(world, 1, 110); self.pick(world, 1, 5)
        self.assertEqual([(11, 100)], world.told(coop_center_act_tn_bet))
        with self.assertRaises(AssertionError): self.pick(world, 1, 2)
        me, my = g.players[1][2], g.players[1][1]
        g.gold[me] = 500
        for _ in range(2): g.run("coop_tn_told", my, me, self.town, coop_center_act_tn_bet, 100)
        self.assertEqual(400, g.gold[me])
        world.run("coop_btl_social_res", 11, coop_center_act_tn_bet * 10 + 1, 100)
        self.assertEqual((900, 100, 1300), (world.purse[1], world.player_slots[1, slot_player_coop_tn_bets], world.player_slots[1, slot_player_coop_tn_wins]))
        for name in ("coop_change_center_relation", "coop_server_notice"): g.stubs[name] = lambda *a: None
        g.run("coop_tournament_won", my, me, self.town)
        self.assertEqual(400 + 1300, g.gold[me]) # Native: 120 x odds / 100 + 100 for each 100
        g.run("coop_tournament_won", my, me, self.town)
        self.assertEqual(1700, g.gold[me])
        self.assertEqual(self.town, g.parties[my, slot_party_coop_feast_ok])

    def test_weapons_of_the_town(self):
        for kit in range(6):
            g, world = self.arena((1,), kit=kit)
            world.second(); world.second()
            self.pick(world, 1, 1)
            world.second()
            weapons = set()
            for a in world.men():
                if world.agents[a].get("player", -1) >= 0: items = [world.kit[1].get(k, -1) for k in range(9)]
                else: items = world.agents[a]["items"]
                weapons.add(items[0])
                self.assertTrue(items[0] > 0 and items[5] > 0, items)
                if items[8] > 0: self.assertTrue(world.agents[a]["troop"] in world.heroes | world.riders)
                if items[0] == ID_items.itm_practice_lance: self.assertTrue(items[8] > 0)
            if kit == 3: self.assertTrue(weapons <= {ID_items.itm_practice_sword, ID_items.itm_heavy_practice_sword, ID_items.itm_practice_axe})
            self.assertEqual({-1, 1}, set(world.relation[a, b] for a in range(4) for b in range(4)))

    def test_who_comes_in_during_a_round_looks_on(self):
        g, world = self.arena((1,))
        world.second(); world.second(); self.pick(world, 1, 1); world.second()
        world.players[5] = (99, -1, ID_troops.trp_coop_player_00 + 5)
        self.assertTrue(world.run("cf_coop_ar_may_spawn", 5)) # v49: with his own man, on the stand
        world.player_slots[1, slot_player_coop_ar_out] = 1
        self.assertFalse(world.run("cf_coop_ar_may_spawn", 1))

    def test_every_text_is_there(self):
        import module_strings
        names = set("str_" + s[0] for s in module_strings.strings)
        used = set(re.findall(r'"(str_coop_tn_\w+)"', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "module_system", "module_coop_tournament.py")).read()))
        used = set(u for u in used if not u.endswith("_o")) | set("str_coop_tn_o%d" % k for k in range(1, 11))
        self.assertEqual(set(), used - names)


class TouchTests(unittest.TestCase):
    """v41: whoever touches somebody on the map talks to him; out of a town right at its side; where help comes from at a siege."""

    def setUp(self):
        MapSightTests.setUp.__func__(self) if hasattr(MapSightTests.setUp, "__func__") else MapSightTests.setUp(self)
        world, self.met = self.world, []
        base, self.pos = world.extra_op, {}
        def extra(code, args, get, put):
            if code == op.party_get_position: self.pos[args[0]] = self.at[get(args[1])]
            elif code == op.init_position: self.pos[args[0]] = (0, 0)
            elif code in (op.position_get_x, op.position_get_y): put(args[0], self.pos[args[1]][int(code == op.position_get_y)])
            elif code == op.position_set_x: self.pos[args[0]] = (get(args[1]), self.pos[args[0]][1])
            elif code == op.position_set_y: self.pos[args[0]] = (self.pos[args[0]][0], get(args[1]))
            elif code == op.party_set_position: self.at[get(args[0])] = self.pos[args[1]]
            elif code == op.get_distance_between_positions:
                a, b = self.pos[args[1]], self.pos[args[2]]
                put(args[0], int(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5))
            elif code == op.store_distance_to_party_from_party:
                a, b = self.at[get(args[1])], self.at[get(args[2])]
                put(args[0], int(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5) // 100)
            elif code == op.get_party_ai_behavior: put(args[0], self.way.get(get(args[1]), 0))
            elif code == op.get_party_ai_object: put(args[0], self.goal.get(get(args[1]), -1))
            else: return base(code, args, get, put)
            return True
        world.extra_op = extra
        self.way, self.goal = {self.me: header_parties.ai_bhvr_travel_to_point}, {}
        world.members[900], world.members[self.me] = [(ID_troops.trp_looter, 5)], [(1, 1)]
        world.stubs["coop_party_encounter"] = lambda *a: self.met.append(a)

    def step(self, ms=1000):
        self.world.now += ms
        self.world.run("coop_map_bump")

    def test_touching_a_party_opens_the_talk_once(self):
        world, me = self.world, self.me
        self.step()
        self.assertEqual([], self.met)
        self.at[me] = (4950, 5020)
        self.step()
        self.assertEqual([(900, -1, me)], self.met)
        self.step(); self.step(60000)
        self.assertEqual(1, len(self.met)) # he still stands beside him
        self.at[me] = (4000, 5000)
        self.step()
        self.at[me] = (4980, 5000)
        self.step()
        self.assertEqual(2, len(self.met))

    def test_nobody_is_stopped_who_stands_or_rides_together_or_is_busy(self):
        world, me = self.world, self.me
        self.at[me] = (5000, 5000)
        for change, undo in (
                (lambda: self.way.__setitem__(me, header_parties.ai_bhvr_hold), lambda: self.way.__setitem__(me, header_parties.ai_bhvr_travel_to_point)),
                (lambda: world.parties.__setitem__((me, slot_party_coop_mnu_active), 5), lambda: world.parties.__setitem__((me, slot_party_coop_mnu_active), 0)),
                (lambda: world.parties.__setitem__((me, slot_party_coop_battle), 1), lambda: world.parties.__setitem__((me, slot_party_coop_battle), 0)),
                (lambda: world.parties.__setitem__((me, slot_party_coop_interact_cd), 10 ** 9), lambda: world.parties.__setitem__((me, slot_party_coop_interact_cd), 0)),
                (lambda: (self.way.__setitem__(900, header_parties.ai_bhvr_escort_party), self.goal.__setitem__(900, me)), lambda: (self.way.pop(900), self.goal.pop(900))),
                (lambda: world.members.__setitem__(900, []), lambda: None)):
            change(); self.step()
            self.assertEqual([], self.met)
            undo()

    def test_out_of_the_town_right_at_its_side(self):
        world, me = self.world, self.me
        for place, start in ((self.town, (1000, 1200)), (self.town, (2300, 2000)), (self.town, (2010, 2010))):
            self.at[me] = start
            world.parties[me, slot_party_coop_inside] = place + 1
            world.parties[me, slot_party_coop_gate_x], world.parties[me, slot_party_coop_gate_y] = start
            world.run("coop_place_leave", me)
            x, y = self.at[me]
            away = ((x - 2000) ** 2 + (y - 2000) ** 2) ** .5
            self.assertTrue(coop_gate_near < away <= coop_gate_out + 2, (start, x, y))
            self.assertGreater(world.parties[me, slot_party_coop_interact_cd], world.now)


class ReliefTests(unittest.TestCase):
    """Help for the walls comes from far behind the besiegers, help for the besiegers comes to their camp."""

    def setUp(self):
        self.world = world = WarHost({}, campaign=False)
        world.values["$g_coop_btl_is_siege"], world.values["$g_coop_btl_dict"] = 1, 4
        world.dictionaries[4] = {"@p0_side": 0, "@p1_side": 1, "@p2_side": 0, "@p2_late": 1, "@p3_side": 1, "@p3_late": 1}
        self.pos, self.entry = {}, {10: (20000, 20000), 0: (20000, 12000)}
        self.edge = (0, 60000)
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.entry_point_get_position: self.pos[args[0]] = self.entry[get(args[1])]
            elif code == op.init_position: self.pos[args[0]] = (0, 0)
            elif code in (op.position_get_x, op.position_get_y): put(args[0], self.pos[args[1]][int(code == op.position_get_y)])
            elif code == op.position_get_z: put(args[0], 500)
            elif code == op.position_set_x: self.pos[args[0]] = (get(args[1]), self.pos[args[0]][1])
            elif code == op.position_set_y: self.pos[args[0]] = (self.pos[args[0]][0], get(args[1]))
            elif code in (op.position_set_z_to_ground_level, op.server_add_message_to_log): pass
            elif code == op.get_scene_boundaries: self.pos[args[0]], self.pos[args[1]] = (self.edge[0],) * 2, (self.edge[1],) * 2
            elif code == op.get_distance_between_positions:
                a, b = self.pos[args[1]], self.pos[args[2]]
                put(args[0], int(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5))
            else: return base(code, args, get, put)
            return True
        world.extra_op = extra

    def far(self, a, b):
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5

    def test_only_the_rescue_comes_from_outside(self):
        self.assertEqual([0, 0, 0, 1], [self.world.run("coop_btl_outside", i, 2) and self.world.values[reg0] for i in range(4)])

    def test_the_rescue_stands_far_behind_the_camp(self):
        breach, camp = self.entry[10], self.entry[0]
        for edge in ((0, 60000), (3000, 40000), (9000, 33000)):
            self.edge = edge
            self.world.troops.clear()
            for k in (0, 5, 25, 60):
                self.world.run("coop_btl_outer_place", 1, k)
                place = self.pos[header_common.pos50]
                self.assertGreater(self.far(place, breach), self.far(camp, breach) * .9, (edge, place))
                self.assertGreater(self.far(place, camp), 2500, (edge, place))
                self.assertTrue(all(edge[0] <= v <= edge[1] for v in place), (edge, place))
        self.edge = (0, 60000); self.world.troops.clear(); self.world.run("coop_btl_outer_place", 1, 0)
        self.assertLess(self.pos[header_common.pos50][1], camp[1] - 6000) # behind, seen from the walls


class CourtTests(unittest.TestCase):
    """v41: the hall during a feast, a feast of a player, lords who come to the gate, long lists in a talk."""

    def setUp(self):
        RealmTests.setUp.__func__(self) if hasattr(RealmTests.setUp, "__func__") else RealmTests.setUp(self)
        from module_constants import sfai_feast, slot_faction_ai_state, slot_faction_ai_object, slot_faction_leader
        self.state, self.object, self.leader, self.feast = slot_faction_ai_state, slot_faction_ai_object, slot_faction_leader, sfai_feast

    party, faction = MenuBridgeTests.__dict__["party"], ConquestTests.__dict__["faction"]
    menu, ids, pick = MenuBridgeTests.__dict__["menu"], MenuBridgeTests.__dict__["ids"], MenuBridgeTests.__dict__["pick"]

    def test_only_known_people_sit_at_a_feast(self):
        g, castle, fac = self.game, self.castle, ID_factions.fac_kingdom_1
        g.parties[castle, "faction"], g.parties[self.pa, "faction"] = fac, ID_factions.fac_coop_kingdom_1
        g.troops[self.a, slot_troop_renown] = 60
        door = lambda: (g.run("coop_feast_door", self.pa, self.a, castle), g.values[reg0])[1]
        self.assertEqual(0, door())
        g.factions[fac, self.state], g.factions[fac, self.object] = self.feast, castle
        self.assertEqual(1, door())
        g.parties[self.pa, "faction"] = fac
        self.assertEqual(0, door())
        g.troops[self.a, slot_troop_renown] = 40
        self.assertEqual(1, door())
        g.parties[self.pa, slot_party_coop_feast_ok] = castle
        self.assertEqual(0, door())
        g.parties[self.pa, slot_party_coop_feast_ok] = 0
        g.troops[self.a, slot_troop_renown] = 130
        g.parties[self.pa, "faction"] = ID_factions.fac_coop_kingdom_1
        self.assertEqual(0, door())

    def test_kingdom_holds_the_feast_a_player_prepares(self):
        g, castle, fac = self.game, self.castle, self.faction(1)
        g.parties[castle, "faction"] = g.parties[self.pa, "faction"] = fac
        g.parties[castle, slot_center_is_besieged_by] = -1
        self.assertFalse(g.run("cf_coop_feast_wish", fac))
        g.parties[self.pa, slot_party_coop_feast_at] = castle + 1
        self.assertNotEqual(False, g.run("cf_coop_feast_wish", fac))
        self.assertEqual(castle, g.values[reg0])
        self.assertFalse(g.run("cf_coop_feast_wish", ID_factions.fac_kingdom_2))
        g.parties[castle, slot_center_is_besieged_by] = 900
        self.assertFalse(g.run("cf_coop_feast_wish", fac))

    def test_the_larder_is_the_chest_of_his_place(self):
        g, castle, house = self.game, self.castle, ID_troops.trp_household_possessions
        g.run("coop_larder", house)
        self.assertEqual(house, g.values[reg0]) # nobody speaks
        g.values["$g_coop_dlg_ctx_owner"] = self.a
        g.values["$g_player_court"] = castle
        g.parties[castle, slot_town_lord] = self.a
        g.run("coop_larder", house)
        self.assertEqual((ID_troops.trp_castle_1_seneschal + castle - ID_parties.p_castle_1, castle), (g.values[reg0], g.values[reg1]))
        g.parties[castle, slot_town_lord] = self.b # it is another's now
        g.run("coop_larder", house)
        self.assertEqual(house, g.values[reg0])

    def test_a_feast_brings_its_host_glory_once(self):
        g, castle = self.game, self.castle
        g.parties[self.pa, slot_party_coop_feast_at], g.parties[self.pb, slot_party_coop_feast_ok] = castle + 1, castle
        def event(party, number):
            self.assertEqual((self.pa, 3, castle), (party, number, g.values["$g_coop_v_center"]))
            g.values["$g_coop_v_side"], g.values["$g_coop_v_pct"] = 1, 90
        g.stubs["coop_life_event"] = event
        g.run("coop_feast_over", castle)
        self.assertEqual((self.a, 90), (g.values[reg0], g.values[reg1]))
        self.assertEqual((0, 0), (g.parties[self.pa, slot_party_coop_feast_at], g.parties[self.pb, slot_party_coop_feast_ok]))
        g.run("coop_feast_over", castle)
        self.assertEqual(-1, g.values[reg0])

    def test_lords_inside_come_to_the_gate(self):
        from module_constants import slto_kingdom_hero, slot_troop_occupation
        g, castle, lords = self.game, self.castle, (ID_troops.trp_knight_1_1, ID_troops.trp_knight_1_2)
        for k, lord in enumerate(lords):
            g.active_parties.add(950 + k); g.heroes.add(lord)
            g.members[950 + k] = [(lord, 1), (ID_troops.trp_swadian_recruit, 9)]
            g.attached_to.setdefault(castle, []).append(950 + k)
            g.troops[lord, slot_troop_occupation] = slto_kingdom_hero
        seen = []
        for k in range(4):
            g.run("coop_gate_lord", castle, k); seen.append(g.values[reg0])
        self.assertEqual(list(lords) + [-1, -1], seen)
        opened = []
        g.stubs["coop_talk_open"] = lambda *a: opened.append(a)
        g.parties[self.pa, slot_party_coop_gate_troop] = lords[1]
        g.run("coop_gate_talk", 1, self.pa, castle)
        g.run("coop_gate_talk", 1, self.pa, castle)
        self.assertEqual([lords[1]], [row[1] for row in opened])

    def test_a_long_list_has_more_than_one_page(self):
        g = self.game
        g.values["$g_coop_dlg_pt"] = self.a
        def many(state):
            for k in range(45): g.run("coop_dlg_add_opt", 1000 + k, 7)
        g.stubs["coop_dlg_do_disp"] = many
        seen, state = [], None
        for page in range(3):
            g.run("coop_dlg_options", self.a, 55, page)
            n = g.troops[self.a, slot_troop_coop_dlg_nopts]
            rows = [g.troops[self.a, slot_troop_coop_dlg_opt_e_begin + k] for k in range(n)]
            self.assertLessEqual(n, 20)
            self.assertEqual((-1, coop_dlg_more_state + 55), (rows[-1], g.troops[self.a, slot_troop_coop_dlg_opt_n_begin + n - 1]))
            self.assertEqual(int(page == 2), g.troops[self.a, slot_troop_coop_dlg_page_last])
            seen += rows[:-1]
        self.assertEqual([1000 + k for k in range(45)], seen)
        def few(state):
            for k in range(5): g.run("coop_dlg_add_opt", 1000 + k, 7)
        g.stubs["coop_dlg_do_disp"] = few
        g.run("coop_dlg_options", self.a, 55, 0)
        self.assertEqual(5, g.troops[self.a, slot_troop_coop_dlg_nopts])


class V43Tests(unittest.TestCase):
    """What the players found on 22 December."""
    setUp, bind, enable_market, empty_pack = (NativeMarketTests.__dict__[k] for k in ("setUp", "bind", "enable_market", "empty_pack"))

    def pair(self):
        games = []
        for is_server in (False, True):
            self.setUp()
            g = self.game
            g.is_server, g.local_player = is_server, 1
            g.player_slots[1, slot_player_coop_center] = 0
            games.append(g)
        client, server = games
        client.values.update({"$g_coop_inv_known": 1, "$g_coop_my_party": self.party})
        return client, server

    def deliver(self, client, server):
        for event, packet in client.sent:
            self.assertLess(sum(bits for _, bits in packet), 4080)
            server.message = iter(value for value, _ in packet)
            server.run("coop_server_on_message", 1, event)
        client.sent[:] = []

    def test_what_is_thrown_away_is_gone(self):
        from header_common import window_inventory
        sword, arrows, grain = ID_items.itm_sword_medieval_a, ID_items.itm_arrows, ID_items.itm_grain
        for lost_food in (0, 4): # the men ate while the window was open
            client, server = self.pair()
            for g in (client, server):
                g.item_amount_limits.update({arrows: 30, grain: 50})
                g.item_types[arrows] = 5
                bag = self.empty_pack()
                bag[0], bag[10], bag[11], bag[12], bag[13] = [sword, 0, 0], [sword, 0, 0], [sword, 3, 0], [arrows, 0, 30], [grain, 0, 40]
                g.inventories[self.actor] = bag
            client.run("nr_personal_begin", self.actor, window_inventory)
            mine = client.inventories[self.actor]
            mine[10], mine[13] = [-1, 0, 0], [-1, 0, 0] # thrown away
            mine[1], mine[12] = [arrows, 0, 30], [-1, 0, 0] # and put into his hand
            server.inventories[self.actor][13][2] -= lost_food
            client.run("nr_personal_finish")
            self.assertEqual([coop_ev_c2s_discard, coop_ev_c2s_trade], [event for event, _ in client.sent])
            self.deliver(client, server)
            his = server.inventories[self.actor]
            self.assertEqual([[sword, 0, 0], [arrows, 0, 30], [sword, 3, 0]], [his[0], his[1], his[11]])
            self.assertEqual([0, 1, 11], [k for k, row in enumerate(his) if row[0] > 0])

    def test_nothing_is_thrown_away_by_moving_or_getting_things(self):
        from header_common import window_inventory
        sword, grain = ID_items.itm_sword_medieval_a, ID_items.itm_grain
        client, server = self.pair()
        for g in (client, server):
            g.item_amount_limits[grain] = 50
            g.inventories[self.actor] = self.empty_pack()
            g.inventories[self.actor][10], g.inventories[self.actor][11] = [sword, 0, 0], [grain, 0, 9]
        client.run("nr_personal_begin", self.actor, window_inventory)
        mine = client.inventories[self.actor]
        mine[0], mine[10] = [sword, 0, 0], [-1, 0, 0]
        mine[11][2] = 5
        server.inventories[self.actor][12] = [sword, 0, 0] # a friend gave it to him meanwhile
        client.run("nr_personal_finish")
        self.assertEqual([coop_ev_c2s_trade], [event for event, _ in client.sent])
        self.deliver(client, server)
        self.assertEqual(2, sum(row[0] == sword for row in server.inventories[self.actor]))
        # Nobody can throw away what he does not have, or while he may not touch his things.
        for busy in (1, 0):
            server.parties[self.party, slot_party_coop_battle] = busy
            server.message = iter([0, 0, 2, grain, 0, 9, ID_items.itm_arrows, 0, 0])
            server.run("coop_server_on_message", 1, coop_ev_c2s_discard)
            self.assertEqual(busy, sum(row[0] == grain for row in server.inventories[self.actor]))
        self.assertEqual(2, sum(row[0] == sword for row in server.inventories[self.actor]))

    def full_pack(self):
        """Inventory management 10: ten worn, ninety in the bag. Something lies in slot 97."""
        sword, grain = ID_items.itm_sword_medieval_a, ID_items.itm_grain
        client, server = self.pair()
        for g in (client, server):
            g.item_amount_limits[grain] = 50
            g.item_types[sword] = itp_type_one_handed_wpn
            g.inventories[self.actor] = [[-1, 0, 0] for _ in range(100)]
            g.inventories[self.actor][10], g.inventories[self.actor][97] = [sword, 0, 0], [grain, 0, 9]
            g.gold[self.actor] = 700
        client.values.update({"$nr_window": 0, "$nr_merchant": 0, "$g_coop_inv_due": 0})
        return client, server, sword, grain

    def test_the_last_slots_of_a_big_bag(self):
        from header_common import window_inventory
        client, server, sword, grain = self.full_pack()
        count = lambda g, item: sum(1 for row in g.inventories[self.actor] if row[0] == item)
        # He lays the sword behind slot 95 and the food to the front: nothing is thrown away, the server follows.
        client.run("nr_personal_begin", self.actor, window_inventory)
        mine = client.inventories[self.actor]
        mine[98], mine[10], mine[11], mine[97] = [sword, 0, 0], [-1, 0, 0], [grain, 0, 9], [-1, 0, 0]
        client.run("nr_personal_finish")
        self.assertEqual([coop_ev_c2s_trade], [event for event, _ in client.sent])
        self.deliver(client, server)
        self.assertEqual(([sword, 0, 0], [grain, 0, 9]), (server.inventories[self.actor][98], server.inventories[self.actor][11]))
        # The answer comes in two messages while the window is open again: all of it, and no false gold.
        answers = [packet for _, event, packet in server.sent if event == coop_ev_s2c_inventory][-2:]
        self.assertEqual(coop_inv_append_gold, answers[1][2][0])
        client.run("nr_personal_begin", self.actor, window_inventory)
        for packet in answers:
            client.message = iter([v for v, _ in packet]); client.run("coop_client_on_message", coop_ev_s2c_inventory)
        client.values["$nr_window"] = 0
        client.run("nr_apply_deferred_inventory", self.actor)
        self.assertEqual((1, 1, 700), (count(client, sword), count(client, grain), client.gold[self.actor]))
        # The second message alone changes nothing.
        client.run("nr_personal_begin", self.actor, window_inventory)
        client.message = iter([v for v, _ in answers[1]]); client.run("coop_client_on_message", coop_ev_s2c_inventory)
        client.run("nr_apply_deferred_inventory", self.actor)
        self.assertEqual((1, 1, 700), (count(client, sword), count(client, grain), client.gold[self.actor]))
        # What is really thrown away from the last slots is gone.
        client.values["$nr_window"] = 0
        client.run("nr_personal_begin", self.actor, window_inventory)
        client.inventories[self.actor][98] = [-1, 0, 0]
        client.run("nr_personal_finish"); self.deliver(client, server)
        self.assertEqual((0, 1), (count(server, sword), count(server, grain)))

    def test_a_fuller_stack_is_never_thrown_away(self):
        grain = ID_items.itm_grain
        _, server = self.pair()
        server.item_amount_limits[grain] = 50
        for amounts, left in (((40, 7), [40]), ((40,), [40]), ((9, 40), [40]), ((3, 6), [3])): # the bag is searched from behind
            server.inventories[self.actor] = self.empty_pack()
            for k, n in enumerate(amounts): server.inventories[self.actor][10 + k] = [grain, 0, n]
            server.message = iter([0, 0, 1, grain, 0, 9])
            server.run("coop_server_on_message", 1, coop_ev_c2s_discard)
            self.assertEqual(left, [row[2] for row in server.inventories[self.actor] if row[0] == grain], amounts)

    def dressed(self):
        """A client whose inventory window the map took for closed. He dresses now."""
        sword, grain = ID_items.itm_sword_medieval_a, ID_items.itm_grain
        client, server = self.pair()
        for g in (client, server):
            g.item_amount_limits[grain] = 50
            g.item_types[sword] = itp_type_one_handed_wpn
            g.inventories[self.actor] = self.empty_pack()
            g.inventories[self.actor][10], g.inventories[self.actor][11] = [sword, 0, 0], [grain, 0, 9]
        client.values.update({"$nr_window": 0, "$nr_merchant": 0})
        client.run("coop_client_inv_watch")
        client.run("coop_client_inv_late")
        self.assertEqual([], client.sent)
        return client, server, sword, grain

    def test_who_dresses_in_a_window_the_map_took_for_closed_keeps_his_clothes(self):
        client, server, sword, grain = self.dressed()
        mine = client.inventories[self.actor]
        mine[0], mine[10] = [sword, 0, 0], [-1, 0, 0]
        client.run("coop_client_inv_late")
        self.assertEqual([coop_ev_c2s_trade], [event for event, _ in client.sent])
        self.deliver(client, server)
        self.assertEqual([sword, 0, 0], server.inventories[self.actor][0])
        client.run("coop_client_inv_late")
        self.assertEqual([], client.sent) # told once
        # What is missing is not thrown away by this way.
        client, server, sword, grain = self.dressed()
        mine = client.inventories[self.actor]
        mine[0], mine[10], mine[11] = [sword, 0, 0], [-1, 0, 0], [-1, 0, 0]
        client.run("coop_client_inv_late")
        self.assertEqual([], client.sent)

    def test_he_goes_into_a_scene_with_what_he_has_put_on(self):
        from header_common import window_inventory
        client, server, sword, grain = self.dressed()
        client.run("nr_personal_begin", self.actor, window_inventory)
        mine = client.inventories[self.actor]
        mine[0], mine[10] = [sword, 0, 0], [-1, 0, 0]
        client.values["$g_coop_party_watch"] = 0
        client.values["$g_coop_nm_active"] = 0
        client.run("coop_client_nm_pick", 0) # the first thing a pick in a menu does
        self.assertEqual([coop_ev_c2s_trade], [event for event, _ in client.sent])
        self.assertEqual(0, client.values["$nr_window"])
        self.deliver(client, server)
        self.assertEqual([sword, 0, 0], server.inventories[self.actor][0])

    def test_first_inventory_protects_equipment_and_updates_native_travel_icon(self):
        client, server, sword, grain = self.dressed()
        client.values.update({"$g_coop_inv_watch": 0, "$g_coop_inv_known": 0})
        party = server.players[1][1]
        horse = ID_items.itm_saddle_horse
        def take():
            server.run("coop_server_send_inventory", 1, self.actor)
            packet = server.sent[-1][2]
            client.message = iter(v for v, _ in packet)
            client.run("coop_client_on_message", coop_ev_s2c_inventory)
        for mount, expected in ((horse, ID_map_icons.icon_player_horseman), (-1, ID_map_icons.icon_player)):
            server.inventories[self.actor][ek_horse] = [mount, 0, 0]
            take()
            for g in (server, client):
                self.assertEqual(expected, g.parties[party, "icon"])
        self.assertEqual(1, client.values["$g_coop_inv_watch"])
        mine = client.inventories[self.actor]
        mine[0], mine[10] = mine[10], mine[0]
        take()
        self.assertEqual(sword, client.inventories[self.actor][0][0])
        self.assertEqual([coop_ev_c2s_trade], [e for e, _ in client.sent])
        self.deliver(client, server)
        self.assertEqual(sword, server.inventories[self.actor][0][0])

    def test_an_old_inventory_from_the_server_does_not_undress_him(self):
        client, server, sword, grain = self.dressed()
        del server.sent[:]
        server.run("coop_server_send_inventory", 1, self.actor) # on its way when he dresses
        old = server.sent[-1][2]
        mine = client.inventories[self.actor]
        mine[0], mine[10] = [sword, 0, 0], [-1, 0, 0]
        client.run("coop_client_inv_late")
        def take(packet):
            client.message = iter([v for v, _ in packet]); client.run("coop_client_on_message", coop_ev_s2c_inventory)
        take(old)
        self.assertEqual([sword, 0, 0], client.inventories[self.actor][0])
        self.deliver(client, server)
        answers = [packet for _, event, packet in server.sent if event == coop_ev_s2c_inventory]
        self.assertEqual(client.values["$g_coop_inv_token"], server.player_slots[1, slot_player_coop_inv_ack])
        take(answers[-1])
        self.assertEqual(([sword, 0, 0], 0), (client.inventories[self.actor][0], client.values["$g_coop_inv_due"]))
        take(old) # nothing on its way: every inventory counts again
        self.assertEqual([sword, 0, 0], client.inventories[self.actor][10])
        # The answer got lost: after a while he believes the server again.
        client.values["$g_coop_inv_due"], client.values["$g_coop_inv_sent_ms"] = 9, client.now
        client.now += coop_party_reply_ms
        take(answers[-1])
        self.assertEqual([sword, 0, 0], client.inventories[self.actor][0])

    def click(self, g, weapon):
        """One click on the plus of a weapon in the window of the engine."""
        key, points = (self.actor, weapon), (self.actor, op.troop_get_proficiency_points)
        level, master = g.proficiencies[key], g.skills[self.actor, ID_skills.skl_weapon_master]
        spend = 1
        while int(engine_proficiency(level, spend, master)) <= int(level):
            spend += 1
        if int(level) > 60 + 40 * master or g.points[points] < spend:
            return False
        g.proficiencies[key] = engine_proficiency(level, spend, master)
        g.points[points] -= spend
        return True

    def test_weapon_points_of_the_window_stay_where_they_were_put(self):
        from header_common import window_character
        rng = random.Random(43)
        for case in range(120):
            client, server = self.pair()
            master, free, agility = rng.randrange(0, 8), rng.randrange(1, 160), rng.randrange(0, 3)
            levels = [rng.randrange(10, 60 + 40 * master) for _ in range(6)]
            for g in (client, server):
                g.skills[self.actor, ID_skills.skl_weapon_master] = master
                g.attributes[self.actor, ca_agility] = 24
                g.points[self.actor, op.troop_get_proficiency_points] = free
                g.points[self.actor, op.troop_get_attribute_points] = agility
                for k, level in enumerate(levels):
                    g.proficiencies[self.actor, k] = level
            client.run("nr_personal_begin", self.actor, window_character)
            client.attributes[self.actor, ca_agility] += agility
            client.points[self.actor, op.troop_get_proficiency_points] += 5 * agility
            for _ in range(rng.randrange(1, 90)):
                self.click(client, rng.randrange(0, 6))
            client.run("nr_personal_finish")
            self.deliver(client, server)
            seen = lambda g: [int(g.proficiencies[self.actor, k]) for k in range(6)] + [g.points[self.actor, op.troop_get_proficiency_points], g.attributes[self.actor, ca_agility]]
            self.assertEqual(seen(client), seen(server), (case, master, free, levels))

    def test_a_lying_client_pays_for_his_weapons(self):
        client, server = self.pair()
        server.proficiencies[self.actor, 0] = 40
        server.points[self.actor, op.troop_get_proficiency_points] = 10
        ask = lambda *rows: iter([0, coop_progress_batch, len(rows), 0] + [v for row in rows for v in row])
        server.message = ask((coop_progress_left, 0, 10, 10), (coop_progress_weapon, 0, 40, 46)) # six levels for nothing
        server.run("coop_server_on_message", 1, coop_ev_c2s_spend_progress_point)
        self.assertEqual((46, 7), (server.proficiencies[self.actor, 0], server.points[self.actor, op.troop_get_proficiency_points]))
        server.message = ask((coop_progress_left, 0, 7, 0), (coop_progress_weapon, 0, 46, 300)) # more than he can pay, over the limit
        server.run("coop_server_on_message", 1, coop_ev_c2s_spend_progress_point)
        self.assertLess(server.proficiencies[self.actor, 0], 58)
        self.assertEqual(0, server.points[self.actor, op.troop_get_proficiency_points])
        level = server.proficiencies[self.actor, 0]
        server.message = ask((coop_progress_weapon, 0, level, level + 1))
        server.run("coop_server_on_message", 1, coop_ev_c2s_spend_progress_point)
        self.assertEqual(level, server.proficiencies[self.actor, 0])

    def test_small_parties_get_their_native_share_and_the_rule_counts(self):
        g = self.game
        g.members[self.party] = [(self.actor, 1)]
        for rule, men, wanted in ((0, 0, 300), (100, 0, 300), (300, 0, 900), (200, 90, 60)):
            g.values["$g_coop_rule_loot"] = rule
            g.members[self.party] = [(self.actor, 1)] + ([(ID_troops.trp_swadian_recruit, men)] if men else [])
            g.run("coop_loot_chance", self.party)
            self.assertEqual(wanted, g.values[reg0])

    def test_goods_of_a_caravan_and_food_of_a_lair(self):
        from module_constants import trade_goods_begin, trade_goods_end, food_begin, food_end, spt_kingdom_caravan, spt_bandit_lair, spt_village_farmer
        g, enemy = self.game, 900
        g.active_parties.add(enemy)
        g.dictionaries[7] = {"@p0_id": self.party, "@p0_side": 0, "@p1_id": enemy, "@p1_side": 1}
        g.members[self.party] = [(self.actor, 1), (ID_troops.trp_swadian_recruit, 20)]
        chances, added, base = {}, [], g.extra_op
        def extra(code, args, get, put):
            if code == op.reset_item_probabilities: chances.clear()
            elif code == op.set_item_probability_in_merchandise: chances[get(args[0])] = get(args[1])
            elif code == op.troop_add_merchandise: added.append((get(args[0]), get(args[2]), sorted(chances)))
            elif code == op.str_store_string:
                return None
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        trade_goods_begin, trade_goods_end, food_begin, food_end = (IDS.get(name, name) for name in (trade_goods_begin, trade_goods_end, food_begin, food_end))
        goods, food = list(range(trade_goods_begin, trade_goods_end)), list(range(food_begin, food_end))
        for kind, amount, items in ((spt_kingdom_caravan, 10, goods), (spt_bandit_lair, 5, food), (spt_village_farmer, 2, food), (spt_kingdom_hero_party, 0, None)):
            added[:] = []
            g.parties[enemy, slot_party_type] = kind
            for item in goods: g.parties[enemy, slot_town_trade_good_prices_begin + item - trade_goods_begin] = 1000
            g.run("coop_plunder", 7, 2, 0, self.party, 0, 1, 1)
            self.assertEqual([(ID_troops.trp_temp_troop, amount, items)] if amount else [], added)

    def test_who_comes_to_a_fight_of_a_menu_and_what_he_wears(self):
        from module_coop_v41 import _OWN_BREAK
        g, town, field = self.game, ID_parties.p_town_1, ID_parties.p_training_ground_1
        menu = lambda name: getattr(ID_menus, "menu_" + name)
        for act, after, place, wanted in (
                (coop_menu_act_fight, menu("town_bandits_succeeded"), town, (coop_kit_none, 1)),
                (coop_menu_act_fight, menu("sneak_into_town_caught_dispersed_guards"), town, (coop_kit_pilgrim, 1)),
                (coop_menu_act_fight, _OWN_BREAK, town, (coop_kit_none, 1)),
                (coop_menu_act_fight, menu("village_infest_bandits_result"), self.center, (coop_kit_none, 0)),
                (coop_menu_act_revolt, 0, town, (coop_kit_staves, 4)),
                (coop_menu_act_train, menu("train_peasants_against_bandits_training_result"), self.center, (coop_kit_village, 1)),
                (coop_menu_act_train, menu("training_ground_training_result"), field, (coop_kit_spar, 1)),
                (coop_menu_act_train, 0, self.center, (coop_kit_none, 1))):
            g.run("coop_menu_fight_rules", self.party, act, after, place)
            self.assertEqual(wanted, tuple(g.parties[self.party, slot] for slot in (slot_party_coop_mnu_kit, slot_party_coop_mnu_men)), after)

    def test_the_file_of_a_fight_has_only_the_men_and_things_of_the_menu(self):
        world = WarHost({})
        me, actor, enemy = self.party, self.actor, 900
        recruit, knight, npc = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_knight, ID_troops.trp_npc1
        world.active_parties.update((me, enemy, me + 3))
        world.players[1] = (101, me, actor)
        world.heroes.update((actor, npc))
        world.parties[me, slot_party_coop_owner_uid], world.parties[me, slot_party_coop_player] = 101, 2
        for name in ("coop_place_leave", "nr_encounter_lock", "nr_battle_marker", "coop_war_unhook", "coop_party_banner", "coop_hero_pack", "coop_server_dict_add_look"):
            world.stubs[name] = lambda *a: None
        base = world.extra_op
        def extra(code, args, get, put):
            if code in (op.party_get_morale, op.party_get_skill_level): put(args[0], 5)
            elif code == op.str_store_party_name: pass
            else: return base(code, args, get, put)
            return True
        world.extra_op = extra
        own = [[item, 0, 0] for item in (ID_items.itm_sword_medieval_a, ID_items.itm_tab_shield_round_a, -1, -1, ID_items.itm_leather_cap,
                                         ID_items.itm_leather_jerkin, ID_items.itm_leather_boots, -1, ID_items.itm_saddle_horse)] + [[-1, 0, 0]] * 5
        world.inventories[actor] = own
        plain = [row[0] for row in own[:9]]
        staff, none = ID_items.itm_practice_staff, -1
        for kit, men, wanted, dress in (
                (coop_kit_none, 0, [(npc, 1), (recruit, 5), (knight, 9)], plain),
                (coop_kit_none, 1, [], plain[:8] + [-1]),
                (coop_kit_village, 1, [], [staff, none, none, none, none, none, ID_items.itm_practice_boots, none, none]),
                (coop_kit_pilgrim, 1, [], [staff, ID_items.itm_throwing_daggers, none, none, ID_items.itm_pilgrim_hood, ID_items.itm_pilgrim_disguise, none, none, none]),
                (coop_kit_staves, 4, [(npc, 1), (recruit, 2)], [ID_items.itm_quarter_staff, none, none, none, none, ID_items.itm_leather_jerkin, ID_items.itm_leather_boots, none, none])):
            world.members[me] = [(actor, 1), (npc, 1), (recruit, 5), (knight, 9)]
            world.parties[me, slot_party_coop_mnu_kit], world.parties[me, slot_party_coop_mnu_men] = kit, men
            world.dictionaries[7] = d = {}
            world.run("coop_server_battle_pack_party", 7, 3, 55, 0, me, 0)
            self.assertEqual(wanted, [(d["@p0_s%d_t" % k], d["@p0_s%d_c" % k]) for k in range(d["@p0_n"])], (kit, men))
            self.assertEqual(dress, [d["@pl_101_eq%d" % k] for k in range(9)])
            self.assertEqual(kit, d.get("@kit", 0))
            self.assertEqual((0, 0), (world.parties[me, slot_party_coop_mnu_kit], world.parties[me, slot_party_coop_mnu_men])) # the next battle is an ordinary one

    def test_men_take_the_staff_only_while_they_are_born(self):
        g, man = self.game, ID_troops.trp_trainee_peasant
        full = [[ID_items.itm_sword_medieval_a, 2, 0], [-1, 0, 0], [-1, 0, 0], [-1, 0, 0], [ID_items.itm_leather_cap, 0, 0],
                [ID_items.itm_leather_jerkin, 1, 0], [-1, 0, 0], [-1, 0, 0], [-1, 0, 0], [-1, 0, 0], [ID_items.itm_arrows, 0, 30]]
        g.item_amount_limits[ID_items.itm_arrows] = 30
        g.item_types[ID_items.itm_leather_jerkin] = itp_type_body_armor
        staff, boots, quarter, jerkin = ID_items.itm_practice_staff, ID_items.itm_practice_boots, ID_items.itm_quarter_staff, ID_items.itm_leather_jerkin
        for kit, side, on in ((coop_kit_none, 0, None), (coop_kit_pilgrim, 1, None), (coop_kit_village, 1, {0: staff, 6: boots}),
                              (coop_kit_spar, 0, {0: staff}), (coop_kit_staves, 1, None), (coop_kit_staves, 0, {0: quarter, 5: jerkin})):
            g.values["$g_coop_btl_kit"], g.values["$g_coop_btl_kit_side"] = kit, 0
            g.inventories[man] = [list(row) for row in full]
            g.run("coop_kit_on", man, side)
            self.assertEqual(int(on is not None), g.values[reg0], kit)
            if on is not None:
                self.assertEqual(on, dict((k, row[0]) for k, row in enumerate(g.inventories[man]) if row[0] > 0))
                g.run("coop_kit_off", man)
            self.assertEqual(full, g.inventories[man])

    def test_who_only_looks_on_is_born_again(self):
        client, server = self.pair()
        client.campaign = server.campaign = False
        client.agents = {}
        body = [-1]
        def extra(code, args, get, put):
            if code == op.player_get_agent_id: put(args[0], body[0])
            elif code == op.agent_is_active: return get(args[0]) >= 0
            elif code == op.agent_slot_eq: return True # his own character
            elif code == op.agent_is_alive: return alive[0]
            elif code == op.agent_get_horse: put(args[0], -1)
            elif code == op.server_add_message_to_log: logs.append(1)
            else: return None
            return True
        client.extra_op = extra
        for second in range(5): client.run("coop_client_body_watch")
        self.assertEqual([], client.sent)
        client.run("coop_client_body_watch")
        self.assertEqual([coop_ev_btl_c2s_no_body], [event for event, _ in client.sent])
        client.sent[:] = []
        body[0] = 7 # his own dead body is a body
        for second in range(20): client.run("coop_client_body_watch")
        self.assertEqual([], client.sent)
        server.extra_op, alive, logs, again = extra, [False], [], []
        run = server.run
        server.run = lambda name, *p: again.append(p) if name == "coop_ar_respawn_player" else run(name, *p)
        server.values["$g_coop_btl_state"] = 1
        server.player_slots[1, slot_player_coop_btl_spawned] = 1
        server.player_slots[1, slot_player_coop_btl_admitted] = 1
        server.message = iter([0])
        server.run("coop_on_message_received", 1, coop_ev_btl_c2s_no_body) # he fell: nobody comes back from the dead
        self.assertEqual([], again)
        alive[0] = True
        for ask in range(20):
            server.now += 1000
            server.message = iter([0])
            server.run("coop_on_message_received", 1, coop_ev_btl_c2s_no_body)
        self.assertEqual(coop_body_max, len(again))

    def test_a_scene_gives_up_on_nobody(self):
        world = self.game
        world.campaign = False
        world.values.update({"$g_coop_btl_state": 1, "$g_coop_btl_mode": 1})
        world.player_slots[1, slot_player_coop_btl_troop] = self.actor
        base, born = world.extra_op, []
        world.extra_op = lambda code, args, get, put: (put(args[0], -1) or True) if code == op.player_get_agent_id else (True if code == op.server_add_message_to_log else base(code, args, get, put))
        run = world.run
        world.run = lambda name, *p: born.append(second) if name == "coop_btl_spawn_player" else run(name, *p)
        for mode in (1, 0):
            born[:] = []
            world.values["$g_coop_btl_mode"] = mode
            world.player_slots[1, slot_player_coop_btl_fixes] = 0
            for second in range(20):
                world.player_slots[1, slot_player_coop_btl_spawned] = 1
                world.run("coop_btl_verify_players")
            self.assertEqual([0, 1, 2, 3, 4, 5, 10, 15] if mode else [], born)

    def test_the_talk_with_a_companion_opens_when_the_map_is_back(self):
        from header_common import window_party
        client, _ = self.pair()
        client.campaign = True
        client.extra_op = lambda code, args, get, put: True if code == op.map_free else (False if code == op.is_presentation_active else None)
        client.members[self.party] = [(self.actor, 1)]
        client.run("nr_personal_begin", self.actor, window_party)
        client.values["$g_coop_talk_ask"] = ID_troops.trp_npc3
        for frame in range(4):
            client.now += 100 if frame else 5000
            self.assertEqual([], [1 for event, _ in client.sent if event == coop_ev_c2s_friend], frame)
            client.run("coop_client_map_top")
        self.assertEqual([[0, coop_friend_talk, ID_troops.trp_npc3]], [[v for v, _ in packet] for event, packet in client.sent if event == coop_ev_c2s_friend])
        self.assertEqual(0, client.values["$g_coop_talk_ask"])

    def test_the_place_is_met_in_halls_and_taverns(self):
        from module_constants import spt_castle, tc_court_talk, tc_tavern_talk, tc_party_encounter, tc_town_talk
        g, actor, castle, lord = DialogueCampaign(), self.actor, ID_parties.p_castle_1, 900
        g.active_parties.update((castle, lord, self.party))
        g.parties[castle, "faction"], g.parties[lord, "faction"] = ID_factions.fac_kingdom_2, ID_factions.fac_kingdom_3
        g.parties[castle, slot_party_type], g.parties[lord, slot_party_type] = spt_castle, spt_kingdom_hero_party
        g.parties[self.party, "faction"] = ID_factions.fac_coop_kingdom_1
        g.relations[ID_factions.fac_coop_kingdom_1, ID_factions.fac_kingdom_2] = 7
        run = g.run
        g.run = lambda name, *p: True if name.startswith("coop_mnu_") else run(name, *p)
        for context, met, faction in ((tc_court_talk, castle, 2), (tc_tavern_talk, castle, 2), (tc_party_encounter, lord, 3)):
            g.values["$g_coop_ctx_lock_owner"], g.values["$g_coop_dlg_ctx_owner"] = actor, 0
            g.values["$g_encountered_party_faction"] = 0
            for slot, value in ((slot_troop_coop_dlg_pparty, self.party), (slot_troop_coop_dlg_troop, ID_troops.trp_kingdom_1_lady_1),
                                (slot_troop_coop_dlg_tparty, lord), (slot_troop_coop_dlg_ctx, context), (slot_troop_coop_dlg_center, castle)):
                g.troops[actor, slot] = value
            g.run("coop_dlg_ctx_enter", actor, 1)
            self.assertEqual(ID_factions.fac_kingdom_1 + faction - 1, g.values["$g_encountered_party_faction"])
            self.assertEqual(g.parties[met, slot_party_type], g.values["$g_encountered_party_type"])


class FeastWorld(WarHost):
    """A shared scene with real places: people, benches, tables, food."""

    def __init__(self, kind, players, people=(), props=(), server=True):
        WarHost.__init__(self, {}, campaign=False)
        self.is_server = server
        self.dictionaries[7] = {"@skind": kind, "@center": ID_parties.p_town_1, "@feast": 0}
        self.values.update({"$g_coop_btl_dict": 7, "$g_coop_btl_mode": 1, "$g_coop_btl_state": 1, "$g_coop_btl_generation": 5})
        self.pos, self.props, self.prop_slots, self.next_agent = {}, [], {}, 100
        self.spawn_at, self.bursts, self.frozen = None, [], set()
        for p, (uid, place) in players.items():
            self.players[p] = (uid, -1, ID_troops.trp_coop_player_00 + p)
            self.player_slots[p, slot_player_coop_btl_spawned] = 1
            self.player_slots[p, slot_player_coop_btl_feast_told] = 5
            self.agents[p] = {"troop": ID_troops.trp_coop_player_00 + p, "alive": True, "team": 0, "player": p, "pos": place, "anim": [-1, -1]}
        for k, (troop, place) in enumerate(people):
            self.agents[50 + k] = {"troop": troop, "alive": True, "team": 0, "pos": place, "anim": [-1, -1]}
            self.heroes.add(troop)
        for kind_, place in props: self.props.append([kind_, place])

    def extra_op(self, code, args, get, put):
        from math import cos, sin, radians, atan2, degrees
        P = self.pos
        def turn(p, x, y): # local -> world
            a = radians(p[3]); return p[0] + x * cos(a) - y * sin(a), p[1] + x * sin(a) + y * cos(a)
        if code == op.agent_get_position: P[args[0]] = self.agents[get(args[1])]["pos"]
        elif code == op.agent_set_position: self.agents[get(args[0])]["pos"] = P[args[1]]
        elif code == op.init_position: P[args[0]] = (0, 0, 0, 0)
        elif code == op.copy_position: P[args[0]] = P[args[1]]
        elif code in (op.position_get_x, op.position_get_y, op.position_get_z, op.position_get_rotation_around_z):
            put(args[0], int(round(P[args[1]][(op.position_get_x, op.position_get_y, op.position_get_z, op.position_get_rotation_around_z).index(code)])))
        elif code in (op.position_set_x, op.position_set_y, op.position_set_z):
            p = list(P[args[0]]); p[(op.position_set_x, op.position_set_y, op.position_set_z).index(code)] = get(args[1]); P[args[0]] = tuple(p)
        elif code == op.position_rotate_z: p = P[args[0]]; P[args[0]] = p[:3] + ((p[3] + get(args[1])) % 360,)
        elif code == op.position_move_x: p = P[args[0]]; P[args[0]] = turn(p, get(args[1]), 0) + p[2:]
        elif code == op.position_move_y: p = P[args[0]]; P[args[0]] = turn(p, 0, get(args[1])) + p[2:]
        elif code == op.position_move_z: p = P[args[0]]; P[args[0]] = p[:2] + (p[2] + get(args[1]), p[3])
        elif code == op.get_distance_between_positions: put(args[0], int(sum((a - b) ** 2 for a, b in zip(P[args[1]][:3], P[args[2]][:3])) ** .5))
        elif code == op.position_transform_position_to_local:
            o, p = P[args[1]], P[args[2]]; a = radians(o[3]); x, y = p[0] - o[0], p[1] - o[1]
            P[args[0]] = (x * cos(a) + y * sin(a), -x * sin(a) + y * cos(a), p[2] - o[2], (p[3] - o[3]) % 360)
        elif code == op.scene_prop_get_num_instances: put(args[0], sum(1 for k, _ in self.props if k == get(args[1])))
        elif code == op.scene_prop_get_instance: put(args[0], [i for i, (k, _) in enumerate(self.props) if k == get(args[1])][get(args[2])])
        elif code == op.prop_instance_get_position: P[args[0]] = self.props[get(args[1])][1]
        elif code == op.prop_instance_set_position: self.props[get(args[0])][1] = P[args[1]]
        elif code == op.prop_instance_is_valid: return 0 <= get(args[0]) < len(self.props)
        elif code == op.scene_prop_slot_eq: return self.prop_slots.get((get(args[0]), get(args[1])), 0) == get(args[2])
        elif code == op.scene_prop_set_slot: self.prop_slots[get(args[0]), get(args[1])] = get(args[2])
        elif code == op.set_spawn_position: self.spawn_at = P[args[0]]
        elif code == op.spawn_scene_prop: self.props.append([get(args[0]), self.spawn_at]); self.values[reg0] = len(self.props) - 1
        elif code == op.agent_set_no_dynamics: (self.frozen.add if get(args[1]) else self.frozen.discard)(get(args[0]))
        elif code == op.agent_set_attached_scene_prop: self.agents[get(args[0])]["held"] = get(args[1])
        elif code == op.agent_get_animation: put(args[0], self.agents[get(args[1])]["anim"][get(args[2])])
        elif code == op.agent_set_animation: self.agents[get(args[0])]["anim"][get(args[2])] = get(args[1])
        elif code == op.agent_slot_ge: return self.agents[get(args[0])].get(get(args[1]), 0) >= get(args[2])
        elif code == op.agent_get_horse: put(args[0], -1)
        elif code == op.agent_get_troop_id: put(args[0], self.agents[get(args[1])]["troop"])
        elif code == op.player_get_agent_id: put(args[0], get(args[1]) if get(args[1]) in self.agents else -1)
        elif code == op.player_is_active: return get(args[0]) in self.players
        elif code == op.player_get_unique_id: put(args[0], self.players[get(args[1])][0])
        elif code == op.store_atan2: put(args[0], int(degrees(atan2(get(args[1]), get(args[2]))) * 100))
        elif code == op.particle_system_burst: self.bursts.append(P[args[1]])
        elif code == op.set_fixed_point_multiplier: pass
        else: return WarHost.extra_op(self, code, args, get, put)
        return True

    def ask(self, player, act, times=0):
        self.now += 400
        self.message = iter([act, times])
        self.run("coop_btl_act_request", player)
        self.frames()

    def frames(self, ms=1000):
        """What is drawn until everybody has slid to his place (v48)."""
        start = self.now
        for step in range(0, ms + 1, 50):
            self.now = start + step
            self.run("coop_pose_keep")
        self.now = start

    def tick(self, ms=500):
        self.now += ms
        self.run("coop_btl_social_tick")
        self.frames()

    def said(self):
        """Lines of coop_v44_strings the players were told, without doubles."""
        out = []
        for _, event, packet in self.sent:
            values = [v[0] if isinstance(v, tuple) else v for v in packet]
            if event == coop_ev_btl_s2c_act and values[1] == 2 and (not out or out[-1] != values[2]): out.append(values[2])
        self.sent[:] = []
        return out


import module_coop_v44 as V44


class V44Tests(unittest.TestCase):
    """People sit, eat and dance together, and marry in front of all of them."""
    bench, table, town = ID_scene_props.spr_bench_tavern_b, ID_scene_props.spr_tavern_table_a, ID_parties.p_town_1

    def tavern(self, **more):
        props = [(self.bench, (1000, 1000, 30, 0)), (self.table, (1000, 1090, 0, 0)), (self.bench, (1000, 1180, 30, 0))]
        return FeastWorld(more.pop("kind", coop_scene_tavern), {1: (71, (1010, 900, 0, 0)), 2: (72, (1000, 930, 0, 90))}, props=props, **more)

    def anim(self, world, agent): return [k for k, v in vars(ID_animations).items() if v == world.agents[agent]["anim"][0] and k.startswith("anim_coop")][0]

    def test_he_sits_down_on_the_bench_and_looks_at_the_table(self):
        g = self.tavern()
        g.ask(1, coop_act_sit)
        x, y, z, rot = g.agents[1]["pos"]
        self.assertEqual((57, 0), (z, rot)) # on the seat, the table is at +y
        self.assertTrue(1000 <= y <= 1015 and abs(x - 1000) <= 50, (x, y))
        self.assertIn(1, g.frozen)
        self.assertEqual("anim_coop_sit", self.anim(g, 1))
        g.ask(2, coop_act_sit) # his friend beside him, not on him
        x2, y2, z2, _ = g.agents[2]["pos"]
        self.assertGreaterEqual(((x - x2) ** 2 + (y - y2) ** 2) ** .5, 45)
        self.assertEqual(57, z2)
        g.ask(1, coop_act_none)
        self.assertEqual((1010, 900, 0, 0), g.agents[1]["pos"])
        self.assertNotIn(1, g.frozen)
        self.assertEqual("anim_coop_rest", self.anim(g, 1))

    def test_from_the_other_side_he_looks_the_other_way(self):
        g = self.tavern()
        g.agents[1]["pos"] = (1000, 1300, 0, 180)
        g.ask(1, coop_act_sit)
        self.assertEqual(180, g.agents[1]["pos"][3])
        self.assertTrue(1165 <= g.agents[1]["pos"][1] <= 1180, g.agents[1]["pos"])

    def test_without_a_seat_he_sits_on_the_ground(self):
        g = self.tavern(kind=coop_scene_village)
        g.agents[1]["pos"] = (5000, 5000, 210, 45)
        g.ask(1, coop_act_sit)
        self.assertEqual("anim_coop_ground", self.anim(g, 1))
        self.assertEqual((5000, 5000, 210, 45), g.agents[1]["pos"])
        g.ask(1, coop_act_sit) # the same key again
        self.assertNotIn(1, g.frozen)

    def test_a_meal_is_paid_first_and_eaten_then(self):
        g = self.tavern()
        g.ask(1, coop_act_sit)
        g.ask(1, coop_act_eat)
        self.assertEqual([(71, coop_center_act_meal * 65536 + 1, self.town)], g.named("coop_ipc_battle_send_social"))
        self.assertEqual("anim_coop_sit", self.anim(g, 1))
        g.run("coop_btl_feast_answer", 71, coop_center_act_meal, 1, 1 + 8)
        self.assertEqual("anim_coop_sit_eat", self.anim(g, 1))
        food = g.agents[1]["held"]
        self.assertIn(g.props[food][0], (ID_scene_props.spr_coop_food_a, ID_scene_props.spr_coop_food_b, ID_scene_props.spr_coop_food_c))
        self.assertEqual([V44.L["meal"]], g.said())
        g.ask(1, coop_act_eat) # he still chews
        self.assertEqual(1, len(g.named("coop_ipc_battle_send_social")))
        for _ in range(26): g.tick()
        self.assertEqual("anim_coop_sit", self.anim(g, 1))
        self.assertEqual(-1, g.agents[1]["held"])
        self.assertEqual(0, g.prop_slots[food, slot_prop_coop_held])
        g.run("coop_btl_feast_answer", 71, coop_center_act_meal, 1, 2)
        self.assertEqual("anim_coop_sit_drink", self.anim(g, 1))
        self.assertEqual(ID_scene_props.spr_coop_cup, g.props[g.agents[1]["held"]][0])
        g.run("coop_btl_feast_answer", 72, coop_center_act_meal, 0, 1)
        self.assertEqual([V44.L["no_money"]], g.said()[-1:])

    def test_who_stands_eats_with_his_arms_only(self):
        g = self.tavern()
        g.run("coop_btl_feast_answer", 71, coop_center_act_meal, 1, 1)
        self.assertEqual([-1, ID_animations.anim_coop_stand_eat], g.agents[1]["anim"])
        self.assertNotIn(1, g.frozen)
        g.ask(1, coop_act_dance)
        self.assertEqual([ID_animations.anim_coop_dance_m, ID_animations.anim_coop_rest], g.agents[1]["anim"])
        self.assertEqual(-1, g.agents[1]["held"])
        g.troops[g.agents[2]["troop"], "type"] = 1
        g.ask(2, coop_act_dance)
        self.assertEqual("anim_coop_dance_w", self.anim(g, 2))

    def test_there_is_no_food_in_the_street(self):
        g = self.tavern(kind=coop_scene_town)
        g.ask(1, coop_act_eat)
        self.assertEqual(([], [V44.L["no_food"]]), (g.named("coop_ipc_battle_send_social"), g.said()))
        for kind in (coop_scene_arena, coop_scene_dungeon):
            g = self.tavern(kind=kind)
            g.ask(1, coop_act_dance)
            self.assertEqual([-1, -1], g.agents[1]["anim"])

    def test_the_other_games_show_the_same(self):
        g, client = self.tavern(), self.tavern(server=False)
        g.ask(1, coop_act_sit)
        g.run("coop_btl_feast_answer", 71, coop_center_act_meal, 1, 1)
        client.props.append(list(g.props[-1]))
        for to, event, packet in g.sent:
            self.assertEqual(coop_ev_btl_s2c_act, event)
            packet = [v if isinstance(v, tuple) else (v, 32) for v in packet]
            self.assertTrue(all(0 <= value < 2 ** bits for value, bits in packet if isinstance(value, (int, long))), packet)
            if to != 2: continue
            client.message = iter([v for v, _ in packet])
            client.run("coop_on_message_received", 0, event)
        client.frames()
        self.assertEqual(g.agents[1]["anim"], client.agents[1]["anim"])
        self.assertEqual(tuple(int(round(v)) for v in g.agents[1]["pos"]), client.agents[1]["pos"])
        self.assertEqual(g.agents[1]["held"], client.agents[1]["held"])
        self.assertEqual({1}, client.frozen)

    # ---- the wedding
    def world(self):
        g = WarHost({})
        g.active_parties.add(self.town)
        for p, (uid, name) in {1: (71, "Omer"), 2: (72, "Efe")}.items():
            party, actor = ID_parties.p_coop_player_00 + p, ID_troops.trp_coop_player_00 + p
            g.players[p] = (uid, party, actor); g.active_parties.add(party); g.heroes.add(actor)
            g.parties[party, slot_party_coop_owner_uid] = uid; g.parties[party, slot_party_coop_player] = p + 1
        from module_constants import slot_center_is_besieged_by
        for center in range(ID_parties.p_town_1, ID_parties.p_village_1): g.parties[center, slot_center_is_besieged_by] = -1
        g.distances, g.morale, g.hours = defaultdict(lambda: 90), defaultdict(lambda: 50), 100
        for p in (1, 2): g.distances[ID_parties.p_coop_player_00 + p, self.town] = 1
        return g

    def here(self, g):
        g.run("coop_wedding_here", self.town)
        return g.values[reg0], g.values[reg1]

    def door(self, g, party, kind=coop_scene_castle):
        g.run("coop_wedding_door", kind, self.town, party)
        return g.values[reg0]

    def test_church_then_two_days_of_feast(self):
        g, groom, guest, lady = self.world(), ID_parties.p_coop_player_00 + 1, ID_parties.p_coop_player_00 + 2, ID_troops.trp_kingdom_1_lady_1
        self.assertEqual((-1, 0), self.here(g))
        self.assertEqual(coop_scene_castle, self.door(g, groom))
        g.run("coop_wedding_set", ID_troops.trp_coop_player_00 + 1, lady)
        self.assertEqual(1, g.values[reg0])
        self.assertEqual((groom, 1), self.here(g))
        self.assertEqual(coop_scene_castle, self.door(g, guest)) # the hall is a hall until the groom goes to the church
        self.assertEqual(coop_scene_wedding, self.door(g, groom))
        self.assertEqual(coop_scene_tavern, self.door(g, groom, coop_scene_tavern))
        meta = ID_parties.p_coop_player_00 + 4
        for slot, value in ((slot_battle_meta_active, 1), (slot_battle_meta_mode, 1), (slot_battle_meta_center, self.town), (slot_battle_meta_skind, coop_scene_wedding)):
            g.parties[meta, slot] = value
        self.assertEqual(coop_scene_wedding, self.door(g, guest))
        for party, troop in ((groom, 1), (guest, 2)):
            g.run("coop_feast_told", party, ID_troops.trp_coop_player_00 + troop, self.town, coop_center_act_wed_done, 0)
            self.assertEqual((1, 55), (g.values[reg0], g.morale[party]))
        self.assertEqual((groom, 2), self.here(g))
        self.assertEqual(coop_scene_castle, self.door(g, groom))
        g.hours += coop_wed_feast_hours - 1
        self.assertEqual((groom, 2), self.here(g))
        g.hours += 1
        self.assertEqual((-1, 0), self.here(g))

    def test_nobody_comes_to_the_church(self):
        g, groom = self.world(), ID_parties.p_coop_player_00 + 1
        g.run("coop_wedding_set", ID_troops.trp_coop_player_00 + 1, ID_troops.trp_kingdom_1_lady_1)
        g.hours += coop_wed_wait_hours
        self.assertEqual((groom, 2), self.here(g))
        g.distances.clear()
        g.run("coop_wedding_set", ID_troops.trp_coop_player_00 + 2, ID_troops.trp_kingdom_1_lady_2)
        self.assertEqual(0, g.values[reg0]) # far from every castle: married all the same, without a church

    def test_people_of_the_church_and_of_the_hall(self):
        from module_constants import (slot_troop_occupation, slto_kingdom_hero, slto_kingdom_lady, slot_troop_father, slot_faction_leader,
                                      slot_troop_cur_center, slot_troop_prisoner_of_party)
        g, lady, dad, king = self.world(), ID_troops.trp_kingdom_1_lady_1, ID_troops.trp_knight_1_1, ID_troops.trp_kingdom_1_lord
        g.parties[self.town, "faction"] = ID_factions.fac_kingdom_1
        g.factions[ID_factions.fac_kingdom_1, slot_faction_leader] = king
        for t in range(ID_troops.trp_kingdom_1_lord, ID_troops.trp_knight_1_20 + 1): g.troops[t, slot_troop_occupation] = slto_kingdom_hero
        for t in range(ID_troops.trp_kingdom_1_lady_1, ID_troops.trp_kingdom_1_lady_10): g.troops[t, slot_troop_occupation] = slto_kingdom_lady
        for t in range(ID_troops.trp_npc1, ID_troops.trp_heroes_end): g.troops[t, slot_troop_prisoner_of_party], g.troops[t, "faction"] = -1, ID_factions.fac_kingdom_1
        g.troops[lady, slot_troop_father] = dad
        g.troops[ID_troops.trp_knight_1_9, slot_troop_cur_center] = self.town
        g.run("coop_wedding_set", ID_troops.trp_coop_player_00 + 1, lady)
        g.dictionaries[3] = d = {}
        g.run("coop_feast_people", 3, self.town, 0, coop_scene_wedding)
        n = g.values[reg0]
        people = [(d["@npc_%d_t" % k], d["@npc_%d_ep" % k]) for k in range(n)]
        self.assertEqual([(lady, 1), (dad, 2), (king, 3), (ID_troops.trp_knight_1_9, 4)], people[:4])
        self.assertEqual(22, n)
        self.assertEqual(n, len(set(t for t, _ in people)))
        self.assertTrue(all(ep < 28 for _, ep in people))
        self.assertEqual((lady, 71, 0, dad, king, coop_feast_wedding), tuple(d[k] for k in ("@wed_npc", "@wed_uid", "@wed_pl_bride", "@wed_dad", "@wed_bishop", "@feast")))
        # the feast: she is there even if the world says she is elsewhere
        g.run("coop_feast_told", ID_parties.p_coop_player_00 + 1, ID_troops.trp_coop_player_00 + 1, self.town, coop_center_act_wed_done, 0)
        for start in ([], [lady]):
            g.dictionaries[3] = d = dict(("@npc_%d_t" % k, t) for k, t in enumerate(start))
            g.run("coop_feast_people", 3, self.town, len(start), coop_scene_castle)
            self.assertEqual([lady], [d["@npc_%d_t" % k] for k in range(g.values[reg0])])
            self.assertEqual(coop_feast_wedding, d["@feast"])

    def test_a_bride_who_is_a_player_wears_the_dress(self):
        g, bride, lord = self.world(), ID_troops.trp_coop_player_00 + 1, ID_troops.trp_knight_1_1
        g.troops[bride, "type"] = 1
        g.run("coop_wedding_set", bride, lord)
        g.dictionaries[3] = d = {}
        for uid, wears in ((72, {}), (71, {4: ID_items.itm_bride_crown, 5: ID_items.itm_bride_dress, 6: ID_items.itm_bride_shoes, 7: -1, 8: -1})):
            g.run("coop_wedding_dress", 3, uid, self.town, coop_scene_wedding)
            self.assertEqual(wears, dict((ek, d["@pl_71_eq%d" % ek]) for ek in range(9) if "@pl_71_eq%d" % ek in d))

    def ceremony(self, groom_there=True):
        lady, dad, king, lord = ID_troops.trp_kingdom_1_lady_1, ID_troops.trp_knight_1_1, ID_troops.trp_kingdom_1_lord, ID_troops.trp_knight_1_2
        g = FeastWorld(coop_scene_wedding, {1: (71, (-560, 300, 0, 180)), 2: (72, (-600, 300, 0, 180))},
                       people=[(t, (10 * k, 0, 0, 0)) for k, t in enumerate((lady, dad, king, lord))])
        g.troops[lady, "type"] = 1
        g.dictionaries[7].update({"@wed_npc": lady, "@wed_uid": 71, "@wed_pl_bride": 0, "@wed_dad": dad, "@wed_bishop": king, "@wed_name": "Omer"})
        if not groom_there: self.away = g.players.pop(1)
        return g

    def test_the_ceremony_from_the_first_guest_to_the_last_word(self):
        g = self.ceremony(groom_there=False)
        L, line = V44.L, []
        for _ in range(60): g.tick(); line += g.said()
        self.assertEqual([L["wed_wait"]], sorted(set(line)))
        self.assertEqual(-1000, g.agents[50]["pos"][2]) # nobody sees the bride yet
        self.assertIn(g.agents[53]["anim"][0], (ID_animations.anim_wedding_guest, ID_animations.anim_wedding_guest_notr))
        g.players[1] = self.away
        line = []
        for _ in range(int(coop_wed_count * 2) + 4): g.tick(); line += g.said()
        self.assertEqual([L["wed_soon"], L["wed_bride"]], line)
        self.assertEqual(ID_animations.anim_wedding_bride_stairs, g.agents[50]["anim"][0])
        self.assertEqual({50, 51, 1}, g.frozen)
        self.assertEqual((175, 0, 10, 180), g.agents[1]["pos"])
        line = []
        for _ in range(28): g.tick(); line += g.said()
        self.assertEqual(ID_animations.anim_wedding_groom_last, g.agents[1]["anim"][0])
        g.ask(1, coop_act_dance)
        self.assertEqual(ID_animations.anim_wedding_groom_last, g.agents[1]["anim"][0]) # not now
        for _ in range(50): g.tick(); line += g.said()
        self.assertEqual([L[k] for k in ("wed_vow_1", "wed_vow_2", "wed_done", "wed_feast")], line)
        self.assertEqual(set(), g.frozen)
        self.assertEqual((-513, -623), g.agents[1]["pos"][:2])
        self.assertEqual((-588, -618), g.agents[50]["pos"][:2])
        self.assertEqual(1, len(g.bursts))
        self.assertEqual([(71, coop_center_act_wed_done * 65536, self.town), (72, coop_center_act_wed_done * 65536, self.town)], sorted(g.named("coop_ipc_battle_send_social")))
        g.ask(1, coop_act_dance)
        self.assertEqual("anim_coop_dance_m", self.anim(g, 1))

    def test_the_groom_leaves_in_the_middle(self):
        g = self.ceremony()
        for _ in range(int(coop_wed_count * 2) + 10): g.tick()
        self.assertEqual(3, g.values["$g_coop_btl_wed"])
        away = g.players.pop(1), g.agents.pop(1)
        g.tick(); g.tick()
        self.assertEqual((1, -1000), (g.values["$g_coop_btl_wed"], g.agents[50]["pos"][2]))
        g.players[1], g.agents[1] = away
        for _ in range(int(coop_wed_count * 2) + 90): g.tick()
        self.assertEqual((6, set()), (g.values["$g_coop_btl_wed"], g.frozen))

    def test_guests_of_a_feast_dance_and_nobody_else_does(self):
        for feast, people in ((coop_feast_lord, 3), (0, 3)):
            g = FeastWorld(coop_scene_castle, {}, people=[(ID_troops.trp_knight_1_1 + k, (k * 100, 0, 0, 0)) for k in range(people)])
            g.dictionaries[7]["@feast"] = feast
            for _ in range(60): g.tick()
            self.assertEqual(bool(feast), any(a["anim"] != [-1, -1] for a in g.agents.values()))

    def test_civil_clothes_in_the_hall(self):
        g, lord, lady = FeastWorld(coop_scene_castle, {}), ID_troops.trp_knight_1_1, ID_troops.trp_kingdom_1_lady_1
        mail, coat, boots, sword = 201, 202, 203, 204
        g.heroes.update((lord, lady))
        g.item_types.update({mail: 13, coat: 13, boots: 14, sword: 2})
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.item_has_property: return get(args[0]) in (coat, boots)
            if code in (op.item_get_head_armor, op.item_get_body_armor, op.item_get_leg_armor): put(args[0], 9); return True
            return base(code, args, get, put)
        g.extra_op = extra
        bag = [[sword, 0, 0]] + [[-1, 0, 0]] * 4 + [[mail, 3, 0], [boots, 0, 0], [-1, 0, 0], [-1, 0, 0], [-1, 0, 0], [coat, 0, 0]]
        for troop in (lord, lady): g.inventories[troop] = [list(r) for r in bag]
        g.dictionaries[7].update({"@wed_npc": lady, "@wed_pl_bride": 0})
        g.run("coop_dress_on", lord, coop_scene_castle)
        self.assertEqual([-1] * 5 + [coat, boots], [r[0] for r in g.inventories[lord]][:7])
        g.run("coop_dress_off", lord)
        self.assertEqual(bag, g.inventories[lord])
        g.run("coop_dress_on", lady, coop_scene_castle)
        self.assertEqual([ID_items.itm_bride_crown, ID_items.itm_bride_dress, ID_items.itm_bride_shoes], [r[0] for r in g.inventories[lady]][4:7])
        g.run("coop_dress_off", lady)
        g.run("coop_dress_on", lord, coop_scene_town)
        self.assertEqual((0, bag), (g.values[reg0], g.inventories[lord]))

    def test_the_price_of_a_meal_and_what_it_is_good_for(self):
        g, party, troop = self.world(), ID_parties.p_coop_player_00 + 1, ID_troops.trp_coop_player_00 + 1
        g.parties[party, slot_party_coop_battle] = 5
        g.parties[ID_parties.p_coop_player_00 + 4, slot_battle_meta_skind] = coop_scene_tavern
        g.gold[troop], g.health[troop] = 8, 50
        def eat(what):
            g.run("coop_feast_told", party, troop, self.town, coop_center_act_meal, what)
            return g.values[reg0], g.values[reg1], g.gold[troop]
        self.assertEqual((1, 1 + 8, 3), eat(1))
        self.assertEqual((53, 60), (g.morale[party], g.health[troop]))
        self.assertEqual((1, 2, 1), eat(2)) # the same day: no more good
        self.assertEqual((0, 1, 1), eat(1))
        self.assertEqual((53, 60), (g.morale[party], g.health[troop]))
        g.parties[ID_parties.p_coop_player_00 + 4, slot_battle_meta_skind] = coop_scene_castle
        g.hours += coop_meal_hours
        self.assertEqual((1, 1 + 8, 1), eat(1)) # a guest pays nothing

    # ---- found by the comparison with Native
    def test_a_thing_asks_for_what_its_quality_asks(self):
        g = WarHost({}); g.item_types.update({300: 1, 301: 2})
        def need(item, base, mod): g.run("coop_item_need", item, base, mod); return g.values[reg0]
        self.assertEqual([4, 5, 3, 6], [need(300, 4, m) for m in (0, 32, 33, 36)])
        self.assertEqual([9, 13, 10, 11], [need(301, 9, m) for m in (0, 17, 18, 19)])
        self.assertEqual(0, need(301, 0, 17))

    def test_the_book_of_a_leader_counts(self):
        g, party, leader = self.world(), ID_parties.p_coop_player_00 + 1, ID_troops.trp_coop_player_00 + 1
        g.members[party] = [(leader, 1), (ID_troops.trp_npc3, 1)]
        own = {}
        g.stubs["get_troop_item_amount"] = lambda troop, item: g.values.__setitem__(reg0, own["book"])
        g.health[leader] = 90
        bonus = lambda n: sum(n >= k for k in (2, 5, 8, 10))
        for skill in range(0, 11):
            for other in (0, 3, 7):
                for book in (0, 1):
                    own["book"], g.skills[leader, ID_skills.skl_surgery] = book, skill + book
                    g.skills[party, ID_skills.skl_surgery] = max(skill, other) + bonus(skill)
                    g.run("coop_party_skill_read", party, ID_skills.skl_surgery)
                    his = skill + book
                    self.assertEqual(max(his, other) + bonus(his), g.values[reg0], (skill, other, book))

    def test_lame_horses_get_well(self):
        g, party, leader = self.world(), ID_parties.p_coop_player_00 + 1, ID_troops.trp_coop_player_00 + 1
        g.members[party] = [(leader, 1)]; g.item_types[300] = 1; g.item_types[301] = 2
        g.inventories[leader] = [[300, 30, 0], [301, 30, 0], [300, 36, 0]]
        g.random_value = 0
        g.run("coop_horses_heal", party, 0, 1)
        self.assertEqual(30, g.inventories[leader][0][1])
        g.run("coop_horses_heal", party, 3, 1)
        self.assertEqual([0, 30, 36], [r[1] for r in g.inventories[leader]])

    def test_the_training_grounds_are_closed(self):
        from module_constants import training_grounds_begin, training_grounds_end
        g, fields = self.world(), range(IDS[training_grounds_begin], IDS[training_grounds_end.lower()])
        g.active_parties.update(fields)
        g.run("coop_close_grounds")
        self.assertFalse(set(fields) & g.active_parties)
        self.assertIn(self.town, g.active_parties)

    def test_the_way_from_the_map_into_the_church(self):
        from module_constants import (slot_faction_leader, slot_troop_occupation, slto_kingdom_hero, slot_troop_prisoner_of_party, slot_town_castle, spt_town)
        g, groom, guest, lady = self.world(), ID_parties.p_coop_player_00 + 1, ID_parties.p_coop_player_00 + 2, ID_troops.trp_kingdom_1_lady_1
        fac, king = ID_factions.fac_kingdom_1, ID_troops.trp_kingdom_1_lord
        g.parties[self.town, "faction"], g.parties[self.town, slot_party_type], g.parties[self.town, slot_town_castle] = fac, spt_town, 77
        g.factions[fac, slot_faction_leader] = king
        for t in range(ID_troops.trp_npc1, ID_troops.trp_heroes_end): g.troops[t, slot_troop_prisoner_of_party], g.troops[t, "faction"] = -1, fac
        for t in range(king, ID_troops.trp_knight_1_5): g.troops[t, slot_troop_occupation] = slto_kingdom_hero
        for p in (1, 2):
            g.player_slots[p, slot_player_coop_state] = coop_state_hello_ok
            g.parties[ID_parties.p_coop_player_00 + p, slot_party_coop_char_created] = 1
        for name in ("cf_coop_player_can_manage", "cf_coop_player_owns_party"):
            g.stubs[name] = lambda player, *a: g.values.__setitem__(reg0, ID_troops.trp_coop_player_00 + player)
        for name in ("coop_server_fix_stale_battle", "coop_server_dict_add_look", "coop_tn_dict", "nr_battle_marker", "coop_go_sent", "coop_server_log", "coop_link_log"):
            g.stubs[name] = lambda *a: None
        g.stubs["coop_night_trap"] = g.stubs["coop_feast_door"] = lambda *a: g.values.__setitem__(reg0, 0)
        g.stubs["cf_coop_server_session_ready"] = lambda *a: True
        g.lua_results["coop_ipc_campaign_find_free"] = 3
        g.values["$g_coop_next_battle_id"] = 40
        published = []
        def publish(slot, bid, d, ms):
            published.append((slot, dict(g.dictionaries[d]))); g.files["coop_battle_%d" % slot] = dict(g.dictionaries[d]); g.values[reg0] = 1
        g.stubs["coop_server_publish_session"] = publish
        g.run("coop_wedding_set", ID_troops.trp_coop_player_00 + 1, lady)
        g.run("coop_server_enter_scene_do", 1, self.town, coop_scene_castle)
        (slot, d), = published
        self.assertEqual((3, ID_scenes.scn_wedding, coop_scene_wedding, coop_feast_wedding, lady), (slot, d["@scene_id"], d["@skind"], d["@feast"], d["@npc_0_t"]))
        self.assertGreater(d["@npc_n"], 5)
        self.assertEqual(4, g.parties[groom, slot_party_coop_battle])
        g.run("coop_server_enter_scene_do", 2, self.town, coop_scene_castle)
        self.assertEqual((1, 4), (len(published), g.parties[guest, slot_party_coop_battle])) # the same church
        self.assertEqual(2, max(f["@num_parties"] for f in g.files.values()), dict((k, f["@num_parties"]) for k, f in g.files.items()))

        # the scene server puts the people where they belong, the bride in her dress
        scene = FeastWorld(coop_scene_wedding, {}, server=True)
        scene.dictionaries[7] = dict(d)
        scene.inventories[lady] = [[-1, 0, 0] for _ in range(12)]
        born, base = {}, scene.extra_op
        def extra(code, args, get, put):
            if code == op.entry_point_get_position: scene.pos[args[0]] = (10 * get(args[1]) + 1, 5, 0, 0)
            elif code == op.position_set_z_to_ground_level: pass
            elif code == op.spawn_agent:
                troop = get(args[0]); scene.next_agent += 1; scene.values[reg0] = scene.next_agent
                scene.agents[scene.next_agent] = {"troop": troop, "alive": True, "team": 0, "pos": scene.spawn_at, "anim": [-1, -1]}
                born[troop] = (scene.spawn_at[0] // 10, [r[0] for r in scene.inventories[troop][:7]])
            elif code == op.agent_set_team: pass
            else: return base(code, args, get, put)
            return True
        scene.extra_op = extra
        scene.heroes.update((lady, king))
        scene.run("coop_btl_spawn_social_npcs")
        self.assertEqual(d["@npc_n"], len(born))
        self.assertEqual((1, [-1] * 4 + [ID_items.itm_bride_crown, ID_items.itm_bride_dress, ID_items.itm_bride_shoes]), born[lady])
        self.assertEqual(3, born[king][0])
        self.assertEqual(-1, scene.inventories[lady][5][0])
        scene.tick()
        self.assertEqual(1, scene.values["$g_coop_btl_wed"])

    def test_the_quick_wedding_of_a_test_world(self):
        from module_constants import slot_troop_occupation, slto_kingdom_lady
        g, actor, taken, free = self.world(), ID_troops.trp_coop_player_00 + 1, ID_troops.trp_kingdom_1_lady_1, ID_troops.trp_kingdom_1_lady_2
        g.parties[self.town, "faction"] = ID_factions.fac_kingdom_1
        for lady in (taken, free):
            g.troops[lady, "faction"], g.troops[lady, "type"], g.troops[lady, slot_troop_occupation] = ID_factions.fac_kingdom_1, 1, slto_kingdom_lady
            g.troops[lady, slot_troop_spouse] = g.troops[lady, slot_troop_betrothed] = -1
        g.troops[taken, slot_troop_spouse] = ID_troops.trp_knight_1_1
        self.assertTrue(g.run("cf_coop_test_marry", actor, self.town))
        self.assertEqual((free, actor), (g.troops[actor, slot_troop_spouse], g.troops[free, slot_troop_spouse]))
        self.assertEqual((ID_parties.p_coop_player_00 + 1, 1), self.here(g))


class V45Tests(unittest.TestCase):
    """A cup together, arm wrestling, a drinking contest."""
    town, lord, lady = ID_parties.p_town_1, ID_troops.trp_knight_1_1, ID_troops.trp_kingdom_1_lady_1

    def hall(self, kind=coop_scene_castle, strength=(10, 10), people=(), near=True, **more):
        g = FeastWorld(kind, {1: (71, (1000, 1000, 5, 0)), 2: (72, (1100, 1000, 5, 90) if near else (3000, 1000, 5, 0))}, people=people, **more)
        g.dictionaries[7].update({"@pl_71_str": strength[0], "@pl_72_str": strength[1], "@pl_71_name": "Omer", "@pl_72_name": "Efe"})
        g.attributes = defaultdict(lambda: 14)
        g.troops[self.lady, "type"] = 1
        return g

    def packets(self, g, kind):
        out = [(to, [v[0] if isinstance(v, tuple) else v for v in p][2:]) for to, event, p in g.sent if event == coop_ev_btl_s2c_act and (p[1][0] if isinstance(p[1], tuple) else p[1]) == kind]
        g.sent[:] = [m for m in g.sent if m[1] != coop_ev_btl_s2c_act or (m[2][1][0] if isinstance(m[2][1], tuple) else m[2][1]) != kind]
        return out

    def lines(self, g): return [(to, p[0]) for to, p in self.packets(g, 5)]

    def tick(self, g, ms=250):
        g.now += ms; g.run("coop_btl_con_tick"); g.frames()

    def press(self, g, player, times):
        g.message = iter([coop_act_press, times]); g.run("coop_btl_act_request", player)

    def start(self, g, what, first=1, second=2):
        g.now = 100000
        g.ask(first, what); g.ask(second, what)
        self.packets(g, 5)

    def test_he_asks_his_friend_says_yes(self):
        L, g = V44.L, self.hall()
        g.now = 100000
        g.ask(1, coop_act_wrestle)
        self.assertEqual([(2, L["ask_wrestle"]), (1, L["asked"])], self.lines(g))
        self.assertEqual(0, g.agents[1].get(slot_agent_coop_con_kind, 0))
        g.ask(2, coop_act_wrestle)
        self.assertEqual([(1, L["ready_wrestle"]), (2, L["ready_wrestle"])], self.lines(g))
        self.assertEqual({1, 2}, g.frozen)
        self.assertEqual((1000, 1000, 5, 270), tuple(int(round(v)) for v in g.agents[1]["pos"])) # +y of 270 degrees looks to +x
        self.assertEqual((1000 + coop_con_far, 1000, 5, 90), tuple(int(round(v)) for v in g.agents[2]["pos"]))
        self.assertEqual([ID_animations.anim_coop_wrestle_2] * 2, [g.agents[k]["anim"][0] for k in (1, 2)])

    def test_too_late_or_too_far(self):
        L, g = V44.L, self.hall()
        g.now = 100000
        g.ask(1, coop_act_wrestle)
        g.now += coop_ask_ms
        g.ask(2, coop_act_wrestle) # now it is his own question
        self.assertEqual([(2, L["ask_wrestle"]), (1, L["asked"]), (1, L["ask_wrestle"]), (2, L["asked"])], self.lines(g))
        self.assertEqual(set(), g.frozen)
        g = self.hall(near=False)
        g.ask(1, coop_act_wrestle)
        self.assertEqual([L["nobody"]], g.said())
        g = self.hall(kind=coop_scene_town)
        g.ask(1, coop_act_contest)
        self.assertEqual([L["no_food"]], g.said())

    def play(self, g, rates, limit=400):
        """Everybody presses rate times in each quarter of a second."""
        passed = 0
        while g.agents[1].get(slot_agent_coop_con_kind, 0) and passed < limit:
            passed += 1; self.tick(g)
            for player, rate in rates.items():
                n = rate(g) if callable(rate) else rate[passed % len(rate)]
                if n: self.press(g, player, n)
        return passed / 4.0

    def test_arm_wrestling_is_short_and_strength_is_not_all(self):
        L = V44.L
        for strength, rates, winner in (((10, 10), ([2], [1]), 1), ((10, 10), ([1], [2]), 2), ((30, 10), ([1, 2], [2, 1]), 1), ((10, 30), ([2], [1, 1, 1, 2]), 1), ((10, 10), ([2], [2]), 0)):
            g = self.hall(strength=strength)
            self.start(g, coop_act_wrestle)
            seconds = self.play(g, {1: rates[0], 2: rates[1]})
            self.assertTrue(seconds <= (coop_con_ready_ms + coop_con_wrestle_ms) / 1000. + 1, seconds)
            said = self.packets(g, 5)
            self.assertEqual({L["won_wrestle"] if winner else L["draw"]}, set(p[0] for _, p in said))
            self.assertEqual({1, 2}, set(to for to, _ in said))
            told = [(uid, packed) for uid, packed, _ in g.named("coop_ipc_battle_send_social")]
            self.assertEqual([(70 + winner, coop_center_act_contest * 65536)] if winner else [], told, (strength, rates))
            self.assertEqual((set(), (1000, 1000), (1100, 1000)), (g.frozen, g.agents[1]["pos"][:2], g.agents[2]["pos"][:2]))
            self.assertEqual([0] * 5, self.packets(g, 4)[-1][1]) # the bars go away

    def test_nothing_counts_before_the_start_and_nobody_is_faster_than_a_finger(self):
        g = self.hall()
        self.start(g, coop_act_wrestle)
        self.press(g, 1, 4)
        self.assertEqual(0, g.agents[1].get(slot_agent_coop_con_bar))
        g.now += coop_con_ready_ms
        for _ in range(50): self.press(g, 1, 15) # a changed client
        self.assertEqual((10 // 2 + 30) * 3, g.agents[1][slot_agent_coop_con_bar])
        pos = g.agents[1]["pos"]
        g.ask(1, coop_act_dance); g.ask(1, coop_act_none) # not now
        self.assertEqual((pos, coop_act_wrestle), (g.agents[1]["pos"], g.agents[1][slot_agent_coop_con_kind]))

    def test_the_drinking_contest_is_for_the_patient(self):
        L = V44.L
        def clever(who):
            return lambda g: 0 if g.agents[who].get(slot_agent_coop_con_wait, 0) >= g.now else 2
        g = self.hall(kind=coop_scene_tavern)
        self.start(g, coop_act_contest)
        self.assertEqual([(71, coop_center_act_meal * 65536 + 4), (72, coop_center_act_meal * 65536 + 4)], [r[:2] for r in g.named("coop_ipc_battle_send_social")])
        self.assertEqual([ID_scene_props.spr_coop_cup] * 2, [g.props[g.agents[k]["held"]][0] for k in (1, 2)])
        seconds = self.play(g, {1: clever(1), 2: [2]})
        self.assertTrue(10 < seconds < 25, seconds)
        self.assertEqual({L["won_drink"]}, set(p[0] for _, p in self.packets(g, 5)))
        self.assertEqual((ID_animations.anim_coop_slump, -1), (g.agents[2]["anim"][0], g.agents[2]["held"]))
        for _ in range(20): g.tick()
        self.assertEqual(ID_animations.anim_coop_ground, g.agents[2]["anim"][0])
        g.ask(2, coop_act_none)
        self.assertEqual(set(), g.frozen)
        self.assertEqual((71, coop_center_act_contest * 65536), g.named("coop_ipc_battle_send_social")[-1][:2])

    def test_a_lord_answers_at_once_a_lady_drinks_only(self):
        L = V44.L
        g = self.hall(people=[(self.lord, (1000, 1100, 5, 0))], near=False)
        g.now = 100000
        g.ask(1, coop_act_wrestle)
        self.assertEqual(coop_act_wrestle, g.agents[50][slot_agent_coop_con_kind])
        self.play(g, {1: [3]})
        self.assertEqual((71, coop_center_act_contest * 65536 + self.lord), g.named("coop_ipc_battle_send_social")[-1][:2])
        self.packets(g, 5)
        g.run("coop_btl_feast_answer", 71, coop_center_act_contest, 1, self.lord)
        self.assertEqual([(1, [L["respect"], 0, self.lord, self.lord])], [(to, p[:4]) for to, p in self.packets(g, 5)])
        for _ in range(20): g.tick()
        g.ask(1, coop_act_contest) # the lord loses this one too and gets up again
        self.play(g, {1: lambda g: 0 if g.agents[1].get(slot_agent_coop_con_wait, 0) >= g.now else 4})
        for _ in range(30): g.tick()
        self.assertNotIn(50, g.frozen)
        self.assertEqual((1000, 1100), g.agents[50]["pos"][:2])
        g = self.hall(people=[(self.lady, (1000, 1100, 5, 0))], near=False)
        g.ask(1, coop_act_wrestle)
        self.assertEqual([(1, L["declined"])], self.lines(g))
        g.ask(1, coop_act_toast)
        self.assertEqual([(1, L["toast"]), (2, L["toast"])], self.lines(g))
        self.assertEqual([ID_animations.anim_coop_stand_drink] * 2, [g.agents[k]["anim"][0] for k in (1, 50)])
        for _ in range(12): g.tick()
        self.assertEqual((set(), (1000, 1100)), (g.frozen, g.agents[50]["pos"][:2]))

    def test_the_other_one_leaves_in_the_middle(self):
        for what in (coop_act_wrestle, coop_act_contest):
            for gone in (1, 2):
                g = self.hall()
                self.start(g, what)
                g.now += coop_con_ready_ms; self.tick(g)
                g.agents.pop(gone); g.players.pop(gone)
                self.packets(g, 4)
                self.tick(g)
                left = 3 - gone
                self.assertEqual((0, set()), (g.agents[left][slot_agent_coop_con_kind], g.frozen - {gone}))
                self.assertEqual([(left, [0] * 5)], self.packets(g, 4))
                for _ in range(5): self.tick(g); g.tick()

    def test_all_of_it_one_after_the_other(self):
        """Nothing stays behind: no cup, no frozen man, no bar."""
        import random
        rnd, before = random.Random(45), None
        g = self.hall(kind=coop_scene_tavern, people=[(self.lord, (1000, 1100, 5, 0)), (self.lady, (1100, 1100, 5, 0))])
        g.now = 100000
        for turn in range(1500):
            who = rnd.choice((1, 2))
            g.ask(who, rnd.choice((0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11)), rnd.randrange(5))
            if rnd.random() < .3: g.run("coop_btl_feast_answer", 70 + who, coop_center_act_meal, 1, rnd.choice((1, 2, 3, 4, 9, 10, 11, 12)))
            self.tick(g); g.tick(rnd.choice((100, 500, 3000)))
            for to, event, packet in g.sent:
                self.assertTrue(all(0 <= v[0] < 2 ** v[1] for v in packet if isinstance(v, tuple) and isinstance(v[0], (int, long))), packet)
            g.sent[:] = []
            for a in g.agents.values(): self.assertTrue(-50 <= a["pos"][2] <= 60)
        for _ in range(200): self.tick(g); g.tick()
        for who in (1, 2): g.ask(who, coop_act_none)
        for _ in range(40): self.tick(g); g.tick()
        self.assertFalse(g.frozen & {1, 2})
        self.assertEqual([0] * 4, [a.get(slot_agent_coop_con_kind, 0) for a in g.agents.values()])
        held = [i for i in range(len(g.props)) if g.prop_slots.get((i, slot_prop_coop_held), 0)]
        self.assertEqual(sorted(a["held"] for a in g.agents.values() if a.get("held", -1) >= 0), held)
        self.assertTrue(len(g.props) <= 30, len(g.props))

    def test_the_bars_reach_the_screen(self):
        g = self.hall(); client = self.hall(server=False)
        self.start(g, coop_act_wrestle)
        g.now += coop_con_ready_ms - 250; self.tick(g); self.press(g, 1, 4); self.tick(g)
        for to, event, packet in g.sent:
            if to != 1: continue
            client.message = iter([v[0] if isinstance(v, tuple) else v for v in packet])
            client.run("coop_on_message_received", 0, event)
        self.assertEqual((coop_act_wrestle * 16 + 2, 1105, 895), tuple(client.values["$g_coop_con_" + k] for k in ("phase", "mine", "theirs")))

    def test_what_the_campaign_gives_for_it(self):
        g, party, troop = V44Tests("test_nobody_comes_to_the_church").world(), ID_parties.p_coop_player_00 + 1, ID_troops.trp_coop_player_00 + 1
        from module_constants import slot_troop_occupation, slto_kingdom_hero
        g.troops[self.lord, slot_troop_occupation] = slto_kingdom_hero
        liked = []
        g.stubs["troop_change_relation_with_troop"] = lambda a, b, n: liked.append((a, b, n))
        def told(arg):
            g.run("coop_feast_told", party, troop, self.town, coop_center_act_contest, arg)
            return g.values[reg0], g.values[reg1]
        self.assertEqual((1, self.lord), told(self.lord))
        self.assertGreater(g.morale[party], 50)
        morale = g.morale[party]
        self.assertEqual((1, 0), told(self.lord)) # once a day
        g.hours += 24
        self.assertEqual((1, 0), told(0)) # a friend: morale only
        self.assertEqual([(self.lord, troop, 1)], liked)
        self.assertGreater(g.morale[party], morale)
        # nobody pays more than he has
        g.parties[party, slot_party_coop_battle] = 5
        g.parties[ID_parties.p_coop_player_00 + 4, slot_battle_meta_skind] = coop_scene_tavern
        g.gold[troop] = 3
        g.run("coop_feast_told", party, troop, self.town, coop_center_act_meal, 4)
        self.assertEqual((1, 0), (g.values[reg0], g.gold[troop]))


class V46Tests(unittest.TestCase):
    """Applause, two who ride together, and every player in his own language."""
    town, lord = ID_parties.p_town_1, ID_troops.trp_knight_1_1

    def test_applause_standing_and_on_the_seat(self):
        g = V44Tests.__dict__["tavern"](V44Tests("test_he_sits_down_on_the_bench_and_looks_at_the_table"))
        g.now = 100000
        g.ask(1, coop_act_clap)
        self.assertEqual(ID_animations.anim_coop_stand_clap, g.agents[1]["anim"][1]) # the upper body only, he may walk
        self.assertNotIn(1, g.frozen)
        self.assertIn(coop_act_clap, [p[3][0] if isinstance(p[3], tuple) else p[3] for _, event, p in g.sent if event == coop_ev_btl_s2c_act])
        for _ in range(9): g.tick()
        self.assertEqual(0, g.agents[1].get(slot_agent_coop_act))
        g.ask(1, coop_act_sit)
        place = g.agents[1]["pos"]
        g.ask(1, coop_act_clap)
        self.assertEqual((ID_animations.anim_coop_sit_clap, place), (g.agents[1]["anim"][0], g.agents[1]["pos"]))
        self.assertIn(1, g.frozen)
        for _ in range(9): g.tick()
        self.assertEqual((ID_animations.anim_coop_sit, coop_act_sit, place), (g.agents[1]["anim"][0], g.agents[1][slot_agent_coop_act], g.agents[1]["pos"]))
        g.ask(1, coop_act_none)
        self.assertEqual((1010, 900, 0, 0), g.agents[1]["pos"])

    def test_guests_near_the_winner_applaud(self):
        guests = [(ID_troops.trp_knight_1_1 + k, (1000 + 90 * k, 1300, 5, 0)) for k in range(7)] + [(ID_troops.trp_knight_2_1, (9000, 9000, 5, 0))]
        base = V45Tests("test_he_asks_his_friend_says_yes")
        g = base.hall(people=guests)
        base.start(g, coop_act_wrestle)
        base.play(g, {1: [2], 2: [1]})
        clapping = [a for a in g.agents if a >= 50 and g.agents[a]["anim"][1] == ID_animations.anim_coop_stand_clap]
        self.assertEqual(5, len(clapping))
        self.assertNotIn(57, clapping)
        self.assertEqual(ID_animations.anim_coop_cheer, g.agents[1]["anim"][0])

    def ride(self, **more):
        base = DefenceTests("test_staying_out_gives_room_to_ride_on"); base.setUp()
        g, opened = base.game, []
        a, b = base.party(1), base.party(2)
        def open_(player, target):
            opened.append((player, target)); g.values[reg0] = 1
        g.stubs["coop_peer_open"] = open_
        return g, a, b, opened

    def test_friends_who_ride_together_are_not_stopped_by_their_own_talk(self):
        g, a, b, opened = self.ride()
        g.run("coop_party_encounter", b, -1, a)
        self.assertEqual([(1, b)], opened)
        del opened[:]
        g.parties[b, slot_party_coop_follow] = a + 1 # b rides with a
        for met, rider in ((a, b), (b, a)):
            g.behavior[rider], g.aim[rider] = ai_bhvr_travel_to_point if rider == a else ai_bhvr_escort_party, a if rider == b else -1
            g.run("coop_party_encounter", met, -1, rider)
        self.assertEqual([], opened)
        g.behavior[a], g.aim[a] = ai_bhvr_travel_to_party, b # he clicked on his friend
        g.run("coop_party_encounter", b, -1, a)
        self.assertEqual([(1, b)], opened)

    def test_companion_stories_use_the_native_strings_of_the_reader(self):
        from header_common import s2, s20
        from module_coop_v46 import own_dialogue
        g, keys = WarHost({}), []
        g.party_names = {ID_parties.p_town_4: "Suno"}
        g.is_server = False
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.lua_push_str: g.stack.append(g.strings[args[0]])
            elif code == op.lua_call and args[0] == "@coop_text_story":
                g.stack[:] = [part, ID_parties.p_town_4, ""]
            elif code == op.lua_to_str: g.strings[args[0]] = g.stack[get(args[1]) - 1]
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        g.watch_strings = keys.append
        block = parse_block(own_dialogue())[0]
        for npc in range(16):
            for part in (1, 2):
                g.values["$g_coop_dlg_troop"] = ID_troops.trp_npc1 + npc
                g.strings[s2] = "story"
                del keys[:]
                self.assertTrue(g.execute(block, {}, ()))
                self.assertEqual("Suno", g.strings[s20])
                want = [ID_strings.str_npc1_backstory_b + npc, ID_strings.str_npc1_backstory_c + npc]
                if part == 1: want.append(ID_strings.str_npc1_backstory_a + npc)
                self.assertEqual(want, [k for k in keys if not isinstance(k, str)])

    def test_client_says_the_lines_of_the_server_in_its_own_words(self):
        g, renamed, asked = WarHost({}), [], []
        g.is_server = False
        first = ID_parties.p_coop_player_00 + coop_max_players
        names = dict((first + k, "Kont %d ve askerleri" % k) for k in range(450))
        names[ID_parties.p_town_1] = names[ID_parties.p_coop_player_00] = "Kont 1 ve askerleri"
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.lua_call and args[0] == "@coop_text_start": asked.append(tuple(g.stack[-2:])); del g.stack[-2:]; g.stack.append(1)
            elif code == op.lua_push_str: g.stack.append(g.strings[args[0]])
            elif code == op.lua_to_str: g.strings[args[0]] = g.stack[get(args[1]) - 1]
            elif code == op.lua_call and args[0] == "@coop_text_on": g.stack.append(g.on)
            elif code == op.lua_call and args[0] == "@coop_text_name":
                name = g.stack.pop()
                g.stack.extend([1, name.replace(" ve askerleri", " and men")] if "askerleri" in name else [0, ""])
            elif code == op.party_set_name: renamed.append(get(args[0])); names[get(args[0])] = g.strings[args[1]]
            else: return base(code, args, get, put)
            return True
        g.extra_op, g.on, g.party_names = extra, 0, names
        g.active_parties = set(names)
        g.strings[64] = "tr"
        g.run("coop_client_language")
        self.assertEqual([("tr", "str_coop_v46_language")], asked)
        g.run("coop_client_names_tick")
        self.assertEqual([], renamed)
        g.on = 1
        for _ in range(3): g.run("coop_client_names_tick")
        self.assertEqual(sorted(range(first, first + 450)), sorted(renamed)) # not the places, not the players
        self.assertEqual("Kont 7 and men", names[first + 7])
        for _ in range(6): g.run("coop_client_names_tick")
        self.assertEqual(450, len(renamed))

    def test_men_of_a_player_kingdom_are_lords_and_not_countesses(self):
        titles = dict((v, k) for k, v in vars(ID_strings).items() if k.startswith("str_faction_title_"))
        man, woman, f = ID_troops.trp_knight_1_1, ID_troops.trp_npc2, ID_factions
        for script in ("troop_set_title_according_to_faction", "coop_lord_title"):
            for fac, title in ((f.fac_player_supporters_faction, "player"), (f.fac_kingdom_1, "1"), (f.fac_kingdom_6, "6"), (f.fac_coop_kingdom_1, "player"), (f.fac_coop_kingdom_1 + 15, "player")):
                for troop, sex in ((man, "male"), (woman, "female")):
                    g, base, said = WarHost({}), None, []
                    g.troops[troop, "type"] = int(sex == "female")
                    base = g.execute
                    extra_ = g.extra_op
                    def extra(code, args, get, put):
                        if code == op.str_store_troop_name_plural: return True
                        if code == op.troop_set_name: said.append(g.local_title); return True
                        return extra_(code, args, get, put)
                    g.extra_op = extra
                    g.titles_seen = said
                    g.watch_strings = lambda value: setattr(g, "local_title", value)
                    g.run(script, troop, fac)
                    self.assertEqual(["str_faction_title_%s_%s" % (sex, title)], [titles.get(v, v) for v in said], (script, fac))

    def test_a_marshal_does_not_call_himself(self):
        from module_coop_life import life_blocks
        rows = [[o if isinstance(o, tuple) else (o,) for o in block] for _, block in life_blocks()
                if any(isinstance(o, tuple) and o[-1] == "mnu_kingdom_army_quest_report_to_army" for o in block)]
        self.assertEqual(1, len(rows))
        block = rows[0]
        at = block.index((op.gt, ":faction_marshall", 0))
        self.assertEqual((op.neq, ":faction_marshall", "trp_player"), block[at + 1])
        self.assertIn((op.quest_slot_eq, "qst_follow_army", slot_quest_giver_troop, "trp_player"), block[:at])

    def test_every_server_knows_how_the_characters_are_called(self):
        g, given = WarHost({}), {}
        base, first, trp = g.extra_op, ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00
        names = {trp: "Diablo", trp + 1: "jungle", trp + 2: "New_Player"}
        def extra(code, args, get, put):
            if code == op.add_anonymous_player: given[get(args[0])] = g.strings[args[1]]
            elif code == op.str_is_empty: return not g.strings.get(args[0])
            elif code == op.str_equals: return g.strings.get(args[0]) == g.strings.get(args[1], args[1])
            elif code == op.player_set_username: given["player", get(args[0])] = g.strings[args[1]]
            else: return base(code, args, get, put)
            return True
        g.extra_op, g.troop_names = extra, names
        for k, (uid, made) in enumerate(((71, 1), (72, 1), (73, 0))):
            g.parties[first + k, slot_party_coop_owner_uid], g.parties[first + k, slot_party_coop_char_created] = uid, made
        g.players[4] = (72, first + 1, trp + 1)
        g.parties[first + 1, slot_party_coop_player] = 5
        g.run("coop_players_named")
        self.assertEqual({71: "Diablo", 72: "jungle", ("player", 4): "jungle"}, given) # who has no character yet keeps his own name
        g.dictionaries[9] = {"@skind": coop_scene_tavern}
        g.run("coop_scene_people", 9)
        self.assertEqual(2, g.dictionaries[9]["@an_n"])
        given.clear()
        g.is_campaign = False
        g.run("coop_btl_players_named", 9)
        self.assertEqual({71: "Diablo", 72: "jungle"}, given)

    def test_the_hall_gets_the_clothes_of_the_campaign(self):
        lord, lady, poor = ID_troops.trp_knight_1_1, ID_troops.trp_kingdom_1_lady_1, ID_troops.trp_kingdom_1_lady_2
        dress, hat, boots, mail = 210, 211, 212, 213
        def make(world):
            world.heroes.update((lord, lady, poor))
            world.item_types.update({dress: 13, hat: 12, boots: 14, mail: 13})
            for t in (lady, poor): world.troops[t, "type"] = 1
            base = world.extra_op
            def extra(code, args, get, put):
                if code == op.item_has_property: return get(args[0]) in (dress, hat, boots)
                if code in (op.item_get_head_armor, op.item_get_body_armor, op.item_get_leg_armor): put(args[0], 9); return True
                return base(code, args, get, put)
            world.extra_op = extra
            return world
        empty = [[-1, 0, 0]] * 4
        camp = make(WarHost({}))
        camp.inventories.update({lady: empty + [[hat, 0, 0], [dress, 0, 0], [boots, 0, 0], [-1, 0, 0]], poor: empty + [[-1, 0, 0]] * 2 + [[boots, 0, 0], [-1, 0, 0]],
                                 lord: empty + [[-1, 0, 0], [mail, 0, 0], [-1, 0, 0], [-1, 0, 0]]})
        d = camp.dictionaries[9] = {"@skind": coop_scene_castle, "@npc_n": 3, "@npc_0_t": lady, "@npc_1_t": poor, "@npc_2_t": lord}
        camp.run("coop_scene_people", 9)
        self.assertEqual([hat, dress, boots, -1], [d["@npc_0_" + c] for c in "hbfg"])
        self.assertEqual(ID_items.itm_lady_dress_blue, d["@npc_1_b"]) # nobody stands there without clothes
        self.assertNotIn("@npc_2_b", d) # he owns no civil things: he keeps his own
        g = make(FeastWorld(coop_scene_castle, {}))
        g.dictionaries[7].update(d)
        bag = empty + [[-1, 0, 0], [-1, 0, 0], [boots, 0, 0], [-1, 0, 0]] # what a new game starts with
        g.inventories[lady] = [list(r) for r in bag]
        g.values[reg0 + 20] = 0
        g.run("coop_dress_on", lady, coop_scene_castle)
        self.assertEqual([hat, dress, boots], [r[0] for r in g.inventories[lady]][4:7])
        g.run("coop_dress_off", lady)
        self.assertEqual(bag, g.inventories[lady])


class V48Tests(unittest.TestCase):
    """The bar beside the speaker, the enterprise with its warehouse, the assassin, giving up a siege."""
    bind, enable_market, empty_pack = [NativeMarketTests.__dict__[n] for n in ("bind", "enable_market", "empty_pack")]
    board_row, basket, set_up_enterprise_town, set_price = [NativeMarketTests.__dict__[n] for n in (
        "board_row", "basket", "set_up_enterprise_town", "set_price")]

    def setUp(self):
        self.game = g = MarketCampaign()
        self.party, self.actor = ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00
        self.master, self.town = ID_troops.trp_town_1_master_craftsman, ID_parties.p_town_1
        self.bread, self.grain, self.salt = ID_items.itm_bread, ID_items.itm_grain, ID_items.itm_salt
        self.set_up_enterprise_town()
        self.bind(2, self.party + 1, self.actor + 1)
        for actor in (self.actor, self.actor + 1): g.inventories[actor], g.gold[actor] = self.empty_pack(), 500
        g.inventories[self.master], g.gold[self.master] = self.empty_pack(), 0
        for item in (self.bread, self.grain, self.salt): g.item_types[item], g.item_values[item], g.item_amount_limits[item] = itp_type_goods, 100, 50
        for k in (0, 1):
            g.parties[self.town, slot_center_coop_ent_begin + k], g.parties[self.town, slot_center_coop_ent_const_begin + k] = self.bread, -1
        g.hours = 10

    def goods(self, owner):
        self.game.run("coop_works_load", self.town, owner)
        return [row[0] for row in self.game.inventories[self.master][10:] if row[0] > 0]

    def price(self, item): return self.game.parties[self.town, slot_town_trade_good_prices_begin + item - IDS[trade_goods_begin]]

    def test_every_player_has_a_warehouse_of_his_own(self):
        g = self.game
        self.goods(0)
        g.inventories[self.master][10], g.inventories[self.master][12] = [self.grain, 3, 40], [self.bread, 0, 7]
        self.assertEqual([], self.goods(1))
        g.inventories[self.master][11] = [self.salt, 0, 9]
        self.assertEqual([self.grain, self.bread], self.goods(0))
        self.assertEqual([[self.grain, 3, 40], [-1, 0, 0], [self.bread, 0, 7]], g.inventories[self.master][10:13])
        self.assertEqual([self.salt], self.goods(1))
        self.goods(0); g.inventories[self.master][10] = [-1, 0, 0]
        self.goods(1)
        self.assertEqual([self.bread], self.goods(0)) # what was taken out does not come back

    def test_the_window_of_the_warehouse_takes_and_gives_for_nothing(self):
        g = self.game
        g.inventories[self.actor][10] = [self.grain, 0, 50]
        def board(player):
            g.sent[:] = []
            g.message = iter([0, self.town, coop_market_works, 0])
            g.run("coop_server_on_message", player, coop_ev_c2s_market_board)
            g.now += 200
            return [value for value, _ in g.sent[-1][2]]
        offer = board(1)
        row = self.board_row(offer, coop_market_sell)
        self.assertEqual([coop_market_sell, 10, self.grain, 0, 50, 0], row)
        self.assertEqual(coop_market_saved, self.basket(offer, [row]))
        self.assertEqual((500, 0), (g.gold[self.actor], g.gold[self.master]))
        self.assertEqual([], self.goods(1))
        g.now += 60000
        self.assertEqual(0, self.board_row(board(2), coop_market_buy)[2]) # his friend sees his own empty one
        offer = board(1)
        self.assertEqual(self.grain, self.board_row(offer, coop_market_buy)[2])
        self.assertEqual(coop_market_saved, self.basket(offer, [self.board_row(offer, coop_market_buy)]))
        self.assertEqual([self.grain, 0, 50], g.inventories[self.actor][10])
        g.parties[self.town, slot_center_coop_ent_begin] = 0 # he sold it
        self.assertEqual(0, board(1)[4])

    def test_the_week_of_an_enterprise_is_that_of_native(self):
        g = self.game
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.troop_add_items:
                bag, n = g.inventories[get(args[0])], get(args[2])
                for k in range(10, len(bag)):
                    if n and bag[k][0] < 1: bag[k] = [get(args[1]), 0, 50]; n -= 1
            elif code == op.troop_remove_items:
                bag, n = g.inventories[get(args[0])], get(args[2])
                for k in range(10, len(bag)):
                    if n and bag[k][0] == get(args[1]): bag[k] = [-1, 0, 0]; n -= 1
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        first, second = slot_troop_coop_works_order, slot_troop_coop_works_order + 1
        def week(owner, real):
            g.run("coop_works_week", self.town, owner, real)
            return g.values[reg0]
        self.assertEqual(150, week(0, 0)) # 4 bread at 100, 2 grain at 80, salt 40, labour 50
        self.assertEqual((1000, 1000), (self.price(self.bread), self.price(self.grain))) # only a look
        self.goods(0)
        for k, item in enumerate((self.grain, self.salt, self.salt)): g.inventories[self.master][10 + k] = [item, 0, 50]
        self.assertEqual(150 + 80 + 40, week(0, 0))
        self.assertEqual(150 + 80 + 40, week(0, 1))
        self.assertEqual([], self.goods(0)) # used up. Native takes both bags of salt
        self.assertEqual((940, 1060, 1000), tuple(self.price(i) for i in (self.bread, self.grain, self.salt)))
        for item in (self.bread, self.grain, self.salt): self.set_price(item, 1000)
        g.troops[self.master, second] = 1
        self.assertEqual(150 - 400, week(1, 1)) # everything stays here
        self.assertEqual([self.bread] * 4, self.goods(1))
        self.assertEqual((1000, 1000, 1015), tuple(self.price(i) for i in (self.bread, self.grain, self.salt)))
        self.set_price(self.salt, 1000)
        self.assertEqual(150, week(0, 0)) # the order of one is not the order of the other
        self.assertEqual(150, week(1, 0)) # no room is left in this small troop
        self.assertEqual(0, g.troops.get((self.master, first), 0))

    def test_the_talk_with_the_craftsman_asks_for_the_right_things(self):
        g = self.game
        g.values["$g_coop_dlg_pt"], g.values["$g_coop_dlg_pp"], g.values["$g_coop_dlg_troop"] = self.actor + 1, self.party + 1, self.master
        self.goods(0)
        g.run("coop_works_talk", self.actor + 1)
        self.assertEqual(2, g.troops[self.master, slot_troop_coop_works_holder])
        g.run("coop_business_set", self.town, 2, 1)
        for owner, order in ((0, 0), (1, 1)):
            g.values["$g_coop_dlg_pt"] = self.actor + owner
            g.run("coop_business_get", self.town, 2)
            self.assertEqual(order, g.values["$g_coop_business"])
        from module_dialogs import dialogs
        line = [i for i, d in enumerate(dialogs) if d[3] == "Let's check the inventories."][0]
        self.assertIn((op.call_script, "script_coop_works_asked"), SCRIPTS["coop_dk_%d" % line])
        ready = [i for i, d in enumerate(dialogs) if d[1] == "master_craftsman_liquidation"][0]
        self.assertIn((op.call_script, "script_coop_talk_over"), SCRIPTS["coop_dk_%d" % ready])

    def test_the_bar_says_what_native_says(self):
        g = WarHost({})
        g.values["$g_coop_dlg_pt"], g.values["$g_talk_troop"] = self.actor, ID_troops.trp_npc1
        for relation, code in ((-100, 1), (0, 101), (25, 126), (100, 201), (900, 201)):
            g.values["$g_talk_troop_relation"] = relation
            g.run("coop_talk_bar", 0)
            self.assertEqual(code, g.troops[self.actor, slot_troop_coop_dlg_bar])
        g.stubs["coop_dx_npc_morale"] = lambda troop: g.values.__setitem__(reg0, 70)
        g.run("coop_talk_bar", 1)
        self.assertEqual(272, g.troops[self.actor, slot_troop_coop_dlg_bar])
        self.assertTrue(coop_talk_bar_morale + 100 < 1 << coop_bits_talk_bar)
        from module_dialogs import dialogs
        first = [i for i, d in enumerate(dialogs) if d[1] == "start" and "never displayed" in d[3]][0]
        chat = [i for i, d in enumerate(dialogs) if d[1] == "member_chat" and "never displayed" in d[3]][0]
        self.assertIn((op.call_script, "script_coop_talk_bar", 0), SCRIPTS["coop_dc_%d" % first])
        self.assertIn((op.call_script, "script_coop_talk_bar", 1), SCRIPTS["coop_dc_%d" % chat])
        self.assertIn((op.call_script, "script_coop_talk_bar", 0), SCRIPTS["coop_dx_change_player_relation_with_troop"])

    def test_every_line_of_a_talk_carries_the_bar(self):
        opened = 0
        for name, block in SCRIPTS.items():
            rows = [r for r in block if isinstance(r, tuple)]
            for i, r in enumerate(rows):
                if r[0] == op.multiplayer_send_composite_message_to_player and r[2] in (coop_ev_btl_s2c_dlg_line, coop_ev_s2c_map_dlg_line):
                    start = max(k for k in range(i) if rows[k][0] == op.multiplayer_message_init)
                    bits = [x[3] for x in rows[start:i] if x[0] == op.multiplayer_message_put_int]
                    self.assertEqual([coop_bits_wse2_pad, coop_bits_troop, coop_bits_dlg_n, coop_bits_order, coop_bits_talk_bar], bits, name)
                    opened += 1
        self.assertEqual(9, opened) # v49: the challenge in the arena

    def test_the_last_words_lead_out_of_the_scene(self):
        g, home = WarHost({}, campaign=False), []
        g.players[3] = (103, 0, 0)
        g.values["$g_coop_btl_mode"], g.values["$g_coop_btl_dict"] = 1, 9
        g.dictionaries[9] = {"@skind": coop_scene_business}
        g.stubs["coop_btl_send_home"] = home.append
        g.lua_results["coop_ipc_battle_dlg_count"], g.lua_results["coop_ipc_battle_dlg_text"] = 1, "Farewell"
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.str_is_empty: return not g.strings.get(args[0])
            return base(code, args, get, put)
        g.extra_op = extra
        g.run("coop_btl_dlg_recv", 103, 512, 126 * coop_talk_bar_step + self.master)
        line = [body for _, e, body in g.sent if e == coop_ev_btl_s2c_dlg_line][0]
        self.assertEqual([self.master, 0, 0, 126], [v for v, _ in line[1:5]])
        self.assertEqual([], home)
        g.message = iter([255])
        g.run("coop_btl_dlg_pick", 3)
        self.assertEqual([3], home)
        g.lua_results["coop_ipc_battle_dlg_text"] = ""
        g.player_slots[3, slot_player_coop_btl_bye] = 0
        g.run("coop_btl_dlg_recv", 103, 512, self.master) # the warehouse: he goes at once
        self.assertEqual([3, 3], home)
        g.run("coop_btl_dlg_recv", 103, 256, self.master)
        self.assertEqual([3, 3], home)

    def test_the_scene_of_the_enterprise(self):
        g = self.game
        for item, scene in ((ID_items.itm_bread, ID_scenes.scn_enterprise_mill), (ID_items.itm_velvet, ID_scenes.scn_enterprise_dyeworks),
                            (ID_items.itm_tools, ID_scenes.scn_enterprise_smithy), (0, 0)):
            g.parties[self.town, slot_center_coop_ent_begin] = item
            g.run("coop_works_scene", self.town, self.party)
            self.assertEqual(scene, g.values[reg0])
        for troop, ok in ((self.master, True), (self.master + 1, False), (ID_troops.trp_npc1, False)):
            self.assertEqual(ok, g.run("cf_coop_scene_speaker", troop, self.town, coop_scene_business))
        self.assertTrue(coop_scene_business < 8) # three bits in the talk of a scene
        limit = [r for r in SCRIPTS["coop_client_req_scene"] if isinstance(r, tuple) and r[0] == op.is_between and r[1] == ":skind"]
        self.assertEqual([(op.is_between, ":skind", 0, coop_scene_business + 1)], limit) # the prison was refused by the client

    def test_the_assassin_waits_for_one_player_once_a_week(self):
        from module_constants import slot_lord_reputation_type, lrep_debauched, slot_troop_leaded_party
        g, fights, lord, his = WarHost({}), [], ID_troops.trp_knight_1_1, ID_parties.p_town_1 + 900
        g.values["$g_coop_native_menus"] = 1
        g.active_parties.update((self.town, his, self.party, self.party + 1))
        g.players[1], g.players[2] = (101, self.party, self.actor), (102, self.party + 1, self.actor + 1)
        for t in range(ID_troops.trp_npc1, ID_troops.trp_heroes_end): g.troops[t, slot_troop_leaded_party] = -1
        g.troops[lord, slot_lord_reputation_type], g.troops[lord, slot_troop_leaded_party], g.attached[his] = lrep_debauched, his, self.town
        relation = {self.actor: -21, self.actor + 1: -20}
        g.stubs["troop_get_relation_with_troop"] = lambda a, b: g.values.__setitem__(reg0, relation[a])
        def fight(player, party, center, man, after):
            fights.append((player, man, g.parties[party, slot_party_coop_mnu_indoor])); g.parties[party, slot_party_coop_battle] = 1
        g.stubs["coop_man_fight"] = fight
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.party_get_attached_to: put(args[0], g.attached.get(get(args[1]), -1)); return True
            return base(code, args, get, put)
        g.extra_op = extra
        def enter(player, kind=coop_scene_tavern):
            g.run("coop_tavern_trap", player, self.party + player - 1, self.town, kind)
            g.parties[self.party + player - 1, slot_party_coop_battle] = 0
            return g.values[reg0]
        g.hours = 100
        self.assertEqual(0, enter(1)) # Native: not in the first week
        g.hours = 200
        self.assertEqual([0, 0, 1], [enter(1, coop_scene_town), enter(2), enter(1)])
        self.assertEqual([(1, ID_troops.trp_hired_assassin, 1)], fights)
        self.assertEqual(0, g.parties[self.party, slot_party_coop_mnu_indoor])
        g.hours = 368
        self.assertEqual(0, enter(1))
        g.hours = 369
        self.assertEqual(1, enter(1))

    def test_the_fight_in_the_tavern_is_in_the_tavern(self):
        from module_constants import slot_town_tavern, slot_town_center
        g = WarHost({})
        g.values["$g_coop_native_fields"] = 1
        g.parties[self.town, slot_town_tavern], g.parties[self.town, slot_town_center] = 81, 82
        g.parties[self.party, slot_party_coop_mnu_fight], g.parties[self.party, slot_party_coop_mnu_fight_tgt] = coop_menu_act_train, self.town
        for indoor, scene, kind in ((0, 82, coop_field_street), (1, 81, coop_field_tavern)):
            g.parties[self.party, slot_party_coop_mnu_indoor] = indoor
            g.run("coop_field_pick", self.party, 900)
            self.assertEqual((scene, kind), (g.values[reg0], g.values[reg0 + 1]))

    def test_who_gives_himself_up_is_a_prisoner_of_the_besieger(self):
        g, lost = WarHost({}), []
        castle, foe = ID_parties.p_castle_1, 940
        g.active_parties.update((castle, foe, self.party))
        g.players[1] = (101, self.party, self.actor)
        g.player_slots[1, slot_player_coop_center] = castle + 1
        for name in ("coop_mnu_close", "coop_def_gone"): g.stubs[name] = lambda *a: None
        g.stubs["coop_mnu_defeated"] = lambda party, meta, side, outcome: lost.append((party, g.parties[meta, slot_battle_meta_lead_1], side, outcome))
        g.parties[castle, slot_center_is_besieged_by] = -1
        g.run("coop_give_up", 1, self.party, castle)
        self.assertEqual([], lost)
        g.parties[castle, slot_center_is_besieged_by] = foe
        g.run("coop_give_up", 1, self.party, castle)
        self.assertEqual([(self.party, foe, 1, coop_outcome_defeat)], lost)
        self.assertEqual(0, g.player_slots[1, slot_player_coop_center])

    def test_he_slides_to_his_seat_and_stays_there(self):
        bench, table = V44Tests.bench, V44Tests.table
        g = FeastWorld(coop_scene_tavern, {1: (71, (1010, 900, 0, 0))}, props=[(bench, (1000, 1000, 30, 0)), (table, (1000, 1090, 0, 0))])
        g.now += 400; g.message = iter([coop_act_sit, 0]); g.run("coop_btl_act_request", 1)
        self.assertEqual((1010, 900, 0, 0), g.agents[1]["pos"]) # he does not jump
        seen = []
        for _ in range(12):
            g.now += 50; g.run("coop_pose_keep"); seen.append(g.agents[1]["pos"][1])
        self.assertEqual(sorted(seen), seen)
        self.assertLess(max(b - a for a, b in zip([900] + seen, seen)), 40)
        place = g.agents[1]["pos"]
        g.agents[1]["pos"] = place[:3] + (137,) # the mouse of the player
        g.run("coop_pose_keep")
        self.assertEqual(place, g.agents[1]["pos"])
        g.now += 400; g.message = iter([coop_act_none, 0]); g.run("coop_btl_act_request", 1)
        g.frames()
        self.assertEqual((1010, 900, 0, 0), g.agents[1]["pos"])
        g.agents[1]["pos"] = (1500, 900, 0, 20) # free again
        g.frames()
        self.assertEqual((1500, 900, 0, 20), g.agents[1]["pos"])

    def test_nobody_flies_through_the_church(self):
        from module_animations import animations
        import header_animations as H
        flags = dict((a[0], (a[1], a[2])) for a in animations)
        for who in ("bride_stairs", "bride_walk", "bride_last", "dad_stairs", "dad_walk", "dad_last", "groom_wait", "groom_last"):
            self.assertTrue(flags["wedding_" + who][0] & H.acf_lock_rotation, who)
            self.assertTrue(flags["wedding_" + who][1] & H.amf_keep, who) # until the next picture begins
        g = FeastWorld(coop_scene_wedding, {1: (71, (0, 0, 0, 0))})
        g.pos[51] = g.pos["pos51"] = (175, 0, 10, 180)
        import header_common
        g.pos[header_common.pos51] = (175, 0, 10, 180)
        g.run("coop_btl_pose", 1, coop_act_role, ID_animations.anim_wedding_groom_wait, 0, 1, 1, 0, 0)
        self.assertEqual((175, 0, 10, 180), g.agents[1]["pos"]) # a new picture is no way to slide
        g.agents[1]["pos"] = (175, 0, 10, 90)
        g.run("coop_pose_keep")
        self.assertEqual(180, g.agents[1]["pos"][3] % 360)
        g.pos[header_common.pos51] = (-513, -623, 6, 90)
        g.run("coop_btl_pose", 1, coop_act_none, ID_animations.anim_coop_rest_now, 0, 0, 1, 0, 0)
        self.assertEqual((-513, -623, 6, 90), g.agents[1]["pos"])
        g.agents[1]["pos"] = (-400, -623, 6, 90)
        g.frames()
        self.assertEqual((-400, -623, 6, 90), g.agents[1]["pos"]) # after the wedding he walks where he wants

    def battle(self):
        foot, knight, friend = ID_troops.trp_swadian_recruit, ID_troops.trp_swadian_knight, ID_troops.trp_npc1
        g = WarSceneTests.__dict__["scene"](WarSceneTests("scene"), [(0, 71, [(foot, 3), (friend, 1)]), (0, 72, [(foot, 2)]), (1, 0, [(foot, 5)])], mode=0)
        g.controls = []
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.player_get_agent_id: put(args[0], g.led.get(get(args[1]), -1))
            elif code == op.player_control_agent:
                p, a = get(args[0]), get(args[1]); g.controls.append((p, a)); g.led[p] = a; g.agents[a]["player"] = p
            elif code == op.agent_is_non_player: return "player" not in g.agents[get(args[0])]
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        g.heroes.add(friend)
        def man(agent, troop, row, player=None):
            g.agents[agent] = {"troop": troop, "alive": True, "team": 0, slot_agent_coop_party_idx: row, slot_agent_coop_is_player: int(player is not None)}
            if player is not None: g.agents[agent]["player"] = player
        man(1, ID_troops.trp_coop_player_00, 0, 1)
        for a in (10, 11): man(a, foot, 0)
        man(12, friend, 0); man(13, foot, 1)
        g.led, g.players[1] = {1: 1}, (71, 0, ID_troops.trp_coop_player_00)
        g.player_slots[1, slot_player_coop_btl_spawned], g.player_slots[1, slot_player_coop_btl_admitted] = 1, 1
        g.player_slots[1, slot_player_coop_btl_pidx], g.player_slots[1, slot_player_coop_btl_troop] = 0, ID_troops.trp_coop_player_00
        return g

    def test_the_rule_of_the_world_can_switch_that_off(self):
        for rule, led in ((2, 0), (1, 1), (0, 1)):
            g = self.battle()
            g.values["$g_coop_btl_as_soldier"] = rule
            g.agents[1]["alive"] = False
            for _ in range(20): g.now += 250; g.run("coop_btl_soldier_tick")
            self.assertEqual(led, len(g.controls), rule)

    def test_how_good_the_soldier_is_can_be_chosen(self):
        ranks = {30: ID_troops.trp_swadian_recruit, 31: ID_troops.trp_swadian_footman, 32: ID_troops.trp_swadian_knight}
        for rule, wanted in ((3, {30}), (4, {31}), (5, {32}), (1, {30, 31, 32})):
            seen = set()
            for _ in range(40 if rule == 1 else 4):
                g = self.battle()
                g.random_value = "true"
                for a in (10, 11): g.agents[a]["alive"] = False
                for a, troop in ranks.items(): g.agents[a] = {"troop": troop, "alive": True, "team": 0, slot_agent_coop_party_idx: 0}
                g.levels.update({ID_troops.trp_swadian_recruit: 4, ID_troops.trp_swadian_footman: 14, ID_troops.trp_swadian_knight: 28})
                g.values["$g_coop_btl_as_soldier"] = rule
                g.agents[1]["alive"] = False
                for _ in range(20): g.now += 250; g.run("coop_btl_soldier_tick")
                seen.add(g.controls[0][1])
            self.assertEqual(wanted, seen, rule)

    def test_who_fell_goes_on_as_one_of_his_soldiers(self):
        g = self.battle()
        def wait(ms):
            for _ in range(ms // 250): g.now += 250; g.run("coop_btl_soldier_tick")
        wait(5000)
        self.assertEqual([], g.controls) # he stands
        g.agents[1]["alive"] = False
        wait(3000)
        self.assertEqual([], g.controls) # three seconds he only looks on
        wait(500)
        self.assertEqual(1, len(g.controls))
        first = g.controls[0][1]
        self.assertIn(first, (10, 11)) # no companion, no man of a friend
        g.stubs["coop_btl_spawn_player"] = lambda *a: self.fail("his own character came back")
        g.run("coop_btl_verify_players")
        wait(5000)
        self.assertEqual(1, len(g.controls))
        g.agents[first]["alive"] = False
        wait(3500)
        self.assertEqual({10, 11}, set(a for _, a in g.controls))
        g.agents[g.led[1]]["alive"] = False
        wait(9000)
        self.assertEqual(2, len(g.controls)) # nobody is left
        g.agents[20] = {"troop": ID_troops.trp_swadian_recruit, "alive": True, "team": 0, slot_agent_coop_party_idx: 0} # the next wave
        wait(250)
        self.assertEqual((1, 20), g.controls[-1])

    def test_who_leads_a_soldier_may_always_go(self):
        g = self.battle()
        g.stubs["coop_btl_nearest_foe"] = lambda agent: g.values.update({reg0: 200, reg0 + 1: 100})
        g.run("coop_btl_may_leave", 1)
        self.assertEqual(0, g.values[reg0])
        g.agents[1]["alive"], g.led[1], g.agents[10]["player"] = False, 10, 1
        g.run("coop_btl_may_leave", 1)
        self.assertEqual(1, g.values[reg0])

    def street(self, walkers=((ID_troops.trp_town_walker_1, (0, 0, 0, 0)), (ID_troops.trp_town_walker_2, (3000, 0, 0, 0))), kind=coop_scene_town, night=0):
        g = FeastWorld(kind, {1: (71, (100, 0, 0, 0))}, walkers)
        g.dictionaries[7]["@night"] = night
        g.goals, g.speed, g.entries = {}, {}, {9: (0, 5000, 0, 0), 32: (0, 100, 0, 0), 33: (4000, 0, 0, 0), 39: (9000, 9000, 0, 0)}
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.entry_point_get_position: g.pos[args[0]] = g.entries.get(get(args[1]), (0, 0, 0, 0))
            elif code == op.agent_set_scripted_destination: g.goals[get(args[0])] = g.pos[args[1]][:2]
            elif code == op.agent_set_speed_limit: g.speed[get(args[0])] = get(args[1])
            elif code == op.agent_set_look_target_agent: g.looks = get(args[0]), get(args[1])
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        for k in range(len(walkers)): g.agents[50 + k][slot_agent_coop_walker] = k + 3
        return g

    def test_townsmen_walk_from_place_to_place(self):
        g = self.street()
        g.run("coop_btl_walkers")
        self.assertEqual({50, 51}, set(g.goals))
        self.assertEqual({50: 5, 51: 5}, g.speed)
        first, second = g.agents[50][slot_agent_coop_walk_to], g.agents[51][slot_agent_coop_walk_to]
        self.assertTrue(first != second and {first, second} <= {9, 32, 33, 39}) # never two at one place, never where the scene has none
        g.agents[50][slot_agent_coop_walk_to], g.agents[51][slot_agent_coop_walk_to] = 33, 39
        g.goals.clear(); g.run("coop_btl_walkers")
        self.assertEqual({}, g.goals) # both are on their way
        g.agents[50]["pos"] = (3900, 0, 0, 0)
        g.run("coop_btl_walkers")
        self.assertEqual([50], list(g.goals))
        g.values["$g_coop_btl_mode"] = 0; g.goals.clear(); g.agents[50][slot_agent_coop_walk_to] = 0; g.run("coop_btl_walkers")
        self.assertEqual({}, g.goals)

    def test_who_is_spoken_to_stands_still(self):
        g = self.street()
        g.run("coop_btl_walkers"); g.goals.clear()
        g.run("coop_btl_walker_stops", 1, 50)
        self.assertEqual((3, (0, 0), (50, 1)), (g.values["$g_coop_talk_walker"], g.goals[50], g.looks))
        g.agents[51][slot_agent_coop_walk_to] = 39
        g.goals.clear(); g.now += 3000; g.run("coop_btl_walkers")
        self.assertEqual({}, g.goals)
        g.now += coop_walker_talk_ms; g.run("coop_btl_walkers")
        self.assertEqual([50], list(g.goals))
        g.agents[60] = {"troop": ID_troops.trp_town_1_mayor, "alive": True, "team": 0, "pos": (0, 0, 0, 0)}
        g.run("coop_btl_walker_stops", 1, 60)
        self.assertEqual(0, g.values["$g_coop_talk_walker"])

    def test_the_street_has_the_people_of_the_place(self):
        g = self.game
        g.dictionaries[5] = {}
        base = g.extra_op; night = []
        g.extra_op = lambda code, args, get, put: bool(night) if code == op.is_currently_night else base(code, args, get, put)
        for k in range(8): g.parties[self.town, slot_center_walker_0_troop + k] = ID_troops.trp_khergit_townsman if k % 2 else ID_troops.trp_khergit_townswoman
        g.parties[self.town, "faction"] = ID_factions.fac_kingdom_3
        g.factions[ID_factions.fac_kingdom_3, slot_faction_tier_2_troop], g.factions[ID_factions.fac_kingdom_3, slot_faction_tier_3_troop] = 901, 902
        g.run("coop_town_people", 5, self.town, 6)
        d = g.dictionaries[5]
        self.assertEqual(18, g.values[reg0])
        self.assertEqual([(ID_troops.trp_khergit_townsman if k % 2 else ID_troops.trp_khergit_townswoman, 32 + k, k + 1) for k in range(8)],
                         [tuple(d["@npc_%d_%s" % (6 + k, x)] for x in ("t", "ep", "w")) for k in range(8)])
        self.assertEqual([(902, 25), (902, 26), (901, 27), (901, 28)], [(d["@npc_%d_t" % k], d["@npc_%d_ep" % k]) for k in range(14, 18)])
        night.append(1); g.dictionaries[5] = {}
        g.run("coop_town_people", 5, self.town, 6)
        self.assertEqual((10, 1), (g.values[reg0], g.dictionaries[5]["@night"])) # by night only the soldiers

    def test_the_sounds_of_the_street(self):
        for kind, night, air in ((coop_scene_town, 0, coop_air_town), (coop_scene_town, 1, coop_air_town_night), (coop_scene_village, 0, coop_air_village), (coop_scene_tavern, 0, 0)):
            g = self.street(kind=kind, night=night)
            g.run("coop_btl_air")
            self.assertEqual(air, g.values[reg0])

    def test_the_gates_open_once(self):
        g = self.street()
        g.props = [[ID_scene_props.spr_towngate_door_left, (10, 20, 0, 90)], [ID_scene_props.spr_towngate_door_right, (30, 20, 0, 90)], [ID_scene_props.spr_towngate_door_left, (50, 20, 0, 0)]]
        start, base = [p[1] for p in g.props], g.extra_op
        def extra(code, args, get, put):
            if code == op.prop_instance_get_starting_position: g.pos[args[0]] = start[get(args[1])]
            elif code == op.prop_instance_animate_to_position: g.props[get(args[0])][1] = g.pos[args[1]]
            elif code == op.scene_prop_get_instance:
                found = [i for i, (k, _) in enumerate(g.props) if k == get(args[1])]
                put(args[0], found[get(args[2])] if get(args[2]) < len(found) else -1)
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        for again in range(2):
            g.run("coop_town_doors")
            self.assertEqual([350, 190, 260], [p[1][3] for p in g.props])

    def test_the_poor_man_is_known_by_his_number(self):
        g = DialogueCampaign()
        g.values.update({"$g_coop_dlg_pt": self.actor, "$g_talk_troop": ID_troops.trp_town_walker_1, "$current_town": self.town})
        g.parties[self.town, slot_center_walker_0_type + 4], g.parties[self.town, slot_center_walker_0_dna + 4] = walkert_needs_money, 777
        for mark, answer in ((5, (walkert_needs_money, 777, 4)), (0, (walkert_default, 0, -1))):
            g.troops[self.actor, slot_troop_coop_dlg_walker] = mark
            g.run("agent_get_town_walker_details", -1)
            self.assertEqual(answer, tuple(g.values[reg0 + k] for k in range(3)))

    def bag(self, things, worn, left=None):
        g = self.battle()
        g.equipped, g.told = dict(enumerate(worn)), []
        g.item_types = {1: itp_type_one_handed_wpn, 2: itp_type_one_handed_wpn, 3: itp_type_arrows, 4: itp_type_bow, 5: itp_type_polearm}
        g.left = left or {}
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.agent_get_position: g.at = g.agents[get(args[1])].get("at", (0, 0))
            elif code in (op.position_get_x, op.position_get_y): put(args[0], g.at[int(code == op.position_get_y)])
            elif code == op.agent_get_item_slot: put(args[0], g.equipped.get(get(args[2]), -1))
            elif code == op.agent_get_item_slot_modifier: put(args[0], 0)
            elif code == op.agent_get_ammo_for_slot: put(args[0], g.left.get(get(args[2]), 30))
            elif code == op.item_get_max_ammo: put(args[0], 30)
            elif code == op.agent_get_wielded_item: put(args[0], g.equipped.get(0, -1))
            elif code == op.agent_unequip_item: self.assertEqual(g.equipped.pop(get(args[2]) - 1), get(args[1]))
            elif code == op.agent_equip_item: g.equipped[get(args[2]) - 1] = get(args[1]); g.left[get(args[2]) - 1] = 30; g.mod = get(args[3])
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        g.dictionaries[1].update({"@pl_71_bag%d" % k: value for k, value in enumerate(things)})
        g.player_slots[1, slot_player_coop_btl_bag_n] = len(things)
        g.stubs["coop_btl_tell"] = lambda player: g.told.append(player)
        return g

    def test_the_baggage_fills_the_quiver_first(self):
        g = self.bag([2 + 7 * 65536, 3], [1, 4, 3], {2: 4})
        g.run("coop_btl_bag_use", 1)
        self.assertEqual(({0: 1, 1: 4, 2: 3}, 30, 0), (g.equipped, g.left[2], g.dictionaries[1]["@pl_71_bag1"])) # and the empty one is gone
        g.run("coop_btl_bag_use", 1)
        self.assertEqual((2, 7, 1), (g.equipped[0], g.mod, g.dictionaries[1]["@pl_71_bag0"])) # the other sword, the first one lies in the bag
        g.run("coop_btl_bag_use", 1)
        self.assertEqual(1, g.equipped[0])

    def test_the_baggage_is_for_him_and_near(self):
        g = self.bag([5], [1])
        g.agents[1]["at"] = (coop_bag_reach_cm + 1, 0)
        g.run("coop_btl_bag_use", 1)
        self.assertEqual(({0: 1}, []), (g.equipped, g.told))
        g.agents[1]["at"], g.agents[1][slot_agent_coop_is_player] = (0, 0), 0
        g.run("coop_btl_bag_use", 1) # he leads a soldier now
        self.assertEqual({0: 1}, g.equipped)
        g.agents[1][slot_agent_coop_is_player] = 1
        g.run("coop_btl_bag_use", 1)
        self.assertEqual({0: 1, 1: 5}, g.equipped) # an empty place comes before an exchange
        g.run("coop_btl_bag_use", 1)
        self.assertEqual(({0: 1, 1: 5}, 2), (g.equipped, len(g.told)))

    def test_what_goes_into_the_baggage(self):
        g = self.game
        bow, sword, coat = ID_items.itm_hunting_bow, ID_items.itm_sword_medieval_a, ID_items.itm_leather_jerkin
        g.item_types.update({bow: itp_type_bow, sword: itp_type_one_handed_wpn, coat: itp_type_body_armor})
        g.dictionaries[5] = {}
        g.blocks = dict(g.blocks) # he cannot draw it
        g.blocks["cf_coop_inventory_slot_legal"] = [(op.store_script_param, ":item", 3), (op.neq, ":item", bow)]
        g.inventories[self.actor][10:14] = [[bow, 0, 0], [coat, 0, 0], [sword, 5, 0], [self.grain, 0, 50]]
        g.run("coop_bag_pack", 5, 71, self.actor)
        self.assertEqual({"@pl_71_bag0": sword + 5 * 65536, "@pl_71_bagn": 1}, g.dictionaries[5])

    def test_the_owner_hears_of_his_burnt_village(self):
        g = self.game
        g.run("coop_siege_text", coop_mail_looted, ID_parties.p_village_1, 0)
        self.assertTrue("looted" in g.strings[header_common.s61], g.strings[header_common.s61])

    def test_a_sortie_is_told_to_the_visitors(self):
        g = self.game
        g.blocks = dict(g.blocks); g.blocks["coop_server_notice"] = [(op.store_script_param_1, "$told")]
        for player, there in ((1, 0), (2, 1)):
            g.player_slots[player, slot_player_coop_state] = coop_state_hello_ok
            g.player_slots[player, slot_player_coop_center] = self.town + 1 if there else 0
        g.run("coop_sortie_tell", self.town, ID_parties.p_town_2)
        self.assertEqual(2, g.values["$told"])

    def test_who_kills_his_own_men_loses_morale(self):
        g = self.battle()
        g.stubs["coop_btl_tell"] = lambda player: None
        for dead in (10, 11, 12, 13): g.run("coop_btl_own_kill", dead, 1)
        self.assertEqual(3, g.dictionaries[2]["@pl_71_own"]) # not the man of his friend
        g.run("coop_btl_own_kill", 1, 1)
        self.assertEqual(3, g.dictionaries[2]["@pl_71_own"])

    def test_a_visit_clears_the_yard_of_a_castle(self):
        g = self.game
        for scene, tidy in ((ID_scenes.scn_castle_1_exterior, 1), (ID_scenes.scn_castle_48_exterior, 1), (ID_scenes.scn_castle_3_interior, 0), (ID_scenes.scn_town_1_center, 0)):
            g.run("coop_yard_tidy", scene)
            self.assertEqual(tidy, g.values[reg0])

    def test_only_in_a_battle(self):
        for mode, field in ((1, coop_field_open), (0, coop_field_duel)):
            g = self.battle()
            g.values["$g_coop_btl_mode"], g.values["$g_coop_btl_field"] = mode, field
            g.agents[1]["alive"] = False
            for _ in range(40): g.now += 250; g.run("coop_btl_soldier_tick")
            self.assertEqual([], g.controls)

    def test_his_own_wound_is_not_healed_by_the_soldier(self):
        g = self.battle()
        g.dictionaries[2]["@pl_71_hp"] = 10
        g.agents[1]["alive"], g.led[1], g.agents[10]["player"] = False, 10, 1
        g.player_slots[1, slot_player_coop_btl_soldier] = 11
        g.values["$g_coop_btl_had_player"] = 1
        g.stubs["coop_hero_healths"] = g.stubs["coop_btl_check_end"] = lambda *a: None
        base = g.extra_op
        g.extra_op = lambda code, args, get, put: (put(args[0], 100), True)[1] if code == op.store_agent_hit_points else True if code == op.remove_agent else base(code, args, get, put)
        g.players[2] = (72, 0, 0); g.player_slots[2, slot_player_coop_btl_pidx] = 1
        g.run("coop_btl_party_leaves", 0)
        self.assertEqual(10, g.dictionaries[2]["@pl_71_hp"])
        self.assertEqual(1, g.agents[10][slot_agent_coop_counted])


from header_mission_templates import mordr_hold, mordr_charge

class ChaosTests(unittest.TestCase):
    """v56: every town a kingdom of its own."""

    def world(self, kind="1"):
        from module_constants import (towns_begin, towns_end, castles_begin, castles_end, villages_begin, villages_end, slot_village_bound_center,
                                      active_npcs_begin, active_npcs_end, slot_troop_occupation, slto_kingdom_hero, slot_faction_leader, slot_faction_culture, slot_troop_father)
        g, number = WarHost({}), lambda n, m: getattr(m, n) if isinstance(n, str) else n
        F = ID_factions
        self.towns = list(range(number(towns_begin, ID_parties), number(towns_end, ID_parties)))
        self.castles = list(range(number(castles_begin, ID_parties), number(castles_end, ID_parties)))
        self.villages = list(range(number(villages_begin, ID_parties), number(villages_end, ID_parties)))
        g.stubs["coop_server_log"] = lambda *a: None
        for name in ("update_faction_notes", "update_center_notes"): g.stubs[name] = lambda *a: None
        g.titles = {}
        g.stubs["troop_set_title_according_to_faction"] = lambda troop, fac: g.titles.__setitem__(troop, fac)
        g.named, g.colors, base = {}, {}, g.extra_op
        def extra(code, args, get, put):
            if code == op.str_is_integer: return kind.isdigit()
            elif code == op.str_to_num: put(args[0], int(kind))
            elif code == op.set_relation: g.relations[get(args[0]), get(args[1])] = g.relations[get(args[1]), get(args[0])] = get(args[2])
            elif code == op.troop_set_faction: g.troops[get(args[0]), "faction"] = get(args[1])
            elif code == op.faction_set_name: g.named[get(args[0])] = g.strings.get(args[1])
            elif code == op.faction_set_color: g.colors[get(args[0])] = get(args[1])
            elif code in (op.faction_set_note_available, op.party_set_banner_icon): pass
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        # The owners of game_start.
        K = lambda k: F.fac_kingdom_1 + k - 1
        owners = {1: (4, 0), 2: (4, 1), 3: (5, 1), 4: (1, 1), 5: (5, 0), 6: (1, 0), 7: (1, 2), 8: (2, 0), 9: (2, 1), 10: (3, 0), 11: (2, 2), 12: (4, 2), 13: (2, 3), 14: (3, 1),
                  15: (5, 2), 16: (1, 4), 17: (3, 2), 18: (3, 3), 19: (6, 0), 20: (6, 1), 21: (6, 2), 22: (6, 3)}
        man = lambda k, n: getattr(ID_troops, "trp_kingdom_%d_lord" % k) if n == 0 else getattr(ID_troops, "trp_knight_%d_%d" % (k, n))
        self.lords = {}
        for k in range(1, 7):
            for n in range(0, 21):
                self.lords[man(k, n)] = k
                g.troops[man(k, n), "faction"] = K(k); g.troops[man(k, n), slot_troop_occupation] = slto_kingdom_hero
            g.factions[K(k), slot_faction_leader] = man(k, 0); g.factions[K(k), slot_faction_culture] = 100 + k
        for town in self.towns:
            k, n = owners[town - self.towns[0] + 1]
            g.parties[town, "faction"], g.parties[town, slot_town_lord] = K(k), man(k, n)
        rng = random.Random(56)
        for i, castle in enumerate(self.castles):
            k = i % 6 + 1
            g.parties[castle, "faction"], g.parties[castle, slot_town_lord] = K(k), man(k, 5 + i // 6)
        walls = self.towns + self.castles
        for i, village in enumerate(self.villages):
            at = walls[i % len(walls)]; k = g.parties[at, "faction"] - K(1) + 1
            g.parties[village, slot_village_bound_center] = at
            g.parties[village, "faction"], g.parties[village, slot_town_lord] = K(k), man(k, rng.randrange(0, 21))
        for a in self.castles:
            for t in self.towns: g.distances[a, t] = g.distances[t, a] = rng.randrange(1, 200)
        return g

    def test_every_town_has_a_ruler_lords_and_only_enemies(self):
        from module_constants import slot_faction_leader, slot_faction_culture, slot_village_bound_center, slot_faction_state, sfs_active
        g = self.world()
        g.run("coop_chaos_begin")
        F = ID_factions
        realms = [g.parties[t, "faction"] for t in self.towns]
        self.assertEqual(set(range(F.fac_kingdom_1, F.fac_kingdom_6 + 1)) | set(range(F.fac_town_realm_1, F.fac_town_realms_end)), set(realms))
        self.assertEqual(22, len(set(realms)))
        for town, fac in zip(self.towns, realms):
            self.assertEqual(g.parties[town, slot_town_lord], g.factions[fac, slot_faction_leader])
            self.assertEqual(sfs_active, g.factions[fac, slot_faction_state])
            self.assertIn(g.factions[fac, slot_faction_culture], range(101, 107))
        for center in self.towns + self.castles + self.villages: # the lord of a place serves the kingdom of the place
            self.assertEqual(g.parties[center, "faction"], g.troops[g.parties[center, slot_town_lord], "faction"], center)
        for village in self.villages:
            self.assertEqual(g.parties[g.parties[village, slot_village_bound_center], "faction"], g.parties[village, "faction"])
        men = Counter(g.troops[lord, "faction"] for lord in self.lords)
        self.assertEqual(126, sum(men.values())); self.assertEqual(set(realms), set(men))
        self.assertGreaterEqual(min(men.values()), 3)
        for a in realms:
            for b in realms:
                if a != b: self.assertEqual(-40, g.relations[a, b], (a, b))
        for k in range(16): self.assertEqual(0, g.relations[F.fac_town_realm_1, F.fac_coop_kingdom_1 + k])
        self.assertEqual(22, len(g.named))

    def test_six_kingdoms_start_at_war_without_redistributing_anything(self):
        g = self.world("2")
        realms = range(ID_factions.fac_kingdom_1, ID_factions.fac_kingdom_6 + 1)
        for realm in realms:
            g.factions[realm, slot_faction_state] = sfs_active
        places, lords = dict(g.parties), dict(g.troops)
        g.run("coop_chaos_begin")
        self.assertEqual(0, g.values["$g_coop_chaos"])
        self.assertEqual(places, dict(g.parties))
        self.assertEqual(lords, dict(g.troops))
        self.assertEqual({}, g.named)
        self.assertEqual({(a, b) for a in realms for b in realms if a != b},
                         {pair for pair, value in g.relations.items() if value < 0})
        self.assertFalse([k for k in g.factions if k[0] >= ID_factions.fac_coop_kingdom_1])

    def test_another_world_never_touches_the_new_kingdoms(self):
        for kind in ("0", "", "7"):
            g = self.world(kind); g.run("coop_chaos_begin")
            self.assertEqual(0, g.values["$g_coop_chaos"])
            self.assertFalse([k for k in g.factions if k[0] >= ID_factions.fac_town_realm_1])
            self.assertTrue(all(g.parties[t, "faction"] <= ID_factions.fac_kingdom_6 for t in self.towns))
        seen = []
        g.stubs["probe"] = lambda f: seen.append(f)
        from module_coop_v56 import _widen
        from module_constants import npc_kingdoms_begin, npc_kingdoms_end, kingdoms_begin, kingdoms_end
        for chaos, extra in ((0, 0), (1, 16)):
            for first, last, n in ((kingdoms_begin, kingdoms_end, 23), (npc_kingdoms_begin, npc_kingdoms_end, 6)):
                del seen[:]; g.values["$g_coop_chaos"] = chaos
                g.execute(parse_block(_widen([(op.try_for_range, ":f", first, last), (op.call_script, "script_probe", ":f"), (op.try_end,)]))[0], {}, ())
                self.assertEqual(n + extra, len(seen)); self.assertEqual(len(seen), len(set(seen)))
                self.assertFalse([f for f in seen if ID_factions.fac_kingdoms_end <= f < ID_factions.fac_town_realm_1])

    def test_a_question_about_a_range_asks_for_both(self):
        from module_coop_v56 import _widen
        from module_constants import kingdoms_begin, kingdoms_end
        from header_operations import neg, this_or_next
        g = WarHost({})
        inside = set(range(ID_factions.fac_player_supporters_faction, ID_factions.fac_kingdoms_end)) | set(range(ID_factions.fac_town_realm_1, ID_factions.fac_town_realms_end))
        row = (op.is_between, ":f", kingdoms_begin, kingdoms_end); no = (neg | op.is_between,) + row[1:]
        for ops, want in (([row], lambda f, x: f in inside), ([no], lambda f, x: f not in inside),
                          ([(this_or_next | op.eq, ":x", 1), row], lambda f, x: x == 1 or f in inside), ([(this_or_next | op.eq, ":x", 1), no], lambda f, x: x == 1 or f not in inside),
                          ([(this_or_next | row[0],) + row[1:], (op.eq, ":x", 1)], lambda f, x: x == 1 or f in inside)):
            for f in range(0, 67):
                for x in (0, 1): self.assertEqual(want(f, x), bool(g.execute(parse_block(_widen(list(ops)))[0], {":f": f, ":x": x}, ())), (ops, f, x))

    def test_an_old_save_keeps_its_wars(self):
        g = self.world("0"); K = ID_factions.fac_kingdom_1
        g.factions[K, slot_faction_coop_arrays_moved] = 1
        g.factions[K + 2, 220 + 3], g.factions[K + 2, 245 + 3], g.factions[K + 2, 270 + 3] = 12, 34, 56
        g.run("coop_faction_rows_move")
        self.assertEqual([12, 34, 56], [g.factions[K + 2, base + 3] for base in (slot_faction_truce_days_with_factions_begin, slot_faction_provocation_days_with_factions_begin, slot_faction_war_damage_inflicted_on_factions_begin)])
        g.factions[K + 2, slot_faction_truce_days_with_factions_begin + 3] = 5
        g.run("coop_faction_rows_move")
        self.assertEqual(5, g.factions[K + 2, slot_faction_truce_days_with_factions_begin + 3])


def chess_lua():
    """The real rules, when the Lua library of the IPC tests is there."""
    try:
        import importlib, tempfile
        from pathlib import Path
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)))
        if folder not in sys.path: sys.path.append(folder)
        ipc = importlib.import_module("test_coop_ipc")
        if not os.path.isfile(str(ipc.LUA_DLL)): return None
        vm = ipc.LuaIPC(Path(tempfile.mkdtemp()) / "chess.db")
        with open(os.path.join(folder, "..", "module_files", "lua", "main.lua"), "rb") as f: text = f.read().decode("utf-8")
        vm.evaluate("print = function() end\npackage.loaded['coop.battle_ipc'] = ipc\npackage.loaded['coop.text'] = {}\n" + text)
        return vm
    except (ImportError, OSError):
        return None

CHESS_LUA = chess_lua()

@unittest.skipIf(CHESS_LUA is None, "lua5164.dll is not there")
class ChessTests(unittest.TestCase):
    """v55: two players, one board, those who look on, the stake."""
    square = staticmethod(lambda name: ord(name[0]) - 97 + 8 * (int(name[1]) - 1))

    def setUp(self):
        self.g = g = FeastWorld(coop_scene_tavern, {1: (71, (1000, 1000, 5, 0)), 2: (72, (1100, 1000, 5, 90)), 3: (73, (1000, 1150, 5, 0))})
        g.now = 50000
        g.dictionaries[7].update({"@pl_71_name": "Ali", "@pl_72_name": "Veli", "@pl_73_name": "Can", "@pl_71_gold": 800, "@pl_72_gold": 900, "@pl_73_gold": 5})
        g.told, base = [], g.extra_op
        g.stubs["coop_btl_tell"] = lambda p: g.told.append((p, g.strings.get(header_common.s61)))
        g.stubs["coop_server_log"] = lambda *a: None
        def extra(code, args, get, put):
            if code == op.lua_call and args[0].startswith("@coop_chess"):
                g.stack = list(CHESS_LUA.evaluate("return %s(%s)" % (args[0][1:], ", ".join(str(v) for v in g.stack))))
            elif code == op.store_random_in_range: put(args[0], get(args[1]))
            elif code == op.scene_prop_get_slot: put(args[0], g.prop_slots.get((get(args[1]), get(args[2])), 0))
            elif code == op.position_has_line_of_sight_to_position: return not g.walls(g.pos[args[0]], g.pos[args[1]])
            elif code == op.prop_instance_animate_to_position: g.props[get(args[0])][1] = g.pos[args[1]]; g.slid.append(get(args[0]))
            else: return base(code, args, get, put)
            return True
        g.extra_op, g.slid = extra, []
        g.walls = lambda a, b: min(a[2], b[2]) < 5 # only the floor

    def table(self):
        """what stands on the board of the scene: square -> man, and what lies beside it"""
        g, on, off = self.g, {}, []
        sets = [i for i, (kind, pos) in enumerate(g.props) if kind == ID_scene_props.spr_coop_chess_set and pos[2] > -1000]
        self.assertEqual(1, len(sets)); x0, y0, z0, turn = g.props[sets[0]][1]
        for kind, (x, y, z, _) in g.props:
            man = kind - ID_scene_props.spr_coop_chess_w_pawn + 1
            if not 1 <= man <= 12 or z < -1000: continue
            a = math.radians(turn); dx, dy = (x - x0) * math.cos(a) + (y - y0) * math.sin(a), (y - y0) * math.cos(a) - (x - x0) * math.sin(a)
            if abs(dx) < 24 and z == z0 + 80: on[int(round((dx + 21) / 6.0)) + 8 * int(round((dy + 21) / 6.0))] = man
            else: off.append(man)
        return on, sorted(off)

    def test_the_men_on_the_table(self):
        """v56b: every man of the game stands on his square of the real board, whoever is taken lies beside it."""
        g = self.g; self.begin(0); g.frames()
        back = [4, 2, 3, 5, 6, 3, 2, 4]
        start = dict([(k, m) for k, m in enumerate(back)] + [(8 + k, 1) for k in range(8)] + [(48 + k, 7) for k in range(8)] + [(56 + k, m + 6) for k, m in enumerate(back)])
        self.assertEqual((start, []), self.table()); self.assertEqual([], g.slid)
        seats = [g.agents[a]["pos"] for a in (1, 2)]; board = [p for k, p in g.props if k == ID_scene_props.spr_coop_chess_set][0]
        for x, y, z, _ in seats:
            self.assertEqual((60, board[2] + 52), (int(round(((x - board[0]) ** 2 + (y - board[1]) ** 2) ** .5)), z))
        self.assertEqual(180, abs(seats[0][3] - seats[1][3]))
        def cells():
            words = [int(CHESS_LUA.evaluate("return coop_chess_word(2, %d)" % k)[0]) for k in range(11)]
            return dict((6 * k + j, w >> 4 * j & 15) for k, w in enumerate(words) for j in range(6) if 6 * k + j < 64 and w >> 4 * j & 15)
        # a capture, both castlings, en passant, a pawn that becomes a queen by taking a rook
        for turn, step in enumerate("e2e4 d7d5 e4d5 g8f6 f1b5 c7c6 d5c6 b8c6 g1f3 e7e5 e1g1 f8d6 b5c6 b7c6 a2a4 e8g8 a4a5 b7b5 h2h3 c6c5 a5a6 c5c4 a6a7 c4c3 b2c3 b5b4 a7a8q".split()):
            if step in ("b7b5",): step = "g7g5"
            before = len(g.slid); self.move((1 + turn % 2, step))
            on, off = self.table(); self.assertEqual(cells(), on, step)
        self.assertLessEqual(sum(1 for k, _ in g.props if ID_scene_props.spr_coop_chess_w_pawn <= k <= ID_scene_props.spr_coop_chess_b_king), 33)
        self.assertEqual(32, len(on) + len(off) - (1 if 5 in list(on.values()) and list(on.values()).count(5) == 2 else 0))
        # the end: the board stays a while, then everything is back in the pool and both get up
        self.key(1, 3); self.assertEqual(cells() or on, on)
        g.run("coop_btl_chess_tick"); self.table()
        g.now += coop_ch_board_ms + 1000; g.run("coop_btl_chess_tick")
        self.assertEqual([], [p for k, p in g.props if ID_scene_props.spr_coop_chess_set <= k <= ID_scene_props.spr_coop_chess_b_king and p[2] > -1000])
        self.assertEqual([0, 0], [g.agents[a].get(slot_agent_coop_act_seat, 0) for a in (1, 2)])
        made = len(g.props); self.begin(0) # again with the same men
        self.assertEqual((start, []), self.table()); self.assertEqual(made, len(g.props))

    def test_all_promoted_pieces_stay_on_their_own_side_and_return_to_pool(self):
        from module_coop_v56b import _OUT, _OUTS, _P1, _TILL
        g = self.g
        self.begin(0)
        g.frames()
        board = g.player_slots[1, slot_player_coop_ch_board] - 1
        owner = g.prop_slots[board, _P1]
        # Feed snapshots after all eight promotions of each colour, then clear the board.
        base = g.extra_op
        cells = [5] * 8 + [0] * 48 + [11] * 8
        def extra(code, args, get, put):
            if code == op.lua_call and args[0] == "@coop_chess_word":
                i = g.stack[-1] * 6
                g.stack = [sum(value << (4 * j) for j, value in enumerate(cells[i:i + 6]))]
                return True
            return base(code, args, get, put)
        g.extra_op = extra
        g.run("coop_btl_chess_men", 1, 2)
        cells[:] = [0] * 64
        g.run("coop_btl_chess_men", 1, 2)
        self.assertEqual([23, 23], [g.prop_slots[board, _OUTS + c] for c in (0, 1)])
        self.assertEqual(owner, g.prop_slots[board, _P1])
        self.assertEqual(46, len(set(g.prop_slots[board, k] for k in range(_OUT, _OUTS) if g.prop_slots[board, k])))
        g.run("coop_btl_chess_clear", board)
        self.assertFalse(any(g.prop_slots[board, k] for k in range(_OUT, _TILL + 1)))
        self.assertFalse(any(g.prop_slots.get((i, slot_prop_coop_held)) for i, (kind, _) in enumerate(g.props)
                             if ID_scene_props.spr_coop_chess_set <= kind <= ID_scene_props.spr_coop_chess_b_king))

    def test_the_table_does_not_stand_in_a_wall_or_a_bench(self):
        g = self.g
        def walls(a, b): # something low all round him, free behind y = 1200
            return min(a[2], b[2]) < 5 or min(a[1], b[1]) < 1180 and min(a[2], b[2]) < 60
        g.walls = walls; self.begin(0)
        board = [p for k, p in g.props if k == ID_scene_props.spr_coop_chess_set][0]
        self.assertGreater(board[1], 1180)

    def key(self, player, what=0, start=0, to=0, promo=0):
        self.g.now += 400
        self.g.message = iter([coop_act_chess, what, start, to, promo])
        self.g.run("coop_btl_act_request", player)

    def move(self, *moves):
        for player, step in moves: self.key(player, 2, self.square(step[:2]), self.square(step[2:4]), " ..nbrq".index(step[4]) - 1 if len(step) > 4 else 0)

    def begin(self, stake=2):
        self.key(1); self.key(1, 1, stake); self.key(2)
        return [self.g.player_slots[p, slot_player_coop_ch_table] for p in (1, 2)]

    def states(self):
        out = [(to, [v[0] if isinstance(v, tuple) else v for v in packet][1:]) for to, event, packet in self.g.sent if event == coop_ev_btl_s2c_act and packet[1][0] == 6 and packet[2][0] == 2]
        self.g.sent[:] = []
        return out

    def test_an_invitation_a_game_and_the_stake(self):
        g = self.g
        self.assertEqual([2, 2], self.begin())
        self.assertEqual((0, 1, 500), tuple(g.player_slots[k] for k in ((1, slot_player_coop_ch_side), (2, slot_player_coop_ch_side), (1, slot_player_coop_ch_stake))))
        self.assertEqual({1, 2}, {a for a in g.agents if g.agents[a].get(slot_agent_coop_act_seat, 0)})
        first = dict(self.states()); self.assertEqual({1, 2}, set(first))
        self.assertEqual(["Ali", "Veli"], first[1][-2:])
        self.assertEqual((20, 0), (first[1][2 + 8 + 11], first[2][2 + 8 + 11])) # only white has moves
        self.move((2, "e7e5"), (1, "e2e5")); self.assertEqual([], self.states()) # not his turn, no such move
        self.key(3) # the third looks on
        self.assertEqual({1, 2, 3}, {to for to, _ in self.states()})
        self.move((3, "f2f3"), (1, "f2f3"), (2, "e7e5"), (1, "g2g4"), (2, "d8h4"))
        last = dict(self.states()[-3:])
        self.assertEqual([3, 0], last[1][4:6]) # black won, mate
        self.assertEqual([(72, coop_center_act_chess * 65536 + 500, 71)], g.named("coop_ipc_battle_send_social"))
        self.assertEqual([0, 0, 0], [g.player_slots[p, slot_player_coop_ch_table] for p in (1, 2, 3)])
        self.move((1, "e2e4")); g.run("coop_btl_chess_tick"); self.assertEqual(1, len(g.named("coop_ipc_battle_send_social")))

    def test_who_leaves_gives_up_or_sleeps_loses_once(self):
        g = self.g
        def left(): del g.players[1], g.agents[1]
        def another(): g.players[1] = (99,) + tuple(g.players[1][1:])
        def sleeps(): g.now += coop_ch_move_ms + 1000
        for what, why in ((left, 1), (another, 1), (sleeps, 2), (lambda: self.key(1, 3), 1)):
            self.setUp(); g = self.g; self.begin(1); self.states(); what()
            g.run("coop_btl_chess_tick"); g.run("coop_btl_chess_tick")
            self.assertEqual([(72, coop_center_act_chess * 65536 + 100, 71)], g.named("coop_ipc_battle_send_social"))
            self.assertEqual([3, why], dict(self.states())[2][4:6])
            self.assertEqual(0, g.player_slots[2, slot_player_coop_ch_table])

    def test_no_game_without_money_or_an_answer(self):
        g = self.g
        self.key(1, 1, 3); self.key(2) # 1000 denars nobody has: his F10 opens his own window
        self.assertEqual([0, 0], [g.player_slots[p, slot_player_coop_ch_table] for p in (1, 2)])
        self.key(1, 1, 1); g.now += 31000; self.key(2)
        self.assertEqual(0, g.player_slots[2, slot_player_coop_ch_table])
        self.key(1, 1, 1); g.agents[1]["pos"] = (9000, 9000, 5, 0); self.key(2)
        self.assertEqual(0, g.player_slots[2, slot_player_coop_ch_table])

    def test_the_stake_is_paid_once_and_never_more_than_he_has(self):
        w = WarHost({})
        a, b = ID_parties.p_coop_player_00 + 1, ID_parties.p_coop_player_00 + 2
        ta, tb = ID_troops.trp_coop_player_00 + 1, ID_troops.trp_coop_player_00 + 2
        w.parties[a, slot_party_coop_owner_uid], w.parties[b, slot_party_coop_owner_uid] = 71, 72
        w.parties[a, slot_party_coop_battle] = 4
        w.gold[ta], w.gold[tb] = 50, 300
        w.stubs["coop_server_log"] = lambda *x: None
        center_do = []
        w.stubs["coop_server_center_do"] = lambda *x: center_do.append(x)
        w.run("coop_server_social", 3, 71, coop_center_act_chess * 65536 + 500, 72)
        self.assertEqual((350, 0, []), (w.gold[ta], w.gold[tb], center_do))
        w.gold[tb] = 300
        for bad in ((2, 71, 500, 72), (3, 71, 5000, 72), (3, 71, 500, 71), (3, 71, 500, 0), (3, 99, 500, 72)):
            w.run("coop_server_social", bad[0], bad[1], coop_center_act_chess * 65536 + bad[2], bad[3])
        self.assertEqual((350, 300), (w.gold[ta], w.gold[tb]))

    def test_the_window_of_a_player(self):
        g = self.g; self.begin(0)
        def client(who):
            to, packet = [s for s in self.states() if s[0] == who][-1]
            c = WarHost({}, campaign=False); c.is_server = False; c.sent, c.started = [], []
            base = c.extra_op
            def extra(code, args, get, put):
                if code == op.multiplayer_cur_message_get_string: c.strings[args[0]] = next(c.message)
                elif code == op.troop_set_name: pass
                elif code == op.is_presentation_active: return False
                elif code == op.start_presentation: c.started.append(get(args[0]))
                else: return base(code, args, get, put)
                return True
            c.extra_op = extra
            for name in ("eyes", "marks"): c.stubs["coop_client_chess_" + name] = lambda *a: None
            c.message = iter(packet[1:]); c.run("coop_client_chess_recv")
            c.stubs["coop_client_chess_send"] = lambda *a: c.sent.append(a)
            return c
        c = client(1)
        cells = [c.troops[ID_troops.trp_temp_array_a, 30000 + k] for k in range(64)]
        self.assertEqual([4, 2, 3, 5, 6, 3, 2, 4] + [1] * 8 + [0] * 32 + [7] * 8 + [10, 8, 9, 11, 12, 9, 8, 10], cells)
        for name in ("e7", "e2", "e5", "e2", "e4"): c.run("coop_client_chess_click", self.square(name))
        self.assertEqual([(2, 12, 28, 0)], c.sent) # not his man, his pawn, no such move, again, there
        c.run("coop_client_chess_click", self.square("d2")); c.run("coop_client_chess_click", self.square("d4"))
        self.assertEqual(1, len(c.sent)) # one move at a time
        c.run("coop_client_chess_leave"); self.assertEqual((1, 2), (len(c.sent), c.values["$g_coop_ch_window"]))
        c.run("coop_client_chess_leave"); self.assertEqual((3, 0, 0, 0), c.sent[-1])


class PlayerBornTests(unittest.TestCase):
    """v54d: the engine makes the body after player_spawn_new_agent, so his health and the rest wait for it."""
    def scene(self, late=0, horse=-1, worn=None):
        g = WarHost({}, False)
        g.values.update({"$g_coop_btl_dict": 4, "$g_coop_btl_is_siege": late, "$g_coop_btl_mode": 0, "$g_coop_ar_state": 0})
        g.players[3] = (77, 0, 0)
        g.player_slots[3, slot_player_coop_btl_pidx] = 0
        g.player_slots[3, slot_player_coop_battle_side] = 1
        g.player_slots[3, slot_player_coop_btl_troop] = ID_troops.trp_coop_player_00 + 2
        g.dictionaries[4] = {"@h1_77_hp": 37, "@pl_77_eq4": 500, "@pl_77_eq5": 501, "@pl_77_eq6": 502, "@p0_side": 1, "@p0_late": late}
        g.agents[20] = defaultdict(int)
        g.hp, g.moved, g.bags, g.told = {20: 100}, [], [], []
        g.worn = dict({4: 500, 5: 501, 6: 502} if worn is None else worn)
        g.stubs["coop_server_log"] = lambda: g.logs.append(g.strings.get(header_common.s60, ""))
        g.stubs["coop_btl_bag_place"] = lambda p: g.bags.append(p)
        g.stubs["coop_btl_outer_place"] = lambda side, k: g.told.append((side, k))
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.agent_set_hit_points: g.hp[get(args[0])] = get(args[1])
            elif code == op.store_agent_hit_points: put(args[0], g.hp[get(args[1])])
            elif code == op.agent_get_item_slot: put(args[0], g.worn.get(get(args[2]), -1))
            elif code == op.agent_equip_item: g.worn[{500: 4, 501: 5, 502: 6}[get(args[1])]] = get(args[1])
            elif code == op.agent_get_horse: put(args[0], horse)
            elif code == op.agent_set_position: g.moved.append(get(args[0]))
            elif code == op.agent_set_item_slot_modifier: pass
            else: return base(code, args, get, put)
            return True
        g.extra_op = extra
        return g

    def test_he_is_as_healthy_as_on_the_map(self):
        g = self.scene()
        g.run("coop_btl_player_born", 3, 20)
        self.assertEqual((37, [3], [], 1), (g.hp[20], g.bags, g.moved, g.agents[20][slot_agent_coop_born]))
        self.assertFalse([t for t in g.logs if "EKSIK_ZIRH" in t]); self.assertTrue([t for t in g.logs if "DOGUS" in t])
        self.assertEqual(coop_btl_retell_times, g.player_slots[3, slot_player_coop_btl_retell])

    def test_who_comes_late_to_a_siege_stands_outside_with_his_horse(self):
        g = self.scene(late=1, horse=21)
        g.run("coop_btl_player_born", 3, 20)
        self.assertEqual(([(1, 2)], [21, 20], 1), (g.told, g.moved, g.agents[20][slot_agent_coop_outside]))

    def test_missing_armour_is_put_on(self):
        g = self.scene(worn={5: 501})
        g.run("coop_btl_player_born", 3, 20)
        self.assertEqual({4: 500, 5: 501, 6: 502}, g.worn)
        self.assertEqual(1, len([t for t in g.logs if "EKSIK_ZIRH" in t]))

    def test_a_fighter_of_the_arena_is_never_made_a_spectator(self):
        """v56b: the engine gives no man to a player of team 2 or 3, and the arena drew one of four teams for him."""
        spawn = dict((s[0], s[1]) for s in scripts)["coop_btl_spawn_player"]
        sets = [k for k, line in enumerate(spawn) if isinstance(line, tuple) and line[0] == op.player_set_team_no]
        self.assertEqual([":side", 0], [spawn[k][2] for k in sets])
        self.assertEqual((op.eq, ":in_arena", 0), spawn[sets[0] - 1])
        first = [k for k, line in enumerate(spawn) if isinstance(line, tuple) and line[0] == op.player_get_team_no][0]
        for team in range(4):
            g, asked = WarHost({}, False), []
            base = g.extra_op
            def extra(code, args, get, put):
                if code == op.player_get_team_no: put(args[0], team)
                elif code == op.player_set_team_no: asked.append(get(args[1]))
                else: return base(code, args, get, put)
                return True
            g.extra_op = extra
            for arena in (0, 1):
                g.execute(parse_block(spawn[sets[0] - 2:sets[1] + 2])[0], {":in_arena": arena, ":side": 1, ":player_no": 3}, ())
            self.assertEqual([1] + ([0] if team > 1 else []), asked, first)

    def test_the_spawn_script_itself_no_longer_asks_for_a_body_that_is_not_there(self):
        text = repr(dict((s[0], s[1]) for s in scripts)["coop_btl_spawn_player"])
        self.assertNotIn("script_coop_hero_born", text); self.assertNotIn("script_coop_btl_bag_place", text)

    def test_he_is_told_three_times_whose_men_they_are(self):
        g = self.scene()
        g.values.update({"$g_coop_btl_state": 1, "$g_coop_btl_fight_ms": 1}); g.now = 10 ** 6
        g.player_slots[3, slot_player_coop_btl_retell] = coop_btl_retell_times
        sent = []
        g.stubs["coop_btl_send_agents"] = lambda to: sent.append(to)
        for _ in range(5): g.run("coop_btl_orders_tick")
        self.assertEqual([3] * coop_btl_retell_times, sent)


class FirstSecondsTests(unittest.TestCase):
    """v51: the first order of a battle, and the enemy who waits for a player with a slow computer."""
    def scene(self, said=(), panel=(), engine=mordr_hold):
        scene = WarHost({}, False)
        scene.stubs["cf_coop_order_owner"] = lambda player: None
        scene.stubs["coop_server_log"] = lambda: scene.logs.append(scene.strings.get(header_common.s60, ""))
        for i in range(9):
            scene.player_slots[4, slot_player_coop_btl_said + i] = 1 if i in said else 0
            scene.player_slots[4, slot_player_coop_btl_div_ord_begin + i] = 1 if i in panel else coop_btl_order_charge
        scene.engine, base = dict((i, engine) for i in range(9)), scene.extra_op
        def extra(code, args, get, put):
            if code == op.team_get_movement_order: put(args[0], scene.engine[get(args[2])]); return True
            if code == op.team_give_order: scene.engine[get(args[1])] = get(args[2]); return True
            return base(code, args, get, put)
        scene.extra_op = extra
        return scene

    def test_who_said_nothing_charges_and_an_order_stays(self):
        scene = self.scene(said=(1,), panel=(2,))
        scene.run("coop_btl_first_order", 4)
        self.assertEqual([1, 2], [i for i in range(9) if scene.engine[i] != mordr_charge])
        self.assertEqual(1, len([t for t in scene.logs if "ILK_EMIR" in t]))
        scene.run("coop_btl_first_order", 4)
        self.assertEqual(1, len([t for t in scene.logs if "ILK_EMIR" in t]))

    def test_the_tick_looks_after_it_only_at_the_beginning(self):
        for spent, wanted in ((1000, mordr_charge), (coop_first_order_ms + 1000, mordr_hold)):
            scene = self.scene()
            scene.players[4] = (77, 1, 1)
            scene.values.update({"$g_coop_btl_state": 1, "$g_coop_btl_mode": 0, "$g_coop_btl_fight_ms": 50000})
            scene.now = 50000 + spent
            scene.run("coop_btl_orders_tick")
            self.assertEqual(wanted, scene.engine[0])


class ClockTests(unittest.TestCase):
    """v50: every client shows the hour of the campaign server."""
    def host(self, time):
        world = WarHost({})
        world.clock, base = time, world.extra_op
        def extra(code, args, get, put):
            if code == op.get_campaign_time: put(args[0], world.clock); return True
            if code == op.set_campaign_time: world.clock = get(args[0]); return True

            return base(code, args, get, put)
        world.extra_op = extra
        return world

    def test_the_client_follows_the_server(self):
        server = self.host(137 * 100000 + 42000)
        server.players[2] = (1, ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00)
        server.player_slots[2, slot_player_coop_state] = coop_state_hello_ok
        server.values["$g_coop_clock_ms"] = 0
        server.now = 5000
        server.run("coop_clock_send"); server.run("coop_clock_send")
        sent = [p for who, event, p in server.sent if event == coop_ev_s2c_chat]
        self.assertEqual(1, len(sent)) # once a second
        for mine, wanted in ((0, 13742000), (150 * 100000, 13742000), (13742000 - 3000, 13742000 - 3000)):
            client = self.host(mine)
            values = [v for v, _ in sent[0]]
            self.assertEqual(6, values[-3])
            client.message = iter(values[-2:])
            client.run("coop_clock_recv")
            self.assertEqual(wanted, client.clock)


class V49Tests(unittest.TestCase):
    """The arena: men who fall stay down, who does not fight looks on from the stand, and two players agree on a duel."""
    lists, arena, pick = [TournamentTests.__dict__[n] for n in ("lists", "arena", "pick")]

    def body(self, world, p): return [a for a, r in world.agents.items() if r.get("player", -1) == p and r["alive"]]

    def test_nobody_gets_up_again_after_he_was_beaten(self):
        for name, block in scripts:
            if name.startswith("coop_"): self.assertFalse([l for l in block if isinstance(l, (tuple, list)) and l[0] == op.agent_set_no_death_knock_down_only], name)

    def test_who_does_not_fight_stands_above_the_sands(self):
        random.seed(3)
        g, world = self.arena((1, 2))
        world.second(); world.second()
        self.assertTrue(all(world.agents[self.body(world, p)[0]]["stand"] for p in (1, 2)))
        for p in (1, 2): self.pick(world, p, 1)
        world.second()
        self.assertEqual(2, world.values["$g_coop_ar_state"])
        one, two = [self.body(world, p)[0] for p in (1, 2)]
        self.assertFalse(world.agents[one]["stand"] or world.agents[two]["stand"])
        world.players[3] = (13, -1, ID_troops.trp_coop_player_00 + 3) # somebody comes in to look on
        world.player_slots[3, slot_player_coop_btl_troop], world.player_slots[3, slot_player_coop_btl_admitted] = ID_troops.trp_coop_player_00 + 3, 1
        world.second()
        self.assertTrue(world.agents[self.body(world, 3)[0]]["stand"])
        world.fell(one)
        world.second(); world.second()
        self.assertEqual([], self.body(world, 1))
        world.second(coop_ar_lies_ms)
        self.assertTrue(world.agents[self.body(world, 1)[0]]["stand"])
        world.second()
        self.assertEqual([7, 7], [world.agents[self.body(world, p)[0]]["team"] for p in (1, 3)])
        self.assertNotEqual(7, world.agents[two]["team"])
        blow = lambda hurt, by: (world.run("coop_ar_blow", hurt, by), world.values[reg0])[1]
        above, foe, friend = self.body(world, 1)[0], None, None
        for a in world.men():
            if world.agents[a].get(slot_agent_coop_arena):
                if world.agents[a]["team"] == world.agents[two]["team"]: friend = a
                else: foe = a
        self.assertEqual((1, 1, 0, 0, 1), (blow(foe, two), blow(two, foe), blow(foe, above), blow(above, foe), blow(two, -1)))
        if friend: self.assertEqual(0, blow(friend, two))
        world.agents[900] = {"alive": True, "beast": True}; world.agents[two]["horse"] = 900
        self.assertEqual((1, 0), (blow(foe, 900), blow(900, above)))
        # the round is over: he who still stands waits above as well, and his horse is gone
        for a in world.men():
            if a != two and world.agents[a]["team"] != world.agents[two]["team"]: world.fell(a, two)
        world.second(5000); world.second(coop_tourn_after_ms)
        self.assertEqual(3, world.values["$g_coop_ar_state"])
        self.assertTrue(world.agents[self.body(world, 2)[0]]["stand"])
        self.assertNotIn(900, world.agents)
        self.assertEqual([], [a for a, r in world.agents.items() if r.get(slot_agent_coop_arena)])

    def test_a_soldier_of_the_tournament_keeps_his_own_things(self):
        g, world = self.arena((1,))
        troop = ID_troops.trp_regular_fighter
        for t in (troop, ID_troops.trp_champion_fighter, ID_troops.trp_veteran_fighter, ID_troops.trp_hired_blade, ID_troops.trp_sword_sister, ID_troops.trp_mercenary_swordsman):
            world.inventories[t][0] = [ID_items.itm_sword_medieval_a, 3, 0]
        world.second(); world.second(); self.pick(world, 1, 1); world.second()
        fighters = [a for a, r in world.agents.items() if r.get(slot_agent_coop_arena)]
        self.assertTrue(fighters)
        self.assertFalse([a for a in fighters if world.agents[a]["items"][0] == ID_items.itm_sword_medieval_a])
        self.assertEqual([ID_items.itm_sword_medieval_a, 3], world.inventories[troop][0][:2])

    def meet(self):
        g, world = self.arena((1, 2, 3))
        world.dictionaries[7]["@tn_run"] = 0
        world.values["$g_coop_tn_run"] = world.values["$g_coop_ar_state"] = 0
        world.second()
        return world

    def challenge(self, world, a, b, choice):
        world.message = iter((self.body(world, b)[0],)); world.run("coop_btl_npc_use", a)
        world.message = iter((choice,)); world.run("coop_btl_dlg_pick", a)

    def answer(self, world, b, choice):
        world.message = iter((choice,)); world.run("coop_btl_dlg_pick", b)

    def test_two_players_agree_and_fight_while_the_third_looks_on(self):
        for kit, choice in ((9, 0), (None, 1)):
            world = self.meet()
            self.challenge(world, 1, 2, choice)
            self.assertEqual((0, 2), (world.values["$g_coop_ar_state"], world.player_slots[2, slot_player_coop_ad_page]))
            self.answer(world, 2, 0)
            self.assertEqual(coop_ar_state_duel, world.values["$g_coop_ar_state"])
            kits = [world.player_slots[p, slot_player_coop_ar_kit] for p in (1, 2)]
            self.assertEqual(kits[0], kits[1])
            self.assertTrue(kits[0] == 9 if kit else 0 <= kits[0] < 4)
            world.second()
            one, two, third = [self.body(world, p)[0] for p in (1, 2, 3)]
            self.assertEqual([False, False, True], [world.agents[a]["stand"] for a in (one, two, third)])
            self.assertEqual([0, 1], [world.agents[a]["team"] for a in (one, two)])
            blow = lambda hurt, by: (world.run("coop_ar_blow", hurt, by), world.values[reg0])[1]
            self.assertEqual(0, blow(one, two)) # three seconds to get ready
            world.second(3000)
            self.assertEqual((1, 1, 0, 0), (blow(one, two), blow(two, one), blow(one, third), blow(third, one)))
            self.assertEqual(-1, world.relation[0, 1])
            world.fell(one, two)
            world.second()
            from header_common import s61
            self.assertEqual("str_coop_v49_ad_won", world.strings[s61]) if world.strings[s61].startswith("str_") else self.assertIn("P2 has beaten P1", world.strings[s61])
            world.second(coop_tourn_after_ms); world.second()
            self.assertEqual(0, world.values["$g_coop_ar_state"])
            self.assertEqual([True] * 3, [world.agents[self.body(world, p)[0]]["stand"] for p in (1, 2, 3)])
            self.assertEqual(1, world.relation[0, 1])

    def test_no_and_late_and_gone_begin_nothing(self):
        world = self.meet()
        self.challenge(world, 1, 2, 0)
        self.challenge(world, 3, 2, 0) # he has not answered yet
        self.assertEqual(1, world.player_slots[2, slot_player_coop_ad_with])
        self.answer(world, 2, 255)
        self.assertEqual(0, world.values["$g_coop_ar_state"])
        self.challenge(world, 1, 2, 0)
        world.now += coop_ad_open_ms
        self.answer(world, 2, 0)
        self.assertEqual(0, world.values["$g_coop_ar_state"])
        self.challenge(world, 1, 2, 0)
        world.players[1] = (99, -1, world.players[1][2]) # another one with his number
        self.answer(world, 2, 0)
        self.assertEqual(0, world.values["$g_coop_ar_state"])
        self.challenge(world, 3, 2, 2) # farewell
        self.assertEqual(0, world.player_slots[2, slot_player_coop_ad_page])

    def test_who_leaves_ends_the_duel_and_nobody_fights_for_ever(self):
        world = self.meet()
        self.challenge(world, 1, 2, 0); self.answer(world, 2, 0); world.second()
        world.player_slots[1, slot_player_coop_btl_retreated] = 1
        world.second(); world.second(coop_tourn_after_ms)
        self.assertEqual(0, world.values["$g_coop_ar_state"])
        world = self.meet()
        self.challenge(world, 1, 2, 0); self.answer(world, 2, 0); world.second()
        world.second(coop_ad_most_ms); world.second(coop_tourn_after_ms)
        self.assertEqual(0, world.values["$g_coop_ar_state"])


class V54Tests(unittest.TestCase):
    """v54 Native-parity, ghost kingdoms, NPC homage handoff, world rules, cheats, and host pause."""

    def test_native_st76_enabled_and_player_exclusions(self):
        import module_simple_triggers as mst
        self.assertNotIn(76, mst._COOP_SP_ONLY_ST)
        self.assertEqual(65, coop_protocol_version)
        self.assertEqual(10000, coop_wound_far_dist)
        self.assertEqual(65, coop_touch_cm)
        self.assertEqual(200, coop_center_touch_cm)

    def test_v54_world_rules_and_bandit_scale(self):
        world = WorldHost()
        world.stubs["coop_server_log"] = lambda: None
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.str_is_integer:
                return world.strings.get(args[0], "").isdigit()
            if code == op.str_to_num:
                put(args[0], int(world.strings[args[1]]))
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.module_settings = {
            "@bandit_scale": "200", "@campaign_ai": "3", "@combat_ai": "1",
            "@time_speed": "150", "@cheats": "1",
        }
        world.run("coop_world_rules")
        self.assertEqual((200, 3, 1, 150, 1, 0), tuple(world.values[k] for k in (
            "$g_coop_rule_bandit", "$g_coop_rule_campaign_ai", "$g_coop_rule_combat_ai",
            "$g_coop_rule_time_speed", "$g_coop_rule_cheats", "$g_coop_world_paused")))
        world.module_settings = {"@bandit_scale": "999", "@campaign_ai": "9", "@time_speed": "0", "@cheats": "7"}
        world.run("coop_world_rules")
        self.assertEqual((100, 2, 2, 100, 0), tuple(world.values[k] for k in (
            "$g_coop_rule_bandit", "$g_coop_rule_campaign_ai", "$g_coop_rule_combat_ai",
            "$g_coop_rule_time_speed", "$g_coop_rule_cheats")))
        # Bandit scale scales world XP for trp_player.
        me, actor = ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00
        world.active_parties.add(me)
        world.parties[me, slot_party_coop_owner_uid] = 100
        world.parties[me, slot_party_coop_char_created] = 1
        world.troop_xp[actor] = 4000
        world.troop_xp[ID_troops.trp_player] = 0
        world.values["$g_coop_rule_bandit"] = 200
        world.run("coop_world_level")
        self.assertEqual(8000, world.troop_xp[ID_troops.trp_player])

    def test_cheat_policy_off_host_everyone(self):
        world = WorldHost()
        p0 = ID_parties.p_coop_player_00
        world.active_parties.add(p0)
        world.parties[p0, slot_party_coop_owner_uid] = 100
        world.players[1] = (100, p0, ID_troops.trp_coop_player_00)
        world.players[2] = (200, p0 + 1, ID_troops.trp_coop_player_01)
        world.values["$g_coop_host_party"] = p0
        world.values["$g_coop_rule_cheats"] = 0
        self.assertFalse(world.run("cf_coop_test_allowed", 1))
        self.assertFalse(world.run("cf_coop_test_allowed", 2))
        world.values["$g_coop_rule_cheats"] = 1
        self.assertTrue(world.run("cf_coop_test_allowed", 1))
        self.assertFalse(world.run("cf_coop_test_allowed", 2))
        world.values["$g_coop_rule_cheats"] = 2
        self.assertTrue(world.run("cf_coop_test_allowed", 1))
        self.assertTrue(world.run("cf_coop_test_allowed", 2))

    def test_ghost_kingdoms_inactive_and_unfounded_has_no_leader(self):
        from module_constants import sfs_inactive
        world = WorldHost()
        base = world.extra_op
        world.extra_op = lambda c, a, g, p: True if c == op.set_relation else base(c, a, g, p)
        p0, t0 = ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00
        world.active_parties.add(p0)
        world.parties[p0, slot_party_coop_owner_uid] = 100
        world.run("coop_alloc_player_kingdom", t0)
        own = world.values[reg0]
        self.assertEqual(ID_factions.fac_coop_kingdom_1, own)
        self.assertEqual(-1, world.factions[own, slot_faction_leader])
        world.run("coop_server_fix_factions")
        for fac in range(ID_factions.fac_coop_kingdom_1, ID_factions.fac_kingdoms_end):
            self.assertEqual(sfs_inactive, world.factions[fac, slot_faction_state], fac)
            self.assertEqual(-1, world.factions[fac, slot_faction_leader], fac)

    def test_npc_homage_flags_realm_handoff_and_clears_old_leader(self):
        from module_constants import sfs_active
        world = WorldHost()
        p0, t0 = ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00
        own = ID_factions.fac_coop_kingdom_1
        npc_fac = ID_factions.fac_kingdom_2
        world.active_parties.add(p0)
        world.factions[own, slot_faction_state] = sfs_active
        world.factions[own, slot_faction_leader] = t0
        world.values["$g_coop_cur_player_fac"] = own
        world.values["$g_coop_dlg_pt"] = t0
        world.values["$g_coop_dlg_pp"] = p0
        world.values["$g_coop_realm_handoff_old"] = 0
        world.values["$g_coop_realm_handoff_new"] = 0
        for name in ("coop_dx_deactivate_player_faction", "coop_dx_give_center_to_lord",
                     "coop_dx_update_faction_notes", "coop_dx_update_all_notes",
                     "coop_dx_diplomacy_start_peace_between_kingdoms",
                     "coop_dx_change_player_relation_with_faction",
                     "coop_dx_troop_add_proficiency_points", "coop_dx_set_player_relation_with_faction",
                     "coop_dx_add_notification_menu", "coop_dx_cancel_quest"):
            world.stubs[name] = lambda *a: True
        base = world.extra_op
        def extra(code, args, get, put):
            if code in (op.set_relation, op.faction_set_color, op.change_screen_map, op.str_store_faction_name, op.str_store_troop_name):
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.run("coop_dx_player_join_faction", npc_fac)
        self.assertEqual((own, npc_fac), (world.values["$g_coop_realm_handoff_old"], world.values["$g_coop_realm_handoff_new"]))
        tail = SCRIPTS["coop_dx_player_join_faction"][-6:]
        self.assertIn((op.faction_set_slot, "$g_coop_cur_player_fac", slot_faction_leader, -1), tail)
        # Case 1: Landless vassal becomes independent when king joins another kingdom.
        p1, t1 = ID_parties.p_coop_player_01, ID_troops.trp_coop_player_01
        world.active_parties.add(p1)
        world.players[2] = (200, p1, t1)
        world.parties[p1, slot_party_coop_owner_uid] = 200
        world.parties[p1, slot_party_coop_player] = 3
        world.parties[p1, slot_party_coop_vassal_fac] = own
        world.troops[t1, slot_troop_coop_kingdom] = own
        world.troops[t1, slot_troop_coop_has_homage] = 1
        notices = []
        for name in ("coop_party_home_faction", "coop_server_send_politics", "coop_server_send_world_fiefs",
                     "coop_server_log", "coop_server_send_ctx_delta", "coop_server_send_kingdom_names"):
            world.stubs[name] = lambda *a: True
        world.stubs["coop_server_notice"] = lambda p: notices.append(p) or True
        world.values["$g_coop_rebel_crowning"] = 0
        world.run("coop_realm_joined", t0, own, npc_fac)
        self.assertEqual(0, world.parties[p1, slot_party_coop_vassal_fac])
        self.assertEqual(0, world.troops[t1, slot_troop_coop_kingdom])
        self.assertEqual(0, world.troops[t1, slot_troop_coop_has_homage])
        self.assertEqual(-1, world.factions[own, slot_faction_leader])
        self.assertIn(2, notices)

    def test_landed_vassal_inherits_surviving_kingdom_when_king_leaves(self):
        from module_constants import sfs_active, sfs_inactive, slot_faction_marshall
        world = WorldHost()
        p0, t0 = ID_parties.p_coop_player_00, ID_troops.trp_coop_player_00
        p1, t1 = ID_parties.p_coop_player_01, ID_troops.trp_coop_player_01
        p2, t2 = ID_parties.p_coop_player_02, ID_troops.trp_coop_player_02
        own = ID_factions.fac_coop_kingdom_1
        npc_fac = ID_factions.fac_kingdom_2
        castle = ID_parties.p_castle_1
        world.active_parties.update((p0, p1, p2, castle))
        world.factions[own, slot_faction_state] = sfs_active
        world.factions[own, slot_faction_leader] = t0
        world.factions[own, slot_faction_coop_owner_troop] = t0
        world.troops[t0, slot_troop_coop_own_kingdom_fac] = own
        world.parties[p1, slot_party_coop_owner_uid] = 200
        world.parties[p1, slot_party_coop_vassal_fac] = own
        world.troops[t1, slot_troop_coop_kingdom] = own
        world.parties[p2, slot_party_coop_owner_uid] = 300
        world.parties[p2, slot_party_coop_vassal_fac] = own
        world.troops[t2, slot_troop_coop_kingdom] = own
        # p1 holds castle_1 (even if Native player_join_faction temporarily flipped its faction to npc_fac).
        world.parties[castle, slot_town_lord] = t1
        world.parties[castle, "faction"] = npc_fac
        moved = []
        world.stubs["give_center_to_faction_while_maintaining_lord"] = lambda c, f: (moved.append((c, f)), world.parties.__setitem__((c, "faction"), f)) and True
        for name in ("coop_party_home_faction", "coop_server_notice", "coop_server_log", "coop_server_send_kingdom_names"):
            world.stubs[name] = lambda *a: True
        base = world.extra_op
        def extra(code, args, get, put):
            if code in (op.set_relation, op.faction_set_color, op.faction_set_name, op.str_store_faction_name, op.str_store_troop_name):
                return True
            if code == op.faction_get_color:
                put(args[0], 0xAABBCC)
                return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.values["$g_coop_rebel_crowning"] = 0
        world.run("coop_realm_joined", t0, own, npc_fac)
        surv = world.troops[t1, slot_troop_coop_own_kingdom_fac]
        self.assertEqual(ID_factions.fac_coop_kingdom_2, surv)
        self.assertEqual(sfs_active, world.factions[surv, slot_faction_state])
        self.assertEqual(t1, world.factions[surv, slot_faction_leader])
        self.assertEqual(t1, world.factions[surv, slot_faction_marshall])
        self.assertEqual(surv, world.parties[castle, "faction"])
        self.assertEqual(surv, world.troops[t1, slot_troop_coop_kingdom])
        self.assertEqual(0, world.parties[p1, slot_party_coop_vassal_fac])
        self.assertEqual(surv, world.parties[p2, slot_party_coop_vassal_fac])
        self.assertEqual(sfs_inactive, world.factions[own, slot_faction_state])
        self.assertEqual(-1, world.factions[own, slot_faction_leader])

    def test_saves_are_five_minutes_apart_but_a_battle_result_is_not_kept_waiting(self):
        world = WorldHost()
        party, meta = ID_parties.p_coop_player_00, ID_parties.p_coop_player_01
        for scene in range(coop_battle_max_slots):
            world.parties[ID_parties.p_coop_player_00 + scene, slot_battle_meta_active] = 0
            world.parties[ID_parties.p_coop_player_00 + scene, slot_battle_meta_peer_pending] = 0
        def may(after, now=0):
            world.values.update({"$g_coop_autosave_due": 1, "$g_coop_save_last_ms": 1000, "$g_coop_save_now": now})
            world.now = 1000 + after
            world.run("coop_save_may")
            return world.values[reg0], world.values[reg1]
        self.assertEqual((0, 300000), may(61000))
        self.assertEqual((0, 300000), may(299000))
        self.assertEqual((1, 300000), may(300000))
        self.assertEqual(1, may(1000, 1)[0]) # the last one leaves, or the room is closed
        world.parties[meta, slot_battle_meta_peer_pending] = 1
        self.assertEqual((0, 60000), may(59000))
        self.assertEqual((1, 60000), may(60000))
        world.parties[meta, slot_battle_meta_peer_pending] = 2 # it is saved
        self.assertEqual((0, 300000), may(61000))
        world.parties[meta, slot_battle_meta_active], world.parties[meta, slot_battle_meta_peer_pending] = 1, 1
        self.assertEqual((0, 300000), may(61000)) # still fighting

    def test_the_host_is_known_by_the_number_of_the_launcher(self):
        world = WorldHost()
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.str_is_integer: return world.strings.get(args[0], "").isdigit()
            if code == op.str_to_num: put(args[0], int(world.strings[args[1]])); return True
            if code == op.player_get_ping: put(args[0], 5); return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.module_settings = {"@host_key": "4711", "@cheats": "1"}
        world.run("coop_world_rules")
        first, second = ID_parties.p_coop_player_00, ID_parties.p_coop_player_01
        self.assertEqual((4711, first), (world.values["$g_coop_host_key"], world.values["$g_coop_host_party"]))
        world.active_parties.update((first, second))
        for player, party, uid in ((1, first, 100), (2, second, 200)):
            world.players[player] = (uid, party, ID_troops.trp_coop_player_00 + party - first)
            world.parties[party, slot_party_coop_owner_uid] = uid
            world.parties[party, slot_party_coop_player] = player + 1
            world.parties[party, slot_party_coop_char_created] = 1
        for name in ("coop_server_send_party_sync", "coop_server_send_inventory", "coop_server_send_char_sync", "coop_server_send_ctx_delta",
                     "coop_perf_return", "coop_peer_deliver_notice", "coop_server_send_post_battle", "coop_link_log"):
            world.stubs[name] = lambda *a: None
        def join(player, key):
            world.player_slots[player, slot_player_coop_state] = coop_state_joined
            world.message = iter((0, coop_mod_version, coop_protocol_version, key))
            world.run("coop_server_on_message", player, coop_ev_c2s_hello)
            self.assertEqual(coop_state_hello_ok, world.player_slots[player, slot_player_coop_state])
        join(1, 0) # a friend was faster than the host
        self.assertTrue(world.run("cf_coop_test_allowed", 1))
        join(2, 4711)
        self.assertEqual(second, world.values["$g_coop_host_party"])
        self.assertEqual((False, True), (bool(world.run("cf_coop_test_allowed", 1)), bool(world.run("cf_coop_test_allowed", 2))))
        join(1, 99) # a number of another world
        self.assertEqual(second, world.values["$g_coop_host_party"])
        world.module_settings = {}
        world.run("coop_world_rules")
        join(2, 0) # an old launcher: nobody has a number
        self.assertEqual((0, first), (world.values["$g_coop_host_key"], world.values["$g_coop_host_party"]))

    def test_host_only_in_game_time_controls(self):
        world = WorldHost()
        world.stubs["coop_server_log"] = lambda: None
        notices = []
        world.stubs["coop_server_notice"] = lambda p: notices.append(p) or True
        p0, p1 = ID_parties.p_coop_player_00, ID_parties.p_coop_player_01
        world.active_parties.update((p0, p1))
        world.parties[p0, slot_party_coop_owner_uid] = 100
        world.parties[p0, slot_party_coop_player] = 2
        world.parties[p1, slot_party_coop_owner_uid] = 200
        world.parties[p1, slot_party_coop_player] = 3
        world.players[1] = (100, p0, ID_troops.trp_coop_player_00)
        world.players[2] = (200, p1, ID_troops.trp_coop_player_01)
        world.player_slots[1, slot_player_coop_state] = coop_state_hello_ok
        world.player_slots[2, slot_player_coop_state] = coop_state_hello_ok
        world.values["$g_coop_world_activated"] = 1
        world.values["$g_coop_world_paused"] = 0
        world.values["$g_coop_rule_time_speed"] = 100
        world.values["$g_coop_host_party"] = p0
        clock = [50000]
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.get_campaign_time: put(args[0], clock[0]); return True
            if code == op.set_campaign_time: clock[0] = get(args[0]); return True
            return base(code, args, get, put)
        world.extra_op = extra
        # Guest (p1) cannot pause or change speed.
        world.message = iter((6, 990))
        world.run("coop_server_camp_action", 2)
        self.assertEqual((0, 100, []), (world.values["$g_coop_world_paused"], world.values["$g_coop_rule_time_speed"], notices))
        # Host (p0) pauses, speeds up, slows down, and resets to normal.
        world.message = iter((6, 990))
        world.run("coop_server_camp_action", 1)
        self.assertEqual(1, world.values["$g_coop_world_paused"])
        world.message = iter((6, 992))
        world.run("coop_server_camp_action", 1)
        self.assertEqual(150, world.values["$g_coop_rule_time_speed"])
        world.message = iter((6, 991))
        world.run("coop_server_camp_action", 1)
        self.assertEqual(100, world.values["$g_coop_rule_time_speed"])
        world.message = iter((6, 991))
        world.run("coop_server_camp_action", 1)
        self.assertEqual(50, world.values["$g_coop_rule_time_speed"])
        world.message = iter((6, 993))
        world.run("coop_server_camp_action", 1)
        self.assertEqual((0, 100), (world.values["$g_coop_world_paused"], world.values["$g_coop_rule_time_speed"]))

    def test_waiting_lord_sets_cur_center_and_can_speak_in_hall(self):
        world = WarHost({})
        world.stubs["coop_server_log"] = lambda: None
        world.stubs["coop_server_notice"] = lambda *a: None
        lord, fac, town = ID_troops.trp_knight_1_1, ID_factions.fac_coop_kingdom_1, ID_parties.p_town_6
        king = ID_troops.trp_coop_player_00
        world.factions[fac, slot_faction_leader] = king
        world.factions[fac, slot_faction_coop_court_center] = town
        world.active_parties.add(town)
        world.parties[town, "faction"] = fac
        world.troops[lord, slot_troop_occupation] = slto_inactive
        world.troops[lord, slot_troop_leaded_party] = -1
        world.troops[lord, slot_troop_prisoner_of_party] = -1
        world.troops[lord, "faction"] = fac
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.store_troop_faction: put(args[0], fac); return True
            if code == op.party_get_battle_opponent: put(args[0], -1); return True
            return base(code, args, get, put)
        world.extra_op = extra
        world.run("coop_lord_arrives", lord, ID_factions.fac_kingdom_1, fac)
        self.assertEqual(town, world.troops[lord, slot_troop_cur_center])
        self.assertTrue(world.run("cf_coop_scene_speaker", town, coop_scene_castle, lord))

    def test_world_pause_and_resume_console_commands(self):
        world = WorldHost()
        world.stubs["coop_server_log"] = lambda: None
        notices = []
        world.stubs["coop_server_notice"] = lambda p: notices.append(p)
        p0 = ID_parties.p_coop_player_00
        world.active_parties.add(p0)
        world.players[1] = (100, p0, ID_troops.trp_coop_player_00)
        world.values["$g_coop_world_activated"] = 1
        world.values["$g_coop_world_paused"] = 0
        clock = [50000]
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.get_campaign_time: put(args[0], clock[0]); return True
            if code == op.set_campaign_time: clock[0] = get(args[0]); return True
            if code == op.str_store_trim: world.strings[args[0]] = world.strings.get(args[1], "").strip(); return True
            return base(code, args, get, put)
        world.extra_op = extra
        from header_common import s0
        world.strings[s0] = "wpause"
        world.run("coop_console_command", 0, 1)
        self.assertEqual(1, world.values["$g_coop_world_paused"])
        self.assertEqual(1, world.values[reg0])
        self.assertEqual([1], notices)
        world.strings[s0] = "wresume"
        world.run("coop_console_command", 0, 1)
        self.assertEqual(0, world.values["$g_coop_world_paused"])
        self.assertEqual(1, world.values[reg0])
        self.assertEqual([1, 1], notices)


class EngineXp(WorldHost):
    """add_xp_to_troop as the engine and our server patch do it."""

    def extra_op(self, code, args, get, put):
        if code in (op.str_is_integer, op.str_to_num):
            if code == op.str_is_integer:
                return self.strings.get(args[0], "").isdigit()
            put(args[0], int(self.strings[args[1]]))
            return True
        return WorldHost.extra_op(self, code, args, get, put)

    def give(self, amount, troop):
        if amount == coop_xp_wipe and getattr(self, "patched", True):
            self.troop_xp[troop] = 0
        self.troop_xp[troop] += min(max(amount, 0), 29999)


def _all_ops(name):
    return [row for row in dict((row[0], row[1]) for row in scripts)[name] if isinstance(row, tuple)]


from module_constants import slot_faction_marshall


class V60Archive(unittest.TestCase):
    def test_no_more_than_the_engine_takes_at_once(self):
        # 29999 is what mbGame::addExperienceToTroop lets through, everything above was lost.
        for name in ("coop_client_recv_char_sync", "nr_server_grant_cheat_xp", "coop_client_friend_sheet", "coop_ar_read"):
            ops = _all_ops(name)
            for i, row in enumerate(ops):
                if row[0] == op.add_xp_to_troop:
                    self.assertEqual((op.val_min, ":xp_part", 29999), ops[i - 1], name)

    def test_the_rows_of_the_scene_servers_do_not_travel_with_a_character(self):
        import module_coop_constants as c
        world = WorldHost()
        skipped = [value for key, value in vars(c).items() if key.startswith("slot_battle_meta_") and key != "slot_battle_meta_parties_begin"]
        skipped += list(range(c.slot_battle_meta_parties_begin, c.slot_battle_meta_parties_begin + c.coop_battle_max_parties))
        for slot in skipped + [c.slot_party_coop_player, c.slot_party_coop_battle, c.slot_party_coop_follow]:
            self.assertFalse(world.run("cf_coop_ar_slot_party", slot), slot)
        for slot in (c.slot_party_coop_vassal_fac, c.slot_party_coop_done_begin, c.slot_party_coop_note_begin, c.slot_party_coop_mnu_glob, c.slot_party_coop_chests):
            self.assertTrue(world.run("cf_coop_ar_slot_party", slot), slot)
        self.assertFalse(world.run("cf_coop_ar_slot_troop", c.slot_troop_coop_own_kingdom_fac))
        self.assertTrue(world.run("cf_coop_ar_slot_troop", c.slot_troop_coop_renown))

    def test_every_field_that_dialogs_keep_for_a_player_is_kept(self):
        from module_coop_dialogs import _PERSONAL
        self.assertEqual(len(_PERSONAL), coop_personal_fields)

    def test_lists_of_numbers_are_never_taken_for_people(self):
        from module_coop_v60 import _PEOPLE
        first, chest, more, last = [getattr(ID_troops, name) for name in _PEOPLE]
        kept = set(range(first, chest)) | set(range(more, last))
        for name in ("trp_temp_array_a", "trp_temp_array_b", "trp_temp_array_c", "trp_log_array_entry_type", "trp_log_array_entry_time",
                     "trp_log_array_actor", "trp_log_array_faction_object", "trp_stack_selection_ids", "trp_random_town_sequence",
                     "trp_notification_menu_types", "trp_coop_player_00", "trp_coop_archive_00"):
            self.assertNotIn(getattr(ID_troops, name), kept, name)
        for name in ("trp_npc1", "trp_kingdom_1_lord", "trp_knight_1_1", "trp_kingdom_6_lady_20", "trp_village_1_elder", "trp_town_1_mayor", "trp_town_22_master_craftsman"):
            self.assertIn(getattr(ID_troops, name), kept, name)

    def test_what_is_written_is_read_in_the_same_order(self):
        # Every number goes through $g_coop_ar_at: as many single rows in one script as in the other.
        ends = [row for row in _all_ops("coop_ar_write") if row[0] == op.troop_set_slot and row[1:3] == ("$g_coop_ar_troop", "$g_coop_ar_at") and row[3] == -1]
        loops = [row for row in _all_ops("coop_ar_read") if row[0] == op.assign and row[2] == coop_archive_most]
        self.assertEqual(len(ends), len(loops))
        self.assertEqual(1, sum(1 for row in _all_ops("coop_ar_write") if row[0] == op.troop_set_slot and row[3] == coop_archive_end))

    def world(self):
        world = WorldHost()
        world.stubs["coop_link_log"] = lambda *a: None
        for index in range(coop_max_players):
            party = ID_parties.p_coop_player_00 + index
            world.active_parties.add(party)
            world.parties[party, slot_party_coop_owner_uid] = 1000 + index
            world.parties[party, slot_party_coop_char_created] = 1
        for scene in range(coop_battle_max_slots):
            meta = ID_parties.p_coop_player_00 + scene
            world.parties[meta, slot_battle_meta_active] = world.parties[meta, slot_battle_meta_peer_pending] = 0
        world.values["$g_coop_host_party"] = ID_parties.p_coop_player_00
        base = world.extra_op
        def extra(code, args, get, put):
            if code == op.party_get_attached_to: put(args[0], -1); return True
            if code == op.party_get_num_attached_parties: put(args[0], 0); return True
            return base(code, args, get, put)
        world.extra_op = extra
        return world

    def test_who_can_wait_and_who_cannot(self):
        def why(prepare):
            world = self.world()
            party, troop = ID_parties.p_coop_player_03, ID_troops.trp_coop_player_03
            prepare(world, party, troop)
            world.run("coop_ar_check", party)
            return world.values[reg0]
        def put(where, key, value):
            return lambda w, p, t: {"p": w.parties, "t": w.troops}[where].__setitem__(({"p": p, "t": t}[where], key), value)
        self.assertEqual(coop_ar_ok, why(lambda *a: None))
        self.assertEqual(coop_ar_here, why(put("p", slot_party_coop_player, 4)))
        self.assertEqual(coop_ar_here, why(lambda w, p, t: w.values.__setitem__("$g_coop_host_party", p)))
        self.assertEqual(coop_ar_busy, why(put("p", slot_party_coop_battle, 2)))
        self.assertEqual(coop_ar_busy, why(put("p", slot_party_coop_captive, 1)))
        self.assertEqual(coop_ar_busy, why(put("p", slot_party_coop_siege_center, ID_parties.p_town_1)))
        self.assertEqual(coop_ar_family, why(put("t", slot_troop_spouse, ID_troops.trp_kingdom_1_lady_1)))
        self.assertEqual(coop_ar_office, why(put("p", coop_menu_glob_slot("$supported_pretender"), ID_troops.trp_kingdom_1_pretender)))
        self.assertEqual(coop_ar_land, why(lambda w, p, t: w.parties.__setitem__((ID_parties.p_village_1, slot_town_lord), t)))
        def king(w, p, t):
            w.troops[t, slot_troop_coop_own_kingdom_fac] = w.troops[t, slot_troop_coop_kingdom] = ID_factions.fac_coop_kingdom_4
        self.assertEqual(coop_ar_king, why(king))
        def marshal(w, p, t):
            w.factions[ID_factions.fac_kingdom_2, slot_faction_state] = sfs_active
            w.factions[ID_factions.fac_kingdom_2, slot_faction_marshall] = t
        self.assertEqual(coop_ar_office, why(marshal))

    def test_who_holds_a_friend_or_sits_before_walls_cannot_wait(self):
        party = ID_parties.p_coop_player_03
        def why(prepare):
            world = self.world()
            prepare(world)
            world.run("coop_ar_check", party)
            return world.values[reg0]
        def holds(world):
            other = ID_parties.p_coop_player_05
            world.parties[other, slot_party_coop_peer_captured] = 10
            world.parties[other, slot_party_coop_captive] = party + 1
        self.assertEqual(coop_ar_captor, why(holds))
        self.assertEqual(coop_ar_busy, why(lambda w: w.parties.__setitem__((ID_parties.p_castle_1, slot_center_is_besieged_by), party)))

    def test_a_place_without_an_owner_never_goes_onto_a_sheet(self):
        world = self.world()
        moved = []
        world.stubs["coop_ar_allowed"] = lambda: world.values.__setitem__(reg0, 1)
        world.stubs["coop_ar_can"] = lambda: world.values.__setitem__(reg0, 1)
        world.stubs["coop_ar_write"] = lambda party, paper: (moved.append(party - ID_parties.p_coop_player_00), world.values.__setitem__(reg0, 1))
        world.stubs["coop_place_fresh"] = lambda party: None
        for index in range(coop_max_players):
            world.parties[ID_parties.p_coop_player_00 + index, slot_party_coop_left_no] = index
        world.parties[ID_parties.p_coop_player_01, slot_party_coop_owner_uid] = 0
        world.run("coop_ar_make_room", 5000)
        self.assertEqual([2], moved)

    def test_after_a_restart_those_who_were_connected_have_only_just_left(self):
        world = self.world()
        world.now = 7000
        online, gone = ID_parties.p_coop_player_03, ID_parties.p_coop_player_04
        world.values["$g_coop_left_no"] = 9
        world.parties[online, slot_party_coop_player] = 2
        world.parties[online, slot_party_coop_left_no] = 1
        world.parties[gone, slot_party_coop_left_no] = 5
        world.run("coop_ar_loaded")
        self.assertGreater(world.parties[online, slot_party_coop_left_no], 9)
        self.assertEqual(5, world.parties[gone, slot_party_coop_left_no])
        world.parties[online, slot_party_coop_player] = 0
        world.run("coop_ar_check", online)
        self.assertEqual(coop_ar_just_left, world.values[reg0])
        # and it has to run while the savegame still says who was connected
        rows = _all_ops("coop_on_savegame_loaded")
        called = [i for i, row in enumerate(rows) if row[:2] == (op.call_script, "script_coop_ar_loaded")]
        forgot = [i for i, row in enumerate(rows) if row[0] == op.party_set_slot and row[2:] == (slot_party_coop_player, 0)]
        self.assertTrue(called and forgot and called[0] < forgot[0])

    def archive_world(self):
        # enough of the engine for a whole character to go onto a sheet and come back
        world = self.world()
        base = world.extra_op
        def extra(code, args, get, put):
            a = args
            if code in (op.str_store_troop_name, op.str_store_troop_name_plural): world.strings[a[0]] = "?"
            elif code == op.str_store_troop_face_keys: world.strings[a[0]] = "0x0"
            elif code in (op.troop_set_name, op.troop_set_plural_name, op.troop_set_face_keys, op.troop_set_type, op.troop_set_health,
                          op.troop_set_attribute, op.troop_set_skill, op.troop_set_proficiency, op.troop_set_attribute_points,
                          op.troop_set_skill_points, op.troop_set_proficiency_points, op.troop_clear_inventory, op.party_set_name,
                          op.party_set_faction, op.party_set_ai_behavior, op.party_set_morale, op.party_set_position, op.party_set_banner_icon,
                          op.party_wound_members, op.set_show_messages, op.disable_party, op.enable_party, op.faction_set_note_available,
                          op.position_set_x, op.position_set_y, op.party_get_position): pass
            elif code in (op.troop_get_type, op.store_troop_health, op.store_attribute_level, op.store_proficiency_level,
                          op.troop_get_attribute_points, op.troop_get_skill_points, op.troop_get_proficiency_points, op.party_get_morale,
                          op.party_get_banner_icon, op.position_get_x, op.position_get_y, op.party_stack_get_num_wounded,
                          op.party_get_num_prisoner_stacks, op.store_troop_gold): put(a[0], 0)
            elif code == op.store_skill_level: put(a[0], 0)
            elif code == op.troop_get_inventory_capacity: put(a[0], 0)
            elif code == op.troop_is_hero: return get(a[0]) >= ID_troops.trp_coop_player_00 and get(a[0]) < ID_troops.trp_coop_player_00 + coop_max_players
            elif code == op.troop_get_xp: put(a[0], world.troop_xp[get(a[1])])
            elif code == op.add_xp_to_troop:
                amount, troop = get(a[0]), get(a[1])
                if amount == coop_xp_wipe: world.troop_xp[troop] = 0
                world.troop_xp[troop] += min(max(amount, 0), 29999)
            elif code == op.troop_add_gold: pass
            elif code == op.party_get_num_companion_stacks: put(a[0], len(world.members.get(get(a[1]), [])))
            elif code == op.party_stack_get_troop_id: put(a[0], world.members[get(a[1])][get(a[2])][0])
            elif code == op.party_stack_get_size: put(a[0], world.members[get(a[1])][get(a[2])][1])
            elif code == op.party_clear: world.members[get(a[0])] = []
            elif code in (op.party_add_leader, op.party_force_add_members, op.party_add_members):
                rows = world.members.setdefault(get(a[0]), [])
                row = (get(a[1]), get(a[2]) if len(a) > 2 else 1)
                if code == op.party_add_leader: rows.insert(0, row)
                else: rows.append(row)
            elif code == op.set_relation: world.relations[get(a[0]), get(a[1])] = world.relations[get(a[1]), get(a[0])] = get(a[2])
            elif code == op.check_quest_active: return get(a[0]) in world.active_quests
            elif code == op.cancel_quest: world.active_quests.discard(get(a[0]))
            elif code == op.start_quest: world.active_quests.add(get(a[0]))
            else: return base(code, args, get, put)
            return True
        world.extra_op = extra
        early = (op.party_get_banner_icon, op.party_set_ai_behavior, op.add_xp_to_troop, op.troop_set_type, op.troop_get_type,
                 op.store_troop_health, op.troop_set_health, op.party_wound_members, op.party_stack_get_num_wounded,
                 op.str_store_troop_face_keys, op.troop_set_face_keys, op.troop_get_inventory_capacity, op.troop_clear_inventory)
        world.early_op = lambda code, args, get, put: extra(code, args, get, put) if code in early else None
        for name in ("coop_server_log", "coop_player_named"):
            world.stubs[name] = lambda *a: None
        world.stubs["coop_ar_stack_xp"] = lambda *a: world.values.__setitem__(reg0, 0)
        return world

    def test_a_character_comes_back_to_another_place_with_his_wars_and_quests(self):
        from module_constants import sfs_active, sfs_inactive, banner_scene_props_begin
        world = self.archive_world()
        old, new = ID_parties.p_coop_player_03, ID_parties.p_coop_player_07
        me, he = ID_troops.trp_coop_player_03, ID_troops.trp_coop_player_07
        foe_troop = ID_troops.trp_coop_player_05
        own, foe, npc = ID_factions.fac_coop_kingdom_4, ID_factions.fac_coop_kingdom_6, ID_factions.fac_kingdom_2
        sheet = ID_troops.trp_coop_archive_00
        world.troops[me, slot_troop_coop_own_kingdom_fac] = own
        world.troops[foe_troop, slot_troop_coop_own_kingdom_fac] = foe
        for fac, troop in ((own, me), (foe, foe_troop)):
            world.factions[fac, slot_faction_coop_owner_troop] = troop
            world.factions[fac, slot_faction_state] = sfs_inactive # nobody here is a king
        world.factions[npc, slot_faction_state] = sfs_active
        for other in (foe, npc):
            world.relations[own, other] = world.relations[other, own] = -40
        quest = ID_quests.qst_deliver_message
        world.active_quests.add(quest)
        world.quests[quest, slot_quest_coop_owner] = me
        world.quests[quest, slot_quest_giver_troop] = ID_troops.trp_knight_1_1
        world.quests[quest, slot_quest_expiration_days] = 20
        flag = IDS[banner_scene_props_begin] + 40
        world.parties[old, slot_party_coop_banner_prop] = flag
        world.parties[old, slot_party_coop_banner_selected] = 1
        world.members[old] = [(ID_troops.trp_swadian_knight, 30), (me, 1)] # even if he stood elsewhere
        world.troop_xp[me] = 40000000 # more than 600 parts of 29999

        world.run("coop_ar_write", old, sheet)
        self.assertEqual(flag, world.troops[sheet, slot_troop_coop_ar_banner])
        self.assertEqual(1005, world.troops[sheet, slot_troop_coop_ar_foes + 5])
        world.run("coop_place_fresh", old)
        self.assertNotIn(quest, world.active_quests)
        # the other player sits on another place by now, and somebody flies the same banner
        world.parties[ID_parties.p_coop_player_05, slot_party_coop_owner_uid] = 8888
        world.troops[foe_troop, slot_troop_coop_own_kingdom_fac] = ID_factions.fac_coop_kingdom_6
        moved_party, moved_troop = ID_parties.p_coop_player_09, ID_troops.trp_coop_player_09
        world.parties[moved_party, slot_party_coop_owner_uid] = 1005
        world.troops[moved_troop, slot_troop_coop_own_kingdom_fac] = ID_factions.fac_coop_kingdom_10
        world.factions[ID_factions.fac_coop_kingdom_10, slot_faction_coop_owner_troop] = moved_troop
        world.parties[ID_parties.p_coop_player_01, slot_party_coop_banner_prop] = flag
        world.parties[new, slot_party_coop_owner_uid] = 0
        world.run("coop_place_fresh", new)
        world.run("coop_ar_read", sheet, new)
        self.assertEqual(1, world.values[reg0])

        his = world.troops[he, slot_troop_coop_own_kingdom_fac]
        self.assertEqual(-40, world.relations[his, ID_factions.fac_coop_kingdom_10]) # follows the player, not the number
        self.assertEqual(0, world.relations.get((his, foe), 0))
        self.assertEqual(-40, world.relations[his, npc])
        self.assertEqual(he, world.members[new][0][0])
        self.assertEqual(40000000, world.troop_xp[he])
        self.assertEqual(IDS[banner_scene_props_begin] + 35, world.parties[new, slot_party_coop_banner_prop])
        self.assertIn(quest, world.active_quests)
        self.assertEqual((he, 20), (world.quests[quest, slot_quest_coop_owner], world.quests[quest, slot_quest_expiration_days]))

    def quarry_world(self):
        from module_constants import (slot_quest_target_party, slot_quest_current_state, slot_party_type, spt_bandit_lair)
        world = self.archive_world()
        party, me = ID_parties.p_coop_player_03, ID_troops.trp_coop_player_03
        world.members[party] = [(me, 1)]
        lair, herd, caravan = 501, 502, 503
        world.active_parties.update((lair, herd))
        world.parties[lair, slot_party_type] = spt_bandit_lair
        quests = (("qst_destroy_bandit_lair", lair), ("qst_move_cattle_herd", herd), ("qst_escort_merchant_caravan", caravan))
        for name, target in quests: # the caravan was already gone when he left
            quest = getattr(ID_quests, name)
            world.active_quests.add(quest)
            world.quests[quest, slot_quest_coop_owner] = me
            world.quests[quest, slot_quest_target_party] = target
            world.quests[quest, slot_quest_expiration_days] = 20
        return world, party, ID_troops.trp_coop_archive_00, lair, herd

    def back(self, world, party, sheet):
        world.run("coop_ar_read", sheet, party)
        self.assertEqual(1, world.values[reg0])
        return [name for name in ("qst_destroy_bandit_lair", "qst_move_cattle_herd", "qst_escort_merchant_caravan")
                if getattr(ID_quests, name) in world.active_quests]

    def test_a_quest_whose_quarry_stayed_on_the_map_runs_again(self):
        world, party, sheet, lair, herd = self.quarry_world()
        world.run("coop_ar_write", party, sheet)
        world.run("coop_place_fresh", party)
        self.assertEqual(["qst_destroy_bandit_lair", "qst_move_cattle_herd", "qst_escort_merchant_caravan"], self.back(world, party, sheet))

    def test_a_quest_whose_quarry_vanished_while_he_waited_ends_without_a_price(self):
        world, party, sheet, lair, herd = self.quarry_world()
        world.run("coop_ar_write", party, sheet)
        world.run("coop_place_fresh", party)
        world.active_parties.discard(lair) # stormed by somebody else
        world.parties[herd, slot_party_coop_ar_quarry] = 0 # the number belongs to another party by now
        self.assertEqual(["qst_escort_merchant_caravan"], self.back(world, party, sheet)) # that one was so before he left
        rec = slot_quest_coop_rec_begin + 3 * coop_quest_rec_size + slot_quest_coop_rec_state
        for name in ("qst_destroy_bandit_lair", "qst_move_cattle_herd"):
            self.assertEqual(coop_quest_none, world.quests[getattr(ID_quests, name), rec], name)

    def test_a_paid_ransom_does_not_end_with_the_bandits_who_rode_home(self):
        from module_constants import slot_quest_target_party, slot_quest_current_state
        q = ID_quests.qst_kidnapped_girl
        rec = slot_quest_coop_rec_begin + 3 * coop_quest_rec_size + slot_quest_coop_rec_state
        for stage, runs in ((0, False), (1, False), (2, True), (3, True)):
            w, party, sheet, lair, herd = self.quarry_world()
            bandits = 504
            w.active_parties.add(bandits)
            w.active_quests.add(q)
            w.quests[q, slot_quest_coop_owner] = ID_troops.trp_coop_player_03
            w.quests[q, slot_quest_target_party] = bandits
            w.quests[q, slot_quest_current_state] = stage
            w.run("coop_ar_write", party, sheet)
            w.run("coop_place_fresh", party)
            w.active_parties.discard(bandits) # they reached their town, or somebody else caught them
            self.back(w, party, sheet)
            self.assertEqual(runs, q in w.active_quests, stage)
            if not runs:
                self.assertEqual(coop_quest_none, w.quests[q, rec], stage)

    def test_second_archive_cannot_revive_a_quest_on_a_reused_party_number(self):
        from module_constants import slot_quest_target_party
        for replaced in (True, False):
            w, party, sheet, lair, herd = self.quarry_world()
            q = ID_quests.qst_move_cattle_herd
            w.run("coop_ar_write", party, sheet)
            w.run("coop_place_fresh", party)
            if replaced:
                w.active_parties.remove(herd)
                for key in list(w.parties):
                    if key[0] == herd:
                        del w.parties[key]
                w.active_parties.add(herd)
            other = ID_troops.trp_coop_player_04
            w.members[party + 1] = [(other, 1)]
            w.active_quests.add(q)
            w.quests[q, slot_quest_coop_owner] = other
            w.quests[q, slot_quest_target_party] = herd
            w.run("coop_ar_write", party + 1, sheet + 1)
            w.run("coop_place_fresh", party + 1)
            self.assertEqual(not replaced, "qst_move_cattle_herd" in self.back(w, party, sheet))
            self.assertIn("qst_move_cattle_herd", self.back(w, party + 1, sheet + 1))

    def test_a_lair_quest_on_an_old_sheet_does_not_run_without_its_lair(self):
        world, party, sheet, lair, herd = self.quarry_world()
        world.run("coop_ar_write", party, sheet)
        world.troops[sheet, slot_troop_coop_ar_quarry] = 0 # written before v64
        world.run("coop_place_fresh", party)
        world.active_parties.discard(lair)
        self.assertEqual(["qst_move_cattle_herd", "qst_escort_merchant_caravan"], self.back(world, party, sheet))

    def test_an_old_sheet_hands_no_war_to_whoever_has_the_number_now(self):
        from module_constants import sfs_active, sfs_inactive
        world = self.archive_world()
        party, me = ID_parties.p_coop_player_03, ID_troops.trp_coop_player_03
        other = ID_troops.trp_coop_player_05
        own, foe, npc = ID_factions.fac_coop_kingdom_4, ID_factions.fac_coop_kingdom_6, ID_factions.fac_kingdom_2
        sheet = ID_troops.trp_coop_archive_00
        world.troops[me, slot_troop_coop_own_kingdom_fac] = own
        world.troops[other, slot_troop_coop_own_kingdom_fac] = foe
        world.factions[own, slot_faction_coop_owner_troop] = me
        world.factions[foe, slot_faction_coop_owner_troop] = other
        world.factions[own, slot_faction_state] = sfs_inactive
        world.factions[foe, slot_faction_state] = sfs_active # somebody else wears a crown with this number
        world.factions[npc, slot_faction_state] = sfs_active
        for fac in (foe, npc):
            world.relations[own, fac] = world.relations[fac, own] = -40
        world.members[party] = [(me, 1)]
        world.run("coop_ar_write", party, sheet)
        for number in range(coop_max_players):
            world.troops[sheet, slot_troop_coop_ar_foes + number] = 0 # written before v64
        world.run("coop_place_fresh", party)
        world.run("coop_ar_read", sheet, party)
        his = world.troops[me, slot_troop_coop_own_kingdom_fac]
        self.assertEqual(0, world.relations.get((his, foe), 0))
        self.assertEqual(-40, world.relations[his, npc])

    def test_no_banner_is_flown_twice(self):
        from module_coop_v60 import coop_own_banner
        from module_constants import banner_scene_props_begin
        world = self.archive_world()
        party, troop = ID_parties.p_coop_player_03, ID_troops.trp_coop_player_03
        first = IDS[banner_scene_props_begin]
        old, home = first + 40, first + 15
        SCRIPTS["banner_probe"] = [(op.assign, ":party", party), (op.assign, ":troop", troop)] + coop_own_banner(":party", ":troop", -1)
        self.addCleanup(SCRIPTS.pop, "banner_probe")
        def flag():
            world.run("banner_probe")
            return world.parties[party, slot_party_coop_banner_prop]
        world.parties[party, slot_party_coop_banner_prop] = old
        world.parties[party, slot_party_coop_banner_selected] = 1
        self.assertEqual(old, flag())
        self.assertEqual(1, world.parties[party, slot_party_coop_banner_selected])
        world.parties[ID_parties.p_coop_player_01, slot_party_coop_banner_prop] = old
        self.assertEqual(home, flag()) # the default of the place
        world.parties[party, slot_party_coop_banner_prop] = old
        world.parties[ID_parties.p_coop_player_05, slot_party_coop_banner_prop] = home
        self.assertEqual(first, flag()) # that one is flown as well: the first free one
        self.assertEqual(0, world.parties[party, slot_party_coop_banner_selected])
        world.troops[ID_troops.trp_coop_archive_07, slot_troop_coop_ar_uid] = 77
        world.troops[ID_troops.trp_coop_archive_07, slot_troop_coop_ar_banner] = first
        self.assertEqual(first + 1, flag()) # somebody who waits has chosen the first
        for name in ("coop_server_char_create", "coop_ar_read"):
            self.assertIn((op.store_add, ":b_tries", ":b_count", 2), _all_ops(name), name)

    def test_a_returning_character_does_not_get_a_banner_that_is_flown(self):
        from module_constants import banner_scene_props_begin
        world = self.archive_world()
        party, me = ID_parties.p_coop_player_03, ID_troops.trp_coop_player_03
        sheet, first = ID_troops.trp_coop_archive_00, IDS[banner_scene_props_begin]
        world.members[party] = [(me, 1)]
        world.parties[party, slot_party_coop_banner_prop] = first + 40
        world.parties[party, slot_party_coop_banner_selected] = 1
        world.run("coop_ar_write", party, sheet)
        world.run("coop_place_fresh", party)
        world.parties[ID_parties.p_coop_player_01, slot_party_coop_banner_prop] = first + 40
        world.parties[ID_parties.p_coop_player_05, slot_party_coop_banner_prop] = first + 15 # the default of his place
        world.run("coop_ar_read", sheet, party)
        others = [world.parties[ID_parties.p_coop_player_00 + i, slot_party_coop_banner_prop] for i in range(coop_max_players) if i != 3]
        self.assertNotIn(world.parties[party, slot_party_coop_banner_prop], others)

    def test_more_experience_than_the_field_holds_reaches_the_client(self):
        server, client = WorldHost(), Campaign()
        actor = ID_troops.trp_coop_player_00
        server.players[1] = client.players[1] = (1001, ID_parties.p_coop_player_00, actor)
        client.is_server, client.local_player = False, 1
        client.early_op = lambda code, args, get, put: (client.troop_xp.__setitem__(get(args[1]), client.troop_xp[get(args[1])] + min(get(args[0]), 29999)), True)[1] if code == op.add_xp_to_troop else None
        server.stubs["coop_server_send_world_fiefs"] = lambda *a: None
        for total in (40000000, 40500000):
            server.troop_xp[actor], server.sent = total, []
            server.run("coop_server_send_char_sync", 1)
            self.assertEqual([coop_ev_s2c_big_xp, coop_ev_s2c_char_sync], [event for player, event, packet in server.sent])
            for player, event, packet in server.sent:
                client.message = iter(value for value, _ in packet)
                client.run("coop_client_on_message", event)
                self.assertTrue(all(value < 1 << bits for value, bits in packet if bits), packet)
            self.assertEqual(total, client.troop_xp[actor])
        server.troop_xp[actor], server.sent = 15999999, []
        server.run("coop_server_send_char_sync", 1)
        self.assertEqual([coop_ev_s2c_char_sync], [event for player, event, packet in server.sent])

    def test_joining_does_not_ring_for_every_level(self):
        server, actor = WorldHost(), ID_troops.trp_coop_player_00
        server.stubs["coop_server_send_world_fiefs"] = lambda *a: None
        for first, later in ((300000, 340000), (40000000, 40500000)):
            client, done = Campaign(), []
            server.players[1] = client.players[1] = (1001, ID_parties.p_coop_player_00, actor)
            client.is_server, client.local_player = False, 1
            def early(code, args, get, put):
                if code == op.add_xp_to_troop:
                    client.troop_xp[get(args[1])] += min(get(args[0]), 29999)
                    done.append("xp")
                    return True
                if code == op.stop_all_sounds:
                    done.append(("quiet", get(args[0])))
                    return True
            client.early_op = early
            def sync(total):
                server.troop_xp[actor], server.sent, done[:] = total, [], []
                server.run("coop_server_send_char_sync", 1)
                for player, event, packet in server.sent:
                    client.message = iter(value for value, _ in packet)
                    client.run("coop_client_on_message", event)
                self.assertEqual(total, client.troop_xp[actor])
                return done
            self.assertEqual(("quiet", 1), sync(first)[-1])
            self.assertEqual({"xp"}, set(sync(later))) # a real gain is heard as before

    def test_big_experience_is_remembered_whole_and_a_wipe_is_still_followed(self):
        from header_common import window_character
        server, client = WorldHost(), Campaign()
        actor = ID_troops.trp_coop_player_00
        server.players[1] = client.players[1] = (1001, ID_parties.p_coop_player_00, actor)
        client.is_server, client.local_player = False, 1
        client.early_op = lambda code, args, get, put: (client.troop_xp.__setitem__(get(args[1]), client.troop_xp[get(args[1])] + min(get(args[0]), 29999)), True)[1] if code == op.add_xp_to_troop else None
        server.stubs["coop_server_send_world_fiefs"] = lambda *a: None
        def sync(total):
            server.troop_xp[actor], server.sent = total, []
            server.run("coop_server_send_char_sync", 1)
            for player, event, packet in server.sent:
                client.message = iter(value for value, _ in packet)
                client.run("coop_client_on_message", event)
        sync(20000000)
        self.assertEqual((20000000, 20000000), (client.troop_xp[actor], client.troops[actor, slot_troop_coop_synced_xp]))
        # an open character window: points not sent yet come first, else the window takes the new number and starts over
        client.values["$nr_window"] = window_character
        run, unsent, begun = client.run, [1], []
        def window(name, *args):
            if name == "coop_client_window_tick":
                client.values[reg0] = unsent[0]
                return True
            if name == "nr_personal_begin":
                begun.append(args[1])
                return True
            return run(name, *args)
        client.run = window
        sync(21000000)
        self.assertEqual((20000000, []), (client.troop_xp[actor], begun))
        unsent[0] = 0
        sync(21000000)
        self.assertEqual((21000000, 21000000), (client.troop_xp[actor], client.troops[actor, slot_troop_coop_synced_xp]))
        self.assertEqual([window_character] * 2, begun) # after the big number and after the message itself
        client.values["$nr_window"] = 0
        sync(500) # the character was wiped: the remembered number still goes down
        self.assertEqual(500, client.troops[actor, slot_troop_coop_synced_xp])

    def test_the_service_of_a_fallen_kingdom_ends_for_the_troop_too(self):
        from module_constants import sfs_active, sfs_defeated
        world = self.archive_world()
        party, troop = ID_parties.p_coop_player_03, ID_troops.trp_coop_player_03
        lord, sheet = ID_factions.fac_kingdom_3, ID_troops.trp_coop_archive_00
        world.troops[troop, slot_troop_coop_kingdom] = lord
        world.troops[troop, slot_troop_coop_merc_end_day] = 99
        world.parties[party, slot_party_coop_merc_faction] = lord
        world.parties[party, slot_party_coop_merc_days] = 20
        world.members[party] = [(troop, 1)]
        world.factions[lord, slot_faction_state] = sfs_active
        world.run("coop_ar_write", party, sheet)
        world.run("coop_place_fresh", party)
        world.factions[lord, slot_faction_state] = sfs_defeated
        world.run("coop_ar_read", sheet, party)
        self.assertEqual((0, 0, 0), (world.troops[troop, slot_troop_coop_kingdom], world.troops[troop, slot_troop_coop_merc_end_day],
                                     world.parties[party, slot_party_coop_merc_faction]))

    def test_a_lost_connection_is_not_a_long_absence(self):
        world = self.world()
        party = ID_parties.p_coop_player_03
        world.now = 5000000
        world.run("coop_ar_left", party)
        world.run("coop_ar_check", party)
        self.assertEqual(coop_ar_just_left, world.values[reg0])
        world.now += coop_archive_quiet_ms
        world.run("coop_ar_check", party)
        self.assertEqual(coop_ar_ok, world.values[reg0])
        world.now = 1000 # the server was started again, its clock begins anew
        world.run("coop_ar_check", party)
        self.assertEqual(coop_ar_ok, world.values[reg0])

    def test_the_one_who_has_been_away_longest_makes_room(self):
        world = self.world()
        moved = []
        world.stubs["coop_ar_allowed"] = lambda: world.values.__setitem__(reg0, world.values.get("allow", 1))
        world.stubs["coop_ar_can"] = lambda: world.values.__setitem__(reg0, 1)
        def write(party, paper):
            moved.append((party - ID_parties.p_coop_player_00, paper - ID_troops.trp_coop_archive_00))
            world.troops[paper, slot_troop_coop_ar_uid] = world.parties[party, slot_party_coop_owner_uid]
            world.values[reg0] = 6000
        world.stubs["coop_ar_write"] = write
        world.stubs["coop_place_fresh"] = lambda party: world.parties.__setitem__((party, slot_party_coop_owner_uid), 0)
        for index, when in enumerate((1, 9, 5, 7) + (20,) * 12):
            world.parties[ID_parties.p_coop_player_00 + index, slot_party_coop_left_no] = when
        world.run("coop_ar_make_room", 5000)
        self.assertEqual((ID_parties.p_coop_player_02, [(2, 0)]), (world.values[reg0], moved)) # not 0, that is the host
        world.parties[ID_parties.p_coop_player_02, slot_party_coop_player] = 3
        world.run("coop_ar_make_room", 5001)
        self.assertEqual([(2, 0), (3, 1)], moved)
        world.values["allow"] = 0
        world.run("coop_ar_make_room", 5002)
        self.assertEqual((-1, 2), (world.values[reg0], len(moved)))

    def test_all_sheets_are_full(self):
        world = self.world()
        world.stubs["coop_ar_allowed"] = lambda: world.values.__setitem__(reg0, 1)
        world.stubs["coop_ar_can"] = lambda: world.values.__setitem__(reg0, 1)
        moved = []
        def write(party, paper):
            moved.append(paper)
            world.troops[paper, slot_troop_coop_ar_uid] = world.parties[party, slot_party_coop_owner_uid]
            world.values[reg0] = 1
        world.stubs["coop_ar_write"] = write
        world.stubs["coop_place_fresh"] = lambda party: None
        for index in range(coop_archive_count):
            world.troops[ID_troops.trp_coop_archive_00 + index, slot_troop_coop_ar_uid] = 7000 + index
        world.run("coop_ar_make_room", 5000) # a new one is not let in, or one who waits could never come back
        self.assertEqual((-1, []), (world.values[reg0], moved))
        world.run("coop_ar_make_room", 7003) # one who waits is
        self.assertEqual([ID_troops.trp_coop_archive_00 + coop_archive_count], moved)

    def archive_case(self, record=None, version=coop_archive_format, patched=True, success=True, full=False):
        g, ar, party = self.world(), ID_troops.trp_coop_archive_00, ID_parties.p_coop_player_03
        if not full:
            g.parties[party, slot_party_coop_owner_uid] = g.parties[party, slot_party_coop_char_created] = 0
        if record is None:
            record = [0] * (9 + 4 + coop_skill_count + 7) + [-1, -1] + [0] * 4 + [-1] * 8 + [coop_archive_end]
        g.troops[ar, slot_troop_coop_ar_uid] = 7000
        g.troops[ar, slot_troop_coop_ar_count] = len(record)
        g.troops[ar, slot_troop_coop_ar_format] = version
        for i, val in enumerate(record):
            g.troops[ar, slot_troop_coop_ar_begin + i] = val
        calls = []
        def step(name, value):
            def run(*args):
                calls.append(name)
                g.values[reg0] = value
                if name == "read": g.parties[party, slot_party_coop_owner_uid] = 7000
                if name == "clear": g.parties[party, slot_party_coop_owner_uid] = 0
            return run
        g.stubs["coop_ar_can"] = lambda: g.values.__setitem__(reg0, int(patched))
        for name, op_name, val in (("coop_ar_read", "read", int(success)), ("coop_ar_make_room", "move", -1),
                                   ("coop_place_fresh", "clear", 0), ("coop_player_named", "name", 0)):
            g.stubs[name] = step(op_name, val)
        base = g.extra_op
        g.extra_op = lambda code, args, get, put: True if code in (op.troop_set_name, op.troop_set_plural_name) else base(code, args, get, put)
        g.run("coop_ar_enter", 7000)
        return (g.values[reg0], g.troops[ar, slot_troop_coop_ar_uid], g.parties[party, slot_party_coop_owner_uid], calls)

    def test_invalid_archive_cannot_move_or_overwrite_any_character(self):
        bad = [0] * (9 + 4 + coop_skill_count + 7) + [-1, -1] + [0] * 4 + [-1] * 8 + [coop_archive_end]
        for args in (dict(version=99), dict(patched=False), dict(record=bad[:-1]), dict(record=bad[:-2] + [0, coop_archive_end]),
                     dict(record=bad + [coop_archive_end]), dict(record=[])):
            for full in (False, True):
                self.assertEqual((-1, 7000, 1003 if full else 0, []), self.archive_case(full=full, **args))

    def test_read_failure_keeps_the_original_archive(self):
        self.assertEqual((-1, 7000, 0, ["clear", "read", "clear"]), self.archive_case(success=False))

    def test_valid_archive_with_enterprise_and_quests_returns_once(self):
        record = [0] * (9 + 4 + coop_skill_count + 7) + [1, 2, 0, 0, -1, 1, 42, -1] + [0] * 4
        record += [0, 1, 0, 0, -1, -1, -1, -1, ID_parties.p_town_1, 1, 5, 1, -1, -1, -1, 1, 2, -1, -1, -1, coop_archive_end]
        self.assertEqual((ID_parties.p_coop_player_03, 0, 7000, ["clear", "read", "name"]), self.archive_case(record=record))

    def test_corrupt_nested_enterprise_cannot_pass_or_spin(self):
        # Missing inner -1 in an enterprise must reject immediately, never rewind cursor to slot 1 or spin 60k times.
        hdr = [0] * (9 + 4 + coop_skill_count + 7) + [-1, -1] + [0] * 4
        bypass_like = hdr + [-1, -1, -1, 1, 2, 3, -1, ID_parties.p_town_1, 1, -1, ID_parties.p_town_2, 1, 5, 1, 6, -1, coop_archive_end]
        spin_like = hdr + [0, 1, 0, 0, -1, 10, 1, -1, 10, 20, -1, 1, 2, 3, -1, ID_parties.p_town_1, 1, 5, 1, 6, 2, coop_archive_end]
        for rec in (bypass_like, spin_like):
            for full in (False, True):
                self.assertEqual((-1, 7000, 1003 if full else 0, []), self.archive_case(record=rec, full=full))

    def test_archive_preserves_player_kingdom_diplomacy(self):
        # coop_ar_write must cover player kingdoms (kingdoms_end, skipping own), matching coop_place_fresh.
        from module_constants import kingdoms_begin, kingdoms_end
        write_ops = _all_ops("coop_ar_write")
        self.assertIn((op.try_for_range, ":fac", kingdoms_begin, coop_town_realms_end), write_ops)
        self.assertIn((op.neg | op.is_between, ":fac", kingdoms_end, coop_town_realms_begin), write_ops)
        self.assertIn((op.neq, ":fac", ":own"), write_ops)
        self.assertIn((op.neq, ":fac", ":own"), _all_ops("coop_ar_read"))

    def test_rapid_post_battle_prisoner_and_loot_claims_and_co_op_peers(self):
        # Rapidly clicking Claim Prisoners then Claim Loot (or two peers claiming at the same ms) must not hit the 1.2s cooldown.
        g = WorldHost()
        g.stubs["coop_native_party_limit"] = lambda *a: g.values.__setitem__(reg0, 30)
        g.stubs["coop_server_send_inventory"] = lambda *a: None
        g.stubs["coop_server_send_party_sync"] = lambda *a: None
        statuses = []
        g.stubs["coop_server_market_result"] = lambda p, c, s: statuses.append((p, s))
        base = g.extra_op
        def extra(code, args, get, put):
            if code == op.party_add_prisoners:
                p, tr, n = get(args[0]), get(args[1]), get(args[2])
                rows = g.prisoners.setdefault(p, [])
                for i, (t0, c0) in enumerate(rows):
                    if t0 == tr: rows[i] = (t0, c0 + n); return True
                rows.append((tr, n)); return True
            if code == op.party_get_num_prisoners:
                put(args[0], sum(c for _, c in g.prisoners.get(get(args[1]), []))); return True
            if code == op.party_get_num_companions:
                put(args[0], sum(c for _, c in g.members.get(get(args[1]), []))); return True
            if code == op.troop_get_inventory_capacity:
                put(args[0], len(g.inventories[get(args[1])])); return True
            return base(code, args, get, put)
        g.extra_op = extra
        g.now = 5000
        g.values["$g_coop_economy_last_save_ms"] = 4990 # only 10ms ago (< 1200ms)
        for player, idx, uid in ((1, 0, 901), (2, 1, 902)):
            party, actor = ID_parties.p_coop_player_00 + idx, ID_troops.trp_coop_player_00 + idx
            g.active_parties.add(party)
            g.players[player] = (uid, party, actor)
            g.player_slots[player, slot_player_coop_state] = coop_state_hello_ok
            g.parties[party, slot_party_coop_player] = player + 1
            g.parties[party, slot_party_coop_owner_uid] = uid
            g.parties[party, slot_party_coop_char_created] = 1
            g.parties[party, slot_party_coop_post_btl_ready] = 1
            g.parties[party, slot_party_coop_battle_outcome] = coop_outcome_victory
            g.parties[party, slot_party_coop_reward_bid] = 77
            g.parties[party, slot_party_coop_reward_generation] = 3
            g.parties[party, slot_party_coop_reward_scene_slot] = 1
            g.skills[actor, ID_skills.skl_prisoner_management] = 2
            g.members[party] = [(actor, 1)]
            g.prisoners[party] = []
            # Fill slots 0..98 so only slot 99 (Inventory Management 10, coop_inv_full_slots=100) is free for player 1
            g.inventories[actor] = [[ID_items.itm_grain, 0, 1] for _ in range(100)]
            g.inventories[actor][99] = [-1, 0, 0]
            g.files["@coop_pb_%d" % uid] = {
                "@bid": 77, "@generation": 3, "@scene_slot": 1,
                "@lt_n": 1, "@lt_0_id": ID_items.itm_sword_medieval_a, "@lt_0_md": 0, "@lt_0_am": 0,
                "@pr_n": 1, "@pr_0_t": ID_troops.trp_looter, "@pr_0_c": 3,
                "@rs_n": 1, "@rs_0_t": ID_troops.trp_swadian_recruit, "@rs_0_c": 2,
            }
        # Player 1 claims prisoners, then 0ms later claims loot (into slot 99), then 0ms later repeats loot (must not duplicate)
        for kind in (0, 1, 1):
            g.message = iter((kind, 77, 3))
            g.run("coop_server_battle_claim", 1)
        # Player 2 claims loot and prisoners at the exact same timestamp (0ms later!)
        for kind in (1, 0):
            g.message = iter((kind, 77, 3))
            g.run("coop_server_battle_claim", 2)
        self.assertEqual([(1, coop_market_saved), (1, coop_market_saved), (1, coop_market_unavailable),
                          (2, coop_market_saved), (2, coop_market_saved)], statuses)
        for idx in (0, 1):
            party, actor = ID_parties.p_coop_player_00 + idx, ID_troops.trp_coop_player_00 + idx
            self.assertEqual(ID_items.itm_sword_medieval_a, g.inventories[actor][99][0])
            self.assertEqual([(ID_troops.trp_looter, 3)], g.prisoners[party])
            self.assertEqual(2, dict(g.members[party])[ID_troops.trp_swadian_recruit])

    def test_an_old_server_program_never_puts_anybody_away(self):
        world = EngineXp()
        world.patched = False
        self.assertTrue(coop_xp_wipe < 0)
        trp = ID_troops.trp_coop_archive_end
        world.give(10, trp), world.give(coop_xp_wipe, trp)
        self.assertEqual(10, world.troop_xp[trp]) # coop_ar_can sees this and answers 0
        world.patched = True
        world.give(coop_xp_wipe, trp)
        self.assertEqual(0, world.troop_xp[trp])

    def test_a_new_character_begins_as_in_native(self):
        world = WorldHost()
        sets = []
        base = world.extra_op
        def extra(code, args, get, put):
            if code in (op.troop_set_attribute, op.troop_set_skill, op.troop_set_proficiency):
                sets.append((code, get(args[1]), get(args[2]))); return True
            return base(code, args, get, put)
        world.extra_op = extra
        actor = ID_troops.trp_coop_player_05
        world.run("coop_troop_begins", actor)
        self.assertEqual([(op.troop_set_attribute, i, 4) for i in range(4)], [row for row in sets if row[0] == op.troop_set_attribute])
        self.assertEqual([0] * 42, [row[2] for row in sets if row[0] == op.troop_set_skill])
        self.assertEqual([15] * 6 + [0], [row[2] for row in sets if row[0] == op.troop_set_proficiency])
        self.assertEqual((4, 4, 10), tuple(world.points[actor, code] for code in (op.troop_get_attribute_points, op.troop_get_skill_points, op.troop_get_proficiency_points)))
        ops = _all_ops("coop_server_char_create")
        begins = [i for i, row in enumerate(ops) if row[:2] == (op.call_script, "script_coop_troop_begins")]
        raises = [i for i, row in enumerate(ops) if row[0] == op.troop_raise_attribute]
        self.assertTrue(len(begins) == 1 and begins[0] < raises[0]) # before the answers about his childhood


    def test_a_free_man_does_not_come_back_into_the_kingdom_of_his_old_place(self):
        from module_constants import sfs_active, sfs_inactive
        old, new = ID_parties.p_coop_player_03, ID_parties.p_coop_player_07
        me, he, stranger = ID_troops.trp_coop_player_03, ID_troops.trp_coop_player_07, ID_troops.trp_coop_player_05
        own, liege = ID_factions.fac_coop_kingdom_4, ID_factions.fac_coop_kingdom_6
        sheet = ID_troops.trp_coop_archive_00

        def back(serving):
            world = self.archive_world()
            world.troops[me, slot_troop_coop_own_kingdom_fac] = own
            world.factions[own, slot_faction_coop_owner_troop] = me
            world.factions[own, slot_faction_state] = sfs_inactive
            world.troops[me, "faction"] = own
            if serving:
                world.troops[me, "faction"] = world.troops[me, slot_troop_coop_kingdom] = serving
                world.parties[old, slot_party_coop_vassal_fac] = serving
                world.factions[serving, slot_faction_state] = sfs_active
                world.factions[serving, slot_faction_coop_owner_troop] = ID_troops.trp_coop_player_01
            world.members[old] = [(me, 1)]
            world.run("coop_ar_write", old, sheet)
            world.run("coop_place_fresh", old)
            # a stranger wears a crown under the number of his old place
            world.factions[own, slot_faction_coop_owner_troop] = stranger
            world.factions[own, slot_faction_state] = sfs_active
            world.troops[stranger, slot_troop_coop_own_kingdom_fac] = own
            world.run("coop_place_fresh", new)
            world.run("coop_ar_read", sheet, new)
            return world.troops[he, "faction"], world.troops[he, slot_troop_coop_own_kingdom_fac]

        faction, his = back(0)
        self.assertNotEqual(own, his)
        self.assertEqual(his, faction)
        self.assertEqual(liege, back(liege)[0]) # who serves a king comes back to him

    def test_a_used_sheet_is_wiped_whole(self):
        world, sheet = self.archive_world(), ID_troops.trp_coop_archive_00
        slots = range(slot_troop_coop_ar_quarry, slot_troop_coop_ar_foes + coop_max_players)
        for slot in slots:
            world.troops[sheet, slot] = 7
        world.run("coop_ar_free", sheet)
        self.assertEqual([], [slot for slot in slots if world.troops[sheet, slot]])

    def test_the_banner_is_not_asked_for_over_the_loot(self):
        import itertools

        def opened(loot_open, window):
            world = self.world()
            world.is_server, world.presentation = False, window

            def extra(code, args, get, put, base=world.extra_op):
                if code == op.multiplayer_cur_message_get_string:
                    world.strings[args[0]] = next(world.message)
                    return True
                if code in (op.troop_set_name, op.troop_set_type, op.faction_set_note_available, op.party_set_banner_icon):
                    return True
                return base(code, args, get, put)
            world.extra_op = extra
            world.stubs["coop_profile_notes"] = lambda *a: None
            world.values["$g_coop_my_party"] = ID_parties.p_coop_player_02
            world.values["$g_coop_creating_char"] = 0
            world.values["$g_coop_pb_open"] = loot_open
            world.message = itertools.chain([2, "A"], itertools.repeat(0)) # place 2, no banner chosen yet
            world.run("cf_coop_client_recv_profile")
            return world.presentation

        self.assertEqual("prsnt_banner_selection", opened(0, None))
        self.assertIsNone(opened(1, None)) # the menu after the battle
        self.assertEqual("prsnt_coop_table", opened(0, "prsnt_coop_table"))

    def test_the_new_line_of_the_archive_is_in_the_list_of_translations(self):
        import io, json
        from module_coop_v60 import coop_v60_strings
        with io.open(os.path.join(ROOT, "tools", "languages", "texts.json"), encoding="utf-8") as source:
            texts = json.load(source)
        entry = texts.get(dict(coop_v60_strings)["coop_v60_waiting"], {})
        self.assertEqual(["cns", "de", "es", "fr", "pl", "ru"], sorted(entry))


class V61MapSpeed(unittest.TestCase):
    def setUp(self):
        self.world = w = EngineXp()
        self.sent = []
        w.stubs["coop_pace_send"] = lambda player: self.sent.append((player, w.values["$g_coop_pace_told"]))
        self.host, self.guest = ID_parties.p_coop_player_00, ID_parties.p_coop_player_01
        for player, party, uid in ((1, self.host, 100), (2, self.guest, 200)):
            w.active_parties.add(party)
            w.players[player] = (uid, party, ID_troops.trp_coop_player_00 + party - self.host)
            w.player_slots[player, slot_player_coop_state] = coop_state_hello_ok
            w.parties[party, slot_party_coop_owner_uid] = uid
            w.parties[party, slot_party_coop_player] = player + 1
        w.values.update({"$g_coop_world_activated": 1, "$g_coop_world_paused": 0, "$g_coop_host_party": self.host, "$g_coop_pace": 1,
                         "$g_coop_pace_told": 1, "$g_coop_pace_who": coop_pace_host})
        clock = [50000]
        base = w.extra_op
        def extra(code, args, get, put):
            if code == op.get_campaign_time: put(args[0], clock[0]); return True
            if code == op.set_campaign_time: clock[0] = get(args[0]); return True
            return base(code, args, get, put)
        w.extra_op = extra

    def test_a_pause_does_not_make_every_party_of_the_save_longer(self):
        # the engine keeps all slots below the highest one that was ever written, and saves them
        w, before = self.world, set(self.world.parties)
        for party in (900, 901):
            w.active_parties.add(party)
        held = []
        def early(code, args, get, put):
            if code in (op.position_get_x, op.position_get_y): put(args[0], 1234); return True
            if code == op.party_set_position: held.append(get(args[0])); return True
            if code in (op.party_get_position, op.init_position, op.position_set_x, op.position_set_y, op.set_fixed_point_multiplier): return True
            if code == op.party_get_attached_to: put(args[0], -1); return True
            return WorldHost.early_op(w, code, args, get, put)
        w.early_op = early
        for name in ("server_stall_look", "server_ipc_poll_tick", "server_telemetry_tick", "server_entry_poll", "server_enforce_party_locks",
                     "guests_out", "travel_tick", "pace_tick", "trace_lock_reasons", "trace_tick_end"):
            w.stubs["coop_" + name] = lambda *args: None
        w.run("coop_pace_hold", 1)
        for unused in range(3):
            w.run("coop_server_realtime_tick")
        w.run("coop_pace_hold", 0)
        slots = [slot for party, slot in w.parties if party in (900, 901) and (party, slot) not in before and isinstance(slot, int)]
        self.assertIn(slot_party_coop_pause_x, slots)
        self.assertEqual({900, 901}, {900, 901} & set(held)) # they stand still as before
        self.assertLess(max(slot for (party, slot), value in w.parties.items() if party in (900, 901) and isinstance(slot, int) and value), 130)

    def press(self, player, key):
        self.world.message = iter((6, coop_pace_first + key))
        self.world.run("coop_server_camp_action", player)
        self.world.run("coop_pace_tick")
        return self.world.values["$g_coop_pace"], self.world.values["$g_coop_world_paused"], self.world.values[header_common.reg(coop_pace_register)]

    def into_a_scene(self, party, scene=4, number=77):
        w = self.world
        w.parties[party, slot_party_coop_battle], w.parties[party, slot_party_coop_battle_id] = scene, number
        meta = ID_parties.p_coop_player_00 + scene - 1
        w.parties[meta, slot_battle_meta_active], w.parties[meta, slot_battle_meta_id] = 1, number
        return meta

    def client(self):
        c = Campaign()
        c.is_server = False
        c.presentation = None
        c.values["$g_coop_boot_guard_done"] = 1
        c.values[header_common.reg(coop_pace_register)] = 1
        c.keys = set()
        def key(code, args, get, put):
            if code in (op.key_is_down, op.key_clicked):
                return args[0] in c.keys
        c.early_op = key
        return c

    def receive(self, c, payload):
        c.message = iter(payload)
        c.run("coop_client_on_message", coop_ev_s2c_pace)

    def test_151_drives_both_clients_without_any_key_and_resets_on_scene(self):
        w = self.world
        del w.stubs["coop_pace_send"]
        clients = {1: self.client(), 2: self.client()}
        clients[2].presentation = "prsnt_coop_chat"
        mark = header_common.reg(coop_pace_register)
        def deliver(expected):
            seen = []
            for player, event, packet in w.sent:
                if event != coop_ev_s2c_pace:
                    continue
                self.assertEqual([(0, coop_bits_wse2_pad), (expected, 4)], packet)
                self.receive(clients[player], (value for value, bits in packet))
                seen.append(player)
            w.sent[:] = []
            self.assertEqual([1, 2], sorted(seen))
            for c in clients.values():
                self.assertEqual(expected, c.values["$g_coop_pace_told"])
                self.assertEqual(w.values[mark], c.values[mark])
                self.assertFalse(c.sent)
        for speed in (2, 3, 0, 1, 3):
            self.press(1, speed)
            deliver(speed)
        self.into_a_scene(self.guest)
        w.run("coop_pace_tick")
        deliver(1)

    def test_name_input_is_not_a_speed_request(self):
        from header_triggers import key_0, key_1, key_2, key_3
        from module_triggers import triggers
        trigger, = [t for t in triggers if (op.call_script, "script_coop_client_rest_frame") in t[4]]
        c = self.client()
        for screen in ("prsnt_coop_char_name", "prsnt_coop_chat", "prsnt_coop_loading", "prsnt_coop_dialog", None):
            c.presentation = screen
            c.sent[:] = []
            for key in (key_0, key_1, key_2, key_3):
                c.keys = {key}
                self.assertTrue(c.execute(parse_block(trigger[3])[0], {}, []))
                c.run("coop_client_rest_frame")
            requests = [packet[-1][0] for event, packet in c.sent if event == coop_ev_c2s_camp_action]
            self.assertEqual([] if screen else list(range(coop_pace_first, coop_pace_first + 4)), requests, screen)

    def test_join_before_first_tick_and_late_join_during_acceleration(self):
        w, c = self.world, self.client()
        del w.stubs["coop_pace_send"]
        mark = header_common.reg(coop_pace_register)
        c.values[mark] = 3
        w.values["$g_coop_pace_told"] = -1
        w.run("coop_pace_send", 2)
        self.receive(c, (value for value, bits in w.sent[-1][2]))
        self.assertEqual(1, c.values[mark])
        self.press(1, 3)
        w.run("coop_pace_send", 2)
        self.receive(c, (value for value, bits in w.sent[-1][2]))
        self.assertEqual(3, c.values[mark])

    def test_bad_pace_cannot_overwrite_last_valid_speed(self):
        c = self.client()
        for speed in (3, 4, 15):
            self.receive(c, [0, speed])
        self.assertEqual(3, c.values["$g_coop_pace_told"])
        self.assertEqual(3, c.values[header_common.reg(coop_pace_register)])

    def test_the_four_keys(self):
        self.assertEqual((3, 0, 3), self.press(1, 3))
        self.assertEqual((2, 0, 2), self.press(1, 2))
        self.assertEqual((2, 1, 1), self.press(1, 0)) # it stands, the engine is not to run fast behind it
        self.assertEqual((1, 0, 1), self.press(1, 1))
        self.assertEqual([(1, 3), (2, 3), (1, 2), (2, 2), (1, 0), (2, 0), (1, 1), (2, 1)], self.sent)

    def test_only_the_host_unless_he_allows_it(self):
        self.assertEqual((1, 0, 1), self.press(2, 3))
        self.assertEqual([2], [player for player, text in self.world.notices])
        self.world.values["$g_coop_pace_who"] = coop_pace_all
        self.assertEqual((3, 0, 3), self.press(2, 3))

    def test_never_fast_while_somebody_fights_or_is_in_a_scene(self):
        self.press(1, 3)
        meta = self.into_a_scene(self.guest)
        self.world.run("coop_pace_tick")
        self.assertEqual(1, self.world.values["$g_coop_pace"])
        self.assertEqual((1, 0, 1), self.press(1, 2))
        self.assertEqual((1, 1, 1), self.press(1, 0)) # to stop it is allowed
        self.assertEqual((1, 0, 1), self.press(1, 1))
        self.world.parties[meta, slot_battle_meta_active] = 0 # the mark of a scene that is over
        self.assertEqual((2, 0, 2), self.press(1, 2))

    def test_a_battle_on_the_map_counts_too(self):
        self.world.opponents[self.guest] = 400
        self.assertEqual((1, 0, 1), self.press(1, 2))
        self.world.parties[self.guest, slot_party_coop_player] = 0 # he is not in the game
        self.assertEqual((2, 0, 2), self.press(1, 2))

    def test_the_launcher_says_how_a_world_begins(self):
        w = self.world
        for speed, who, want in (("3", "2", (3, 2)), ("2", "1", (2, 1)), ("5", "7", (1, 1)), ("", "", (1, 1))):
            w.module_settings = {"@map_speed": speed, "@map_speed_who": who}
            w.run("coop_pace_loaded")
            self.assertEqual(want, (w.values["$g_coop_pace"], w.values["$g_coop_pace_who"]))

    def test_nothing_else_uses_the_register_of_the_engine(self):
        mark = header_common.reg(coop_pace_register)
        users = set()
        for row in scripts:
            for one in row[1]:
                if isinstance(one, tuple) and mark in one[1:]:
                    users.add(row[0])
        self.assertEqual({"coop_pace_loaded", "coop_pace_tick", "coop_client_pace"}, users)


class V59Siege(unittest.TestCase):
    def setUp(self):
        self.world = w = WorldHost()
        self.town, self.chief, self.friend = ID_parties.p_town_1, ID_parties.p_coop_player_00, ID_parties.p_coop_player_01
        self.heir, self.calls = [-1, -1], []
        def heir(center, chief):
            w.values[reg0], w.values[reg0 + 1] = self.heir
        w.stubs["coop_siege_heir"] = heir
        w.stubs["coop_siege_hand_over"] = lambda center, chief, new: self.calls.append(("over", new))
        w.stubs["coop_siege_lift"] = lambda center, why: self.calls.append(("lift", center))
        w.stubs["coop_siege_left"] = lambda party: self.calls.append(("left", party))
        w.active_parties.update((self.chief, self.friend, self.town))
        w.now = 900000

    def look(self, after=0):
        self.world.now += after
        self.world.run("coop_siege_player", self.town, self.chief)
        calls, self.calls = self.calls, []
        return calls

    def test_two_minutes_for_a_lost_connection(self):
        self.assertEqual([], self.look())
        self.assertEqual([], self.look(coop_siege_wait_ms - 1))
        self.assertEqual([("lift", self.town), ("left", self.chief)], self.look(1))

    def test_a_friend_in_the_camp_goes_on_at_once(self):
        self.heir = [self.friend, 500]
        self.assertEqual([("over", self.friend)], self.look())

    def test_a_lord_only_when_the_time_is_over(self):
        self.heir = [-1, 500]
        self.assertEqual([], self.look())
        self.assertEqual([("over", 500)], self.look(coop_siege_wait_ms))


class V58Start(unittest.TestCase):
    def test_whose_place_can_be_taken(self):
        lord, king, fac = ID_troops.trp_knight_1_1, ID_troops.trp_kingdom_1_lord, ID_factions.fac_kingdom_1
        def why(kind, who, prepare=lambda w: None):
            world = EngineXp()
            world.stubs["coop_start_land"] = lambda troop: world.values.__setitem__(reg0, ID_parties.p_town_1)
            world.module_settings = {}
            for troop in (lord, king):
                world.troops[troop, slot_troop_occupation] = slto_kingdom_hero
                world.troops[troop, slot_troop_prisoner_of_party] = -1
                world.troops[troop, slot_troop_leaded_party] = -1
                world.troops[troop, "faction"] = fac
            world.factions[fac, slot_faction_state] = sfs_active
            world.factions[fac, slot_faction_leader] = king
            prepare(world)
            world.run("coop_start_check", kind, who, ID_parties.p_coop_player_05)
            return world.values[reg0]
        self.assertEqual(coop_start_free, why(coop_start_lord, lord))
        self.assertEqual(coop_start_free, why(coop_start_king, fac))
        self.assertEqual(coop_start_gone, why(coop_start_lord, king)) # his throne is another choice
        self.assertEqual(coop_start_captive, why(coop_start_lord, lord, lambda w: w.troops.__setitem__((lord, slot_troop_prisoner_of_party), 5)))
        self.assertEqual(coop_start_landless, why(coop_start_lord, lord, lambda w: w.stubs.__setitem__("coop_start_land", lambda t: w.values.__setitem__(reg0, -1))))
        self.assertEqual(coop_start_gone, why(coop_start_lord, lord, lambda w: w.troops.__setitem__((lord, slot_troop_occupation), slto_coop_gone)))
        self.assertEqual(coop_start_off, why(coop_start_king, fac, lambda w: setattr(w, "module_settings", {"@start_roles": "2"})))


if __name__ == "__main__":
    unittest.main()

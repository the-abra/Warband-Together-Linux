# -*- coding: utf-8 -*-
# Warband Co-op Campaign - Native menu koprusu (Paket A, protokol v28)
#
# Diyalog koprusunun menuler icin olani. module_game_menus.py icindeki Native menuler derlemede
# kampanya sunucusunda calisan betiklere cevrilir:
#   coop_me_M giris kodu, coop_mo_M secenekler, coop_mc_M_K secenek sarti, coop_mk_M_K secenek sonucu,
#   str_coop_mt_M menu yazisi, str_coop_mt_M_K secenek yazisi. M = Native menu no, K = secenek sirasi.
# Her adim tek oyuncu adina calisir (coop_ctx_load + coop_dlg_ctx_enter). Menulerin kullandigi Native
# degiskenler (COOP_MENU_GLOBALS) oyuncunun partisinde durur. Istemci sonucu tek Native menude gosterir.
#
# Python 2.7 (Module System) ve Python 3 ile uyumlu.
from header_common import *
from header_operations import *
from header_parties import *
from header_troops import *
from module_constants import *
from module_coop_constants import *
from module_coop_v46 import own_words
import module_coop_dialogs as _dlg
import module_coop_life as _life

_MAX = coop_menu_max_opts
_OPT = 64  # genel secenek no = menu no * 64 + sira

# Kopruye giren menulerin koku. Bunlardan jump_to_menu ile ulasilanlar kendiliginden eklenir.
_ROOTS = """village town castle_outside camp cattle_herd total_defeat close cannot_enter_court
captivity_start_wilderness captivity_start_castle_defeat captivity_wilderness_check captivity_castle_check
village_infest_bandits_result village_steal_cattle village_take_food village_loot_complete
train_peasants_against_bandits_ready train_peasants_against_bandits_training_result
train_peasants_against_bandits_attack_result
collect_taxes_complete collect_taxes_failed collect_taxes_rebels_killed
collect_taxes_revolt_warning collect_taxes_revolt
pre_join simple_encounter enemy_offer_ransom_for_prisoner reports
town_bandits_failed town_bandits_succeeded
sneak_into_town_caught_dispersed_guards sneak_into_town_caught_ran_away
training_ground_training_result captivity_rescue_lord_taken_prisoner""".split() + _life.NOTE_MENUS
# 3B savas, turnuva, konusma sahnesi veya karsiligi olmayan ekran isteyen menuler.
_SKIP = frozenset("""battle_debrief siege_started_defender siege_join_defense town_tournament total_victory castle_taken
siege_attack_meets_sally castle_besiege_inner_battle castle_attack_walls_simulate retirement_verify end_game
camp_cheat cheat_find_item cheat_change_weather
castle_meeting castle_meeting_selected center_reports price_and_production camp_action_read_book
camp_action_read_book_start enter_your_own_castle
join_order_attack order_attack_2""".split())
_HIDE = frozenset("""join_tournament town_dungeon town_enterprise town_merchant town_alley
action_retire action_rename_kingdom
action_modify_banner village_reports""".split())
_CLIENT = {
  ("village", "village_buy_food"): (coop_menu_do_market, coop_market_goods),
  ("town_trade", "trade_with_goods_merchant"): (coop_menu_do_market, coop_market_goods),
  ("town_trade", "trade_with_arms_merchant"): (coop_menu_do_market, coop_market_weapons),
  ("town_trade", "trade_with_armor_merchant"): (coop_menu_do_market, coop_market_armor),
  ("town_trade", "trade_with_horse_merchant"): (coop_menu_do_market, coop_market_horses),
  ("village", "village_center"): (coop_menu_do_scene, coop_scene_village),
  ("town", "town_center"): (coop_menu_do_scene, coop_scene_town),
  ("town", "town_tavern"): (coop_menu_do_scene, coop_scene_tavern),
  ("town", "town_castle"): (coop_menu_do_scene, coop_scene_castle),
  ("town", "castle_castle"): (coop_menu_do_scene, coop_scene_castle),
  ("town", "town_arena"): (coop_menu_do_scene, coop_scene_arena),
  ("town", "castle_inspect"): (coop_menu_do_scene, coop_scene_town), # the courtyard
  ("castle_guard", "request_meeting_commander"): (coop_menu_do_server, coop_menu_act_gate_meet),
  ("town", "castle_station_troops"): (coop_menu_do_garrison, 0),
  ("camp_action", "action_read_book"): (coop_menu_do_books, 0),
  ("camp", "camp_cheat"): (coop_menu_do_cheat, 0),
  ("coop_works", "works_open"): (coop_menu_do_market, coop_market_works), # v48
}
_FIGHT = {
  ("village", "village_attack_bandits"): coop_menu_act_fight,
  ("village_start_attack", "village_raid_attack"): coop_menu_act_fight,
  ("train_peasants_against_bandits_attack", "peasants_against_bandits_attack_resist"): coop_menu_act_fight,
  ("train_peasants_against_bandits_ready", "peasant_start_practice"): coop_menu_act_train,
  ("collect_taxes_revolt", "continue"): coop_menu_act_revolt,
  ("castle_besiege", "castle_lead_attack"): coop_menu_act_siege,
  ("simple_encounter", "encounter_attack"): coop_menu_act_charge,
  ("order_attack_begin", "order_attack_begin"): coop_menu_act_charge_auto,
  ("join_battle", "join_attack"): coop_menu_act_join,
  ("sneak_into_town_caught", "sneak_caught_fight"): coop_menu_act_sneak,
  ("join_battle", "join_order_attack"): coop_menu_act_join_auto,
}
# A battle that is being fought in 3D takes men only together with their leader.
_AND = {
  ("castle_outside", "approach_gates"): [(eq, "$g_coop_shut", 0)], # v49
  ("castle_outside", "town_sneak"): [(eq, "$g_coop_shut", 0)],
  ("simple_encounter", "encounter_leave"): [(party_slot_eq, "p_main_party", slot_party_coop_fled_hard, 0)], # v49: he ran from the battle
  ("simple_encounter", "encounter_retreat"): [(party_slot_eq, "p_main_party", slot_party_coop_fled_hard, 0)],
  ("join_battle", "join_order_attack"): [(gt, "$g_ally_party", 0), (party_is_active, "$g_ally_party"),
                                         (gt, "$g_enemy_party", 0), (party_is_active, "$g_enemy_party"),
                                         (party_slot_eq, "$g_ally_party", slot_party_coop_battle, 0),
                                         (party_slot_eq, "$g_enemy_party", slot_party_coop_battle, 0)],
}
_ENCOUNTERS = ("pre_join", "join_battle", "simple_encounter")
_SORTIE = ([(eq, 1, 0), # v49, his wish: no longer offered. The row stays, the numbers of the others hang on it
            (party_get_slot, ":besieger", "$current_town", slot_center_is_besieged_by), (gt, ":besieger", 0),
            (party_is_active, ":besieger"), (ge, "$g_encountered_party_relation", 0),
            (store_faction_of_party, ":fac", ":besieger"),
            (store_relation, ":relation", ":fac", "fac_player_supporters_faction"), (lt, ":relation", 0)],
           "Lead a sortie against the besiegers.", coop_menu_do_server, coop_menu_act_sortie)
# Native siege_started_defender. Own places and the places of every side that is at war with the besieger.
_DEFEND_IF = [
  (party_get_slot, ":besieger", "$current_town", slot_center_is_besieged_by), (gt, ":besieger", 0),
  (party_is_active, ":besieger"), (ge, "$g_encountered_party_relation", 0),
  (store_add, ":players_end", "p_coop_player_00", coop_max_players),
  (neg|is_between, ":besieger", "p_coop_player_00", ":players_end"),
  (store_faction_of_party, ":fac", ":besieger"), (neq, ":fac", "$g_coop_mnu_fac"),
  (store_relation, ":relation", ":fac", "fac_player_supporters_faction"),
  (this_or_next|lt, ":relation", 0), (eq, "$g_encountered_party_faction", "$g_coop_mnu_fac"),
]
_DEFEND = [
  (_DEFEND_IF + [(neg|troop_is_wounded, "trp_player")], "Join the defence on the walls.",
   coop_menu_do_server, coop_menu_act_defend),
  (_DEFEND_IF + [(party_slot_eq, "$current_town", slot_party_coop_battle, 0)],
   "Order your men to join the defence without you.", coop_menu_do_server, coop_menu_act_defend_auto),
]
# v49: outside the gates nothing can be done before the assault. Once it runs he comes from behind.
_DEFEND_OUTSIDE = [
  (_DEFEND_IF + [(eq, "$g_coop_shut", 1), (neg|troop_is_wounded, "trp_player"),
                 (this_or_next|party_slot_ge, "$current_town", slot_party_coop_battle, 1), (party_slot_ge, ":besieger", slot_party_coop_battle, 1)],
   "Fall upon the besiegers from behind and help the defenders.", coop_menu_do_server, coop_menu_act_defend),
  ([(eq, 1, 0)] + _DEFEND_IF, "Order your men to join the defence without you.", coop_menu_do_server, coop_menu_act_defend_auto),
]
# v48: whoever does not want to wait for the end of a siege.
_GIVE_UP = (_DEFEND_IF, "Give yourself up to the besiegers.", coop_menu_do_server, coop_menu_act_give_up_ask)
_RAIDED = [
  (party_slot_eq, "$current_town", slot_village_state, svs_being_raided),
  (party_get_slot, ":raider", "$current_town", slot_village_raided_by), (gt, ":raider", 0), (party_is_active, ":raider"),
  (store_add, ":players_end", "p_coop_player_00", coop_max_players),
  (neg|is_between, ":raider", "p_coop_player_00", ":players_end"),
  (store_faction_of_party, ":fac", ":raider"), (neq, ":fac", "$g_coop_mnu_fac"),
  (str_store_party_name, s1, ":raider"),
]
def _friend(party, other):
  """A friend fights here, but Native would keep us out because we are at peace with his enemy."""
  return [
    (store_add, ":players_end", "p_coop_player_00", coop_max_players),
    (is_between, party, "p_coop_player_00", ":players_end"),
    (neg|is_between, other, "p_coop_player_00", ":players_end"),
    (store_faction_of_party, ":fac", other), (neq, ":fac", "$g_coop_mnu_fac"),
    (store_relation, ":relation", ":fac", "fac_player_supporters_faction"), (ge, ":relation", 0),
    (str_store_party_name, s1, "$g_encountered_party"), (str_store_party_name, s2, "$g_encountered_party_2"),
  ]
# v41, Native besiegers_camp_with_allies: lords who are no enemies of ours lie before a place that is one.
_STORM_WITH = ([(call_script, "script_cf_coop_storm_with", "p_main_party", "$g_encountered_party"), (str_store_party_name, s1, reg0),
                (neg|troop_is_wounded, "trp_player")],
               "Join the next assault of {s1}.", coop_menu_do_server, coop_menu_act_storm_with)
# Native'de olmayan ortak oyun secenekleri (son secenekten once).
_RESTING = [(party_slot_ge, "p_main_party", slot_party_coop_resting, 1)]
_EXTRA = {
  "castle_outside": [_SORTIE] + _DEFEND_OUTSIDE + [_STORM_WITH, ([(eq, "$g_coop_shut", 0)] + _GIVE_UP[0],) + _GIVE_UP[1:]],
  "pre_join": [
    (_friend("$g_encountered_party_2", "$g_encountered_party"), "Ride to the aid of your friend {s2}.",
     coop_menu_do_server, coop_menu_act_help_second),
    (_friend("$g_encountered_party", "$g_encountered_party_2"), "Ride to the aid of your friend {s1}.",
     coop_menu_do_server, coop_menu_act_help_first),
  ],
  "town": [
    # Native join_tournament. Whoever is in the town can come along, see module_coop_tournament.py.
    ([(party_slot_ge, "$current_town", slot_town_has_tournament, 1),
      (this_or_next|party_slot_eq, "p_main_party", slot_party_coop_tourn_reg_town, "$current_town"), (neg|is_currently_night)],
     "Join the tournament.", coop_menu_do_server, coop_menu_act_tourn),
    # Native town_enterprise. v48: his own workshop, nobody else comes in.
    ([(party_slot_eq, "$current_town", slot_party_type, spt_town), (eq, "$entry_to_town_forbidden", 0),
      (party_get_slot, ":item", "$current_town", slot_center_player_enterprise), (gt, ":item", 1),
      (call_script, "script_get_enterprise_name", ":item"), (str_store_string, s3, reg0)],
     "Visit your {s3}.", coop_menu_do_scene, coop_scene_business),
    (_RESTING, "End your rest.", coop_menu_do_rest, 0),
    _SORTIE,
    ([(is_between, "$current_town", walled_centers_begin, walled_centers_end), (party_slot_eq, "$current_town", slot_town_lord, "trp_player"),
      (party_get_num_prisoners, ":mine", "p_main_party"), (party_get_num_prisoners, ":there", "$current_town"),
      (this_or_next|gt, ":mine", 0), (gt, ":there", 0)],
     "Put prisoners into the dungeon.", coop_menu_do_dungeon, 0),
    # Native: the door behind the prison guard.
    ([(call_script, "script_cf_coop_dungeon_open", "p_main_party", "$current_town")],
     "Enter the prison.", coop_menu_do_scene, coop_scene_dungeon),
    ([(store_add, ":mark", "$current_town", 1), (party_slot_eq, "p_main_party", slot_party_coop_break, ":mark"), (neg|troop_is_wounded, "trp_player")],
     "Fight your way through the guards to the cells!", coop_menu_do_server, coop_menu_act_break),
    ([(store_add, ":mark", "$current_town", 1), (party_slot_eq, "p_main_party", slot_party_coop_brawl, ":mark"), (neg|troop_is_wounded, "trp_player")],
     "Settle it with the drunk from the tavern.", coop_menu_do_server, coop_menu_act_brawl),
  ] + _DEFEND + [_GIVE_UP],
  "village": [
    ([(store_add, ":mark", "$current_town", 1), (party_slot_eq, "p_main_party", slot_party_coop_manhunt, ":mark"), (neg|troop_is_wounded, "trp_player")],
     "Fight the murderer you have found.", coop_menu_do_server, coop_menu_act_manhunt),
    (_RESTING, "End your rest.", coop_menu_do_rest, 0),
    (_RAIDED + [(neg|troop_is_wounded, "trp_player")], "Attack {s1} and drive the raiders away.",
     coop_menu_do_server, coop_menu_act_raiders),
    (_RAIDED + [(party_slot_eq, ":raider", slot_party_coop_battle, 0)], "Send your men against the raiders without you.",
     coop_menu_do_server, coop_menu_act_raiders_auto),
  ],
  "camp_action": [([], "Choose your banner.", coop_menu_do_banner, 0)],
  "camp": [([(is_between, "$supported_pretender", pretenders_begin, pretenders_end), (str_store_troop_name, s1, "$supported_pretender")],
            "Speak with {s1}.", coop_menu_do_server, coop_menu_act_claimant)],
}

# v57: a word with the guild master or the village elder without the walk through the scene, right below its door.
_SPEAK = {
  ("town", "town_center"): ("str_coop_v57_guild", [
    (party_slot_eq, "$current_town", slot_party_type, spt_town), (party_slot_eq, "$current_town", slot_center_is_besieged_by, -1),
    (this_or_next|eq, "$entry_to_town_forbidden", 0), (eq, "$sneaked_into_town", 1),
    (party_slot_ge, "$current_town", slot_town_elder, 1)]),
  ("village", "village_center"): ("str_coop_v57_elder", [
    (party_slot_eq, "$current_town", slot_village_state, svs_normal), (neg|party_slot_ge, "$current_town", slot_village_infested_by_bandits, 1),
    (party_slot_ge, "$current_town", slot_town_elder, 1)]),
}

_DROP_CALLS = frozenset("""music_set_situation_with_culture let_nearby_parties_join_current_battle
calculate_battle_advantage calculate_renown_value set_parties_around_player_ignore_player
setup_random_scene update_all_notes""".split())
_SCENE_CALLS = frozenset("""enter_court enter_dungeon setup_meet_lady setup_party_meeting setup_troop_meeting
setup_random_scene start_training_at_training_ground""".split())
_SCENE_OPS = frozenset([
  jump_to_scene, set_jump_mission, change_screen_mission, start_encounter, change_screen_trade,
  change_screen_exchange_members, change_screen_give_members, start_presentation, start_mission_conversation,
  change_screen_map_conversation, change_screen_notes, change_screen_view_character, change_screen_equip_other,
  change_screen_trade_prisoners, change_screen_exchange_with_party,
])
_STRIP_OPS = frozenset([
  jump_to_scene, set_jump_mission, change_screen_mission, modify_visitors_at_site, reset_visitors, set_visitor,
  set_jump_entry, set_party_battle_mode, set_battle_advantage, scene_set_slot, mission_tpl_entry_set_override_flags,
  play_track, play_cue_track, stop_all_sounds, music_set_situation, music_set_culture, set_camera_follow_party,
  select_enemy, set_passage_menu, leave_encounter, change_screen_map_conversation, start_presentation, set_game_menu_tableau_mesh,
])
_REST = (rest_for_hours, rest_for_hours_interactive)
_RETURN = (change_screen_return, change_screen_map)
_SPECIAL = frozenset(_REST + _RETURN + (jump_to_menu, change_screen_loot, set_background_mesh))
_LHS = frozenset(list(lhs_operations) + list(global_lhs_operations))

# Menulerde yazilan ama oyuncuya ozel olmayan veya her adimda yeniden kurulan degiskenler.
_WORLD_OK = frozenset("""$cheat_mode $temp $g_prison_heroes $g_move_heroes $g_main_ship_party $no_soldiers_left
$g_recalculate_ais
$g_encountered_party_template
$g_training_ground_training_success_ratio $g_training_ground_training_num_enemies
$g_training_ground_training_hardness""".split())


def _code(entry):
  return _dlg._opcode(entry)


def _is_op(entry):
  return isinstance(entry, (tuple, list)) and len(entry) > 0


def _tuples(block):
  """(change_screen_return) without a comma is a plain number in the Native source."""
  return [(entry,) if isinstance(entry, _dlg._ints) else entry for entry in block]


def _script(entry):
  if _is_op(entry) and _code(entry) == call_script and isinstance(entry[1], _dlg._basestr):
    return entry[1][7:]
  return None


_cache = {}


# v41. Menus that only the server has: the player sees them through the bridge like all others. Their numbers start at _OWN.
_OWN = 1000


def _own_menus():
  from module_coop_v41 import coop_v41_server_menus
  return coop_v41_server_menus


def _mine_only(block):
  """The companions of this player, not those of his friends."""
  out = []
  for entry in block:
    out.append(entry)
    if _is_op(entry) and tuple(entry) == (try_for_range, ":companion", companions_begin, companions_end):
      out += [(party_get_slot, ":coop_uid", "p_main_party", slot_party_coop_owner_uid),
              (troop_slot_eq, ":companion", slot_troop_coop_owner_uid, ":coop_uid")]
  assert len(out) == len(block) + 2
  return out


def _patched(menu):
  """Native menus with one line changed for the bridge."""
  menu = list(menu)
  if menu[0] == "reports":
    menu[5] = [(o[0], o[1], o[2], [(jump_to_menu, "mnu_coop_budget")]) if o[0] == "view_weekly_budget_report" else o for o in menu[5]]
  elif menu[0] == "simple_encounter": # v49: who left the battle with Tab attacks again or surrenders
    menu[4] = list(menu[4]) + [(try_begin,), (party_slot_eq, "p_main_party", slot_party_coop_fled_hard, 1), (assign, "$cant_leave_encounter", 1), (try_end,)]
  elif menu[0] == "garden":
    menu[5] = [(o[0], o[1], o[2], [(troop_set_slot, "$love_interest_in_town", slot_lady_last_suitor, "trp_player"),
                                   (assign, "$g_coop_mnu_act", coop_menu_act_lady), (change_screen_return,)])
               if any(_script(e) == "setup_meet_lady" for e in _tuples(o[3])) else o for o in menu[5]]
  elif menu[0] == "castle_besiege":
    change = {"siege_request_meeting": [(assign, "$cant_talk_to_enemy", 1), (assign, "$g_enemy_surrenders", 0), (assign, "$g_castle_left_to_player", 0),
                                        (assign, "$g_coop_mnu_act", coop_menu_act_parley), (change_screen_return,)],
              "attack_stay_back": [(assign, "$cant_talk_to_enemy", 0), (assign, "$g_coop_mnu_act", coop_menu_act_siege_auto), (change_screen_return,)]}
    menu[5] = [(o[0], o[1], o[2], change.get(o[0], o[3])) for o in menu[5]]
  elif menu[0] == "training_ground_training_result":
    ratio, count, hard = ["$g_training_ground_training_" + n for n in ("success_ratio", "num_enemies", "hardness")]
    menu[4] = [
      (party_get_slot, ratio, "p_main_party", slot_party_coop_spar_ratio), (assign, "$g_mt_mode", ctm_melee),
      (party_get_slot, count, "p_main_party", slot_party_coop_spar_n), (party_get_slot, ":spar", "p_main_party", slot_party_coop_spar_troop),
      (try_for_range, ":i", 0, count), (troop_set_slot, "trp_temp_array_a", ":i", ":spar"), (try_end,),
      # Native hardness of men of one kind
      (store_character_level, hard, ":spar"), (val_add, hard, 10), (val_mul, hard, hard), (val_mul, hard, count),
      (store_add, ":much", count, 4), (val_mul, hard, ":much"), (val_div, hard, 2400),
      (party_set_slot, "p_main_party", slot_party_coop_spar_n, 0), (party_set_slot, "p_main_party", slot_party_coop_spar_ratio, 0),
    ] + list(menu[4])
    menu[5] = [(o[0], o[1], o[2], [(jump_to_menu, "mnu_coop_training")]) for o in menu[5]]
  elif menu[0] == "castle_outside": # whoever is in the town in disguise finds it open when he comes back from the streets
    menu[4] = list(menu[4]) + [(try_begin,), (call_script, "script_cf_coop_sneaked", "p_main_party", "$g_encountered_party"),
                               (assign, "$sneaked_into_town", 1), (jump_to_menu, "mnu_town"), (try_end,)]
  elif menu[0] in ("sneak_into_town_suceeded", "sneak_into_town_caught_dispersed_guards"):
    menu[5] = [(o[0], o[1], o[2], [(call_script, "script_coop_sneak_in", "p_main_party", "$g_encountered_party")] + list(o[3])) for o in menu[5]]
  elif menu[0] == "captivity_rescue_lord_taken_prisoner":
    menu[4] = [(assign, "$capturer_party", "$g_encountered_party")] + list(menu[4])
  elif menu[0] == "town":
    menu[5] = [(o[0], o[1], o[2], [(party_set_slot, "p_main_party", slot_party_coop_sneak, 0), (party_set_slot, "p_main_party", slot_party_coop_brawl, 0)] + list(o[3])) + tuple(o[4:])
               if o[0] == "town_leave" else o for o in menu[5]]
  elif menu[0] == "minister_confirm": # the kingdom is named in the camp menu
    menu[5] = [(o[0], o[1], o[2], [(change_screen_return,)]) for o in menu[5]]
  elif menu[0] == "morale_report": # each player has soldiers of his own
    menu[4] = [e for o in _tuples(menu[4]) for e in (
      [(store_sub, ":mood", ":kingdom_no", npc_kingdoms_begin), (val_add, ":mood", slot_party_coop_fac_mood),
       (party_get_slot, o[1], "p_main_party", ":mood")] if _is_op(o) and _code(o) == faction_get_slot and o[3] == slot_faction_morale_of_player_troops else [o])]
  elif menu[0] == "character_report":
    menu[4] = [(party_get_slot, "$g_player_reading_book", "p_main_party", slot_party_coop_book_item)] + list(menu[4])
  elif menu[0] == "companion_report":
    menu[4] = _mine_only(_tuples(menu[4]))
  return tuple(menu)


def _collect():
  """Bridged menus: {name: (index, menu)} in Native order."""
  if "menus" in _cache:
    return _cache["menus"]
  from module_game_menus import coop_native_menus
  source = dict((i, _patched(m)) for i, m in enumerate(coop_native_menus))
  source.update((_OWN + i, m) for i, m in enumerate(_own_menus()))
  index = {}
  for i in sorted(source):
    index[source[i][0]] = i
  found = set()
  stack = list(_ROOTS) + [m[0] for m in _own_menus()]
  while stack:
    name = stack.pop()
    if name in found or name in _SKIP or name not in index:
      assert name in found or name in _SKIP, name
      continue
    found.add(name)
    menu = source[index[name]]
    blocks = [menu[4]] + [o[3] for o in menu[5] if not _hidden(name, o) and (name, o[0]) not in _CLIENT]
    for block in blocks:
      for entry in block:
        if _is_op(entry):
          stack += [a[4:] for a in entry[1:] if isinstance(a, _dlg._basestr) and a.startswith("mnu_")]
  _cache["menus"] = dict((n, (index[n], source[index[n]])) for n in found)
  return _cache["menus"]


def _hidden(name, option):
  if (name, option[0]) in _CLIENT or (name, option[0]) in _FIGHT:
    return False
  return (option[0] in _HIDE or "cheat" in option[0] or option[0].startswith("coop_") or option[2].startswith("{!}"))


def _blocked(block):
  """A 3D scene or screen without a Co-op counterpart."""
  for entry in _tuples(block):
    if _is_op(entry) and (_code(entry) in _SCENE_OPS or _script(entry) in _SCENE_CALLS):
      return True
  return False


# fac_player_* relations: the faction the party really belongs to (own kingdom or the king he serves).
def _faction(value):
  return "$g_coop_mnu_fac" if value in ("fac_player_faction", "fac_player_supporters_faction") else value


def _prepare(block, names, renamed, menu=None, fight=0):
  """Replace what a menu tells the engine by what the bridge does. The rest goes through the dialogue transform."""
  own = dict(("mnu_" + m[0], _OWN + i) for i, m in enumerate(_own_menus()))
  block = [tuple(own.get(a, a) if isinstance(a, _dlg._basestr) else a for a in o) if _is_op(o) else o for o in _tuples(block)]
  out = []
  for entry in _tuples(block):
    code = _code(entry)
    args = list(entry[1:])
    call = _script(entry)
    if menu in _ENCOUNTERS and ((call in _SCENE_CALLS) or code in (
        party_quick_attach_to_current_battle, party_set_next_battle_simulation_time)):
      out.append(_dlg._NOOP)  # nobody is attached on the map, every joining party goes into the battle itself
      continue
    if menu == "simple_encounter" and call == "party_count_members_with_full_health" and args[1] in (
        "p_main_party_backup", "p_encountered_party_backup"):
      # One world, many encounters: the size before the battle is kept for each player (module_coop_battle.py).
      out.append((entry[0], "script_coop_back_count", "p_main_party", int(args[1] == "p_encountered_party_backup")))
      continue
    if menu in _ENCOUNTERS and code == jump_to_menu and args[0] in ("mnu_total_victory", "mnu_total_defeat"):
      # Only a surrender leads here: a fought battle reports through the result screen.
      act = coop_menu_act_surrender if args[0] == "mnu_total_defeat" else 0
      out += [(assign, "$g_coop_mnu_act", act), (assign, "$g_coop_mnu_next", -2)]
      if menu == "simple_encounter" and not act:
        out += [(try_begin), (eq, "$g_enemy_surrenders", 1), (assign, "$g_coop_mnu_act", coop_menu_act_yield), (try_end)]
      continue
    if call == "add_notification_menu":
      out.append((call_script, "script_coop_note_own", args[1], args[2], args[3]))
      continue
    if menu == "life" and code == jump_to_menu:
      out.append((call_script, "script_coop_note_own", args[0], 0, 0) if args[0][4:] in names else _dlg._NOOP)
      continue
    if call == "cf_enter_center_location_bandit_check":
      out.append((eq, 0, 1))  # night ambush needs a private 3D scene
    elif call is not None and (call in _DROP_CALLS or call.startswith("coop_client_") or
                               (menu == "village_infestation_removed" and call == "party_give_xp_and_gold")):
      out.append(_dlg._NOOP)
    elif call in renamed:
      out.append(tuple([entry[0], "script_" + renamed[call]] + args[1:]))
    elif menu == "castle_besiege" and code == jump_to_menu and args[0] == "mnu_total_victory":
      # Nobody left on the walls. After an assault the battle result hands the place over.
      out += [(assign, "$g_coop_mnu_act", coop_menu_act_walk_in), (assign, "$g_coop_mnu_next", -2)]
    elif code == jump_to_menu:
      target = args[0]
      if target == "mnu_enter_your_own_castle":
        target = "mnu_town"  # Native only shows a greeting there
      known = not isinstance(target, _dlg._basestr) or not target.startswith("mnu_") or target[4:] in names
      if not known:
        out.append(_dlg._NOOP)
      else:
        out.append((assign, "$g_next_menu" if fight else "$g_coop_mnu_next", target))
    elif code in _RETURN:
      out.append(_dlg._NOOP if fight else (assign, "$g_coop_mnu_next", -2))
    elif code in _REST:
      out += [(assign, "$g_coop_mnu_rest", args[0]),
              (assign, "$g_coop_mnu_rest_free", 1 if code == rest_for_hours_interactive else 0)]
    elif code == set_background_mesh:
      out.append((assign, "$g_coop_mnu_mesh", args[0]))
    elif code == change_screen_loot:
      out.append((call_script, "script_coop_mnu_take_loot", args[0]))
    elif code == set_visitors:
      if fight:
        side = "a" if args[0] == 2 else "e"
        out += [(assign, "$g_coop_mnu_%st" % side, args[1]), (assign, "$g_coop_mnu_%sn" % side, args[2])]
      else:
        out.append(_dlg._NOOP)
    elif code in _STRIP_OPS or code in (change_screen_trade, change_screen_exchange_members):
      out.append(_dlg._NOOP)
    elif code == get_achievement_stat:
      out.append((assign, args[0], 0))
    elif code == remove_troops_from_prisoners:
      out.append((party_remove_prisoners, "p_main_party", args[0], args[1]))
    elif code == store_relation:
      out.append((entry[0], args[0], _faction(args[1]), _faction(args[2])))
    elif code == party_get_slot and args[1] == slot_village_bound_center:
      out.append((entry[0], args[0], args[2], args[1]))  # Native passes these two the wrong way round
      # A castle produces and buys nothing: with it the plunder of its villages divides by 0.
      out += [(try_begin,), (is_between, args[0], castles_begin, castles_end),
              (party_get_slot, args[0], args[2], slot_village_market_town), (try_end,)]
    elif menu == "castle_outside" and code == check_quest_active and args[0] in ("qst_escort_lady", "qst_kidnapped_girl"):
      out.append((eq, 0, 1))  # arrival talk needs a private 3D scene
    else:
      out.append(entry)
  return out


def coop_menu_strings():
  a = _dlg._analyze()
  texts = []
  menus = _collect()
  for name in sorted(menus, key=lambda n: menus[n][0]):
    index, menu = menus[name]
    texts.append(("coop_mt_%d" % index, menu[2]))
    for k, text, _ in _options(name, menu):
      texts.append(("coop_mt_%d_%d" % (index, k), text))
  used_s, used_r = _dlg._text_regs([t for _, t in texts])
  taken = set([a["name_sreg"], a["out_sreg"], a["msg_sreg"]])
  if used_s & taken or a["gender_reg"] in used_r:
    raise Exception("COOP: menu yazisi koprunun yazmacini kullaniyor")
  return [(key, _dlg._clean_text(text, a["name_sreg"], a["gender_reg"])) for key, text in texts]


def _options(name, menu):
  """[(sequence, text, Native option or Co-op extra)] without the hidden ones."""
  native = [(k, o[2], o) for k, o in enumerate(menu[5])]
  extra = [(len(native) + k, e[1], e) for k, e in enumerate(_EXTRA.get(name, []))]
  rows = native[:-1] + extra + native[-1:]
  shown = []
  for k, text, option in rows:
    if len(option) == 4 and option in _EXTRA.get(name, []):
      shown.append((k, text, option))
      continue
    if _hidden(name, option):
      continue
    if (name, option[0]) not in _CLIENT and (name, option[0]) not in _FIGHT and _blocked(option[3]):
      hidden = _cache.setdefault("blocked", set())
      hidden.add("%s.%s" % (name, option[0]))
      continue
    shown.append((k, text, option))
  assert len(rows) < _OPT, name
  return shown


def _hourly():
  """The two Native hourly triggers behind 'train the peasants' and 'collect taxes'."""
  from module_simple_triggers import simple_triggers
  found = []
  for flag in ("$qst_train_peasants_against_bandits_currently_training", "$qst_collect_taxes_currently_collecting"):
    blocks = [t[1] for t in simple_triggers if any(_is_op(o) and tuple(o) == (eq, flag, 1) for o in t[1])]
    assert len(blocks) == 1, flag
    found.append([o for o in _tuples(blocks[0])
                  if _code(o) not in (multiplayer_is_campaign, multiplayer_is_server, map_free)])
  return found


def coop_menu_scripts(all_scripts):
  a = _dlg._analyze()
  NS, OS, MS = a["name_sreg"], a["out_sreg"], a["msg_sreg"]
  menus = _collect()
  names = frozenset(menus)
  script_map = dict((s[0], s[1]) for s in all_scripts)
  dialog_dup = frozenset(n for n in script_map if _dlg._dup_name(n) in script_map and not n.startswith("coop_"))
  hourly = _hourly()

  blocks = []
  for name in names:
    menu = menus[name][1]
    blocks.append(menu[4])
    for _, _, option in _options(name, menu):
      if len(option) == 4 and option in _EXTRA.get(name, []):
        continue
      blocks.append(option[1])
      if (name, option[0]) not in _CLIENT:
        blocks.append(option[3])
  blocks += hourly
  life = [block for _, block in _life.life_blocks()]
  events = _life.event_blocks()
  blocks += life + [block for _, block in events]

  ignore = _DROP_CALLS | _SCENE_CALLS | frozenset(["cf_enter_center_location_bandit_check"])
  closure = set()
  stack = [c for b in blocks for c in _dlg._calls(b)]
  while stack:
    n = stack.pop()
    if n in closure or n in ignore or n in dialog_dup or n.startswith("coop_") or n.startswith("cf_coop_"):
      continue
    assert n in script_map, n
    closure.add(n)
    stack.extend(_dlg._calls(script_map[n]))
  copied = set(n for n in closure if _dlg._refs_player(script_map[n]) or
               any(_code(o) in _SPECIAL or "fac_player_supporters_faction" in o[1:] for o in _tuples(script_map[n])))
  changed = True
  while changed:
    changed = False
    for n in closure - copied:
      if _dlg._calls(script_map[n]) & (copied | dialog_dup):
        copied.add(n)
        changed = True
  renamed = dict((n, "cf_coop_mx_" + n[3:] if n.startswith("cf_") else "coop_mx_" + n) for n in copied)

  out = []

  def convert(block, menu=None, fight=0):
    return _dlg._transform_block(_prepare(block, names, renamed, menu, fight), dialog_dup, False, MS)

  for n in sorted(copied):
    out.append((renamed[n], convert(script_map[n])))

  fresh = {
    "simple_encounter": [
      (try_begin,), (eq, "$new_encounter", 1), (assign, "$g_player_surrenders", 0),
      (party_is_active, "$g_encountered_party"),
      (party_get_template_id, "$g_encountered_party_template", "$g_encountered_party"), (try_end,)],
    "join_battle": [
      (try_begin,),
      (this_or_next|le, "$g_ally_party", 0), (this_or_next|neg|party_is_active, "$g_ally_party"),
      (this_or_next|le, "$g_enemy_party", 0), (neg|party_is_active, "$g_enemy_party"),
      (assign, "$g_leave_encounter", 1), (assign, "$g_coop_mnu_next", -2), (try_end,)],
  }
  entries, options, results = {}, {}, {}
  hidden = []
  for name in sorted(names, key=lambda n: menus[n][0]):
    index, menu = menus[name]
    out.append(("coop_me_%d" % index, convert(fresh.get(name, []) + _tuples(menu[4]), name)))
    entries[index] = True
    body = []
    for k, _, option in _options(name, menu):
      e = index * _OPT + k
      action, arg = 0, 0
      if len(option) == 4 and option in _EXTRA.get(name, []):
        condition, action, arg = convert(option[0], name), option[2], option[3]
        if action == coop_menu_do_server:
          out.append(("coop_mk_%d" % e, [(assign, "$g_coop_mnu_act", arg)]))
          results[e] = True
          action, arg = 0, 0
      else:
        condition = convert(_tuples(option[1]) + _AND.get((name, option[0]), []), name)
        key = (name, option[0])
        if key in _CLIENT:
          action, arg = _CLIENT[key]
          if action == coop_menu_do_cheat:
            condition = []
        else:
          fight = _FIGHT.get(key, 0)
          result = convert(option[3], name, fight)
          if fight:
            result = [(assign, "$g_coop_mnu_" + v, 0) for v in ("et", "en", "at", "an")] + result + [
              (assign, "$g_coop_mnu_act", fight)]
          if result:
            out.append(("coop_mk_%d" % e, result))
            results[e] = True
      if condition:
        out.append(("coop_mc_%d" % e, condition))
      body += [(try_begin,)] + ([(call_script, "script_coop_mc_%d" % e)] if condition else []) + ([(assign, ":cheat_ok", 0),
        (try_begin,), (party_slot_eq, "p_main_party", slot_party_coop_world_test_mode, 1), (assign, ":cheat_ok", 1),
        (else_try,), (eq, "$g_coop_rule_cheats", 2), (assign, ":cheat_ok", 1),
        (else_try,), (eq, "$g_coop_rule_cheats", 1), (eq, "$g_coop_dlg_pp", "$g_coop_host_party"), (assign, ":cheat_ok", 1),
        (try_end,), (eq, ":cheat_ok", 1)] if action == coop_menu_do_cheat else []) + [
        (call_script, "script_coop_dlg_prep"),
        (str_store_string, OS, "str_coop_mt_%d_%d" % (index, k)),
        (call_script, "script_coop_mnu_add_opt", e, action, arg),
        (try_end,)]
      if len(option) != 4 and (name, option[0]) in _SPEAK:
        # v57. In the tree itself, so that no script or string changes its number.
        text, check = _SPEAK[name, option[0]]
        spoken = index * _OPT + len(menu[5]) + len(_EXTRA.get(name, []))
        results[spoken] = [(assign, "$g_coop_mnu_act", coop_menu_act_elder)]
        body += [(try_begin,)] + convert(check, name) + [(call_script, "script_coop_dlg_prep"),
          (str_store_string, OS, text), (call_script, "script_coop_mnu_add_opt", spoken, 0, 0), (try_end,)]
    if name == "camp_action":
      # Inline an extra option without moving any existing script or string IDs.
      body += [(try_begin,),
        (troop_get_slot, ":own", "$g_coop_dlg_pt", slot_troop_coop_own_kingdom_fac),
        (is_between, ":own", coop_kingdoms_begin, coop_kingdoms_end),
        (faction_slot_eq, ":own", slot_faction_state, sfs_active),
        (faction_slot_eq, ":own", slot_faction_leader, "$g_coop_dlg_pt"),
        (str_store_string, OS, "str_coop_profile_rename"),
        (call_script, "script_coop_mnu_add_opt", index * _OPT + len(menu[5]) + len(_EXTRA[name]), coop_menu_do_rename, 0),
        (try_end,)]
    if name == "camp":
      # v38. Two answers of co-op. Their results stand in the tree itself, so that no script changes its number.
      for extra, (check, text, act) in enumerate((("cf_coop_camp_prisoner", "str_coop_v38_prisoner", coop_menu_act_prisoner),
                                                  ("cf_coop_camp_king", "str_coop_v38_oath", coop_menu_act_oath))):
        e = index * _OPT + len(menu[5]) + len(_EXTRA.get(name, [])) + extra
        results[e] = [(assign, "$g_coop_mnu_act", act)]
        body += [(try_begin,),
          (call_script, "script_" + check, "$g_coop_dlg_pp"),
          (str_store_party_name, s1, reg0),
          (str_store_string, OS, text),
          (call_script, "script_coop_mnu_add_opt", e, 0, 0),
          (try_end,)]
    if name == "camp":
      # v39. Equipment and skills of the companions, on the client. Since v41 he speaks with them in the party window
      # as in Native. The old way stays in test worlds until that talk has been tried in the game.
      body += [(try_begin,),
        (party_slot_eq, "p_main_party", slot_party_coop_world_test_mode, 1),
        (assign, ":friends", 0),
        (party_get_num_companion_stacks, ":n", "$g_coop_dlg_pp"),
        (try_for_range, ":i", 0, ":n"),
          (party_stack_get_troop_id, ":troop", "$g_coop_dlg_pp", ":i"),
          (is_between, ":troop", companions_begin, companions_end),
          (assign, ":friends", 1),
        (try_end,),
        (eq, ":friends", 1),
        (str_store_string, OS, "str_coop_v39_friends"),
        (call_script, "script_coop_mnu_add_opt", index * _OPT + len(menu[5]) + len(_EXTRA.get(name, [])) + 2, coop_menu_do_friends, 0),
        (try_end,)]
      # COOP v54: Host-only in-game time control options inside Camp menu (in addition to Ctrl+P / Ctrl+- / Ctrl++ / Ctrl+0)
      e_pause = index * _OPT + len(menu[5]) + len(_EXTRA.get(name, [])) + 3
      e_speed = index * _OPT + len(menu[5]) + len(_EXTRA.get(name, [])) + 4
      results[e_pause] = [
        (try_begin,),
          (eq, "$g_coop_dlg_pp", "$g_coop_host_party"),
          (eq, "$g_coop_world_activated", 1),
          (try_begin,),
            (eq, "$g_coop_world_paused", 0),
            (assign, "$g_coop_world_paused", 1),
            (get_campaign_time, "$g_coop_pause_time"),
            (set_fixed_point_multiplier, 100),
            (try_for_parties, ":pp"),
              (gt, ":pp", 0), (party_is_active, ":pp"),
              (neg|is_between, ":pp", centers_begin, centers_end),
              (party_get_position, pos61, ":pp"),
              (position_get_x, ":px", pos61), (position_get_y, ":py", pos61),
              (party_set_slot, ":pp", slot_party_coop_pause_x, ":px"),
              (party_set_slot, ":pp", slot_party_coop_pause_y, ":py"),
            (try_end,),
            (str_store_string, s60, "@[COOP] PAUSE_STATE: 1"),
            (call_script, "script_coop_server_log"),
            (str_store_string, s61, "@[TIME] The host paused the campaign map."),
          (else_try,),
            (assign, "$g_coop_world_paused", 0),
            (get_campaign_time, "$g_coop_time_last"),
            (assign, "$g_coop_time_rem", 0),
            (str_store_string, s60, "@[COOP] PAUSE_STATE: 0"),
            (call_script, "script_coop_server_log"),
            (str_store_string, s61, "@[TIME] The host resumed the campaign map."),
          (try_end,),
          (try_for_players, ":pl", 1), (player_is_active, ":pl"), (call_script, "script_coop_server_notice", ":pl"), (try_end,),
        (try_end,),
        (assign, "$g_coop_mnu_jump", index),
      ]
      results[e_speed] = [
        (try_begin,),
          (eq, "$g_coop_dlg_pp", "$g_coop_host_party"),
          (eq, "$g_coop_world_activated", 1),
          (assign, ":spd", "$g_coop_rule_time_speed"),
          (try_begin,), (le, ":spd", 0), (assign, ":spd", 100), (try_end,),
          (val_add, ":spd", 50),
          (try_begin,), (gt, ":spd", 200), (assign, ":spd", 50), (try_end,),
          (assign, "$g_coop_rule_time_speed", ":spd"),
          (get_campaign_time, "$g_coop_time_last"),
          (assign, "$g_coop_time_rem", 0),
          (assign, reg1, ":spd"),
          (str_store_string, s60, "@[COOP] TIME_SPEED: {reg1}"),
          (call_script, "script_coop_server_log"),
          (str_store_string, s61, "@[TIME] The calendar runs at {reg1}%. The parties keep their pace."),
          (try_for_players, ":pl", 1), (player_is_active, ":pl"), (call_script, "script_coop_server_notice", ":pl"), (try_end,),
        (try_end,),
        (assign, "$g_coop_mnu_jump", index),
      ]
      body += [
        (try_begin,),
          (eq, "$g_coop_dlg_pp", "$g_coop_host_party"),
          (try_begin,),
            (eq, "$g_coop_world_paused", 1),
            (str_store_string, OS, "@Host: Resume campaign map (Ctrl+P)."),
          (else_try,),
            (str_store_string, OS, "@Host: Pause campaign map (Ctrl+P)."),
          (try_end,),
          (call_script, "script_coop_mnu_add_opt", e_pause, 0, 0),
          (assign, ":cur_spd", "$g_coop_rule_time_speed"),
          (try_begin,), (le, ":cur_spd", 0), (assign, ":cur_spd", 100), (try_end,),
          (store_add, ":nxt_spd", ":cur_spd", 50),
          (try_begin,), (gt, ":nxt_spd", 200), (assign, ":nxt_spd", 50), (try_end,),
          (assign, reg1, ":cur_spd"), (assign, reg2, ":nxt_spd"),
          (str_store_string, OS, "@Host: Calendar speed {reg1}% -> {reg2}% (Ctrl+-/+)."),
          (call_script, "script_coop_mnu_add_opt", e_speed, 0, 0),
        (try_end,),
      ]
    if name == "town":
      # v39. The chest of the place, for its lord.
      body += [(try_begin,),
        (is_between, "$current_town", walled_centers_begin, walled_centers_end),
        (party_slot_eq, "$current_town", slot_town_lord, "$g_coop_dlg_pt"),
        (party_slot_eq, "$current_town", slot_center_is_besieged_by, -1),
        (str_store_string, OS, "str_coop_v39_store"),
        (call_script, "script_coop_mnu_add_opt", index * _OPT + len(menu[5]) + len(_EXTRA[name]), coop_menu_do_market, coop_market_store),
        (try_end,)]
    out.append(("coop_mo_%d" % index, [
      (call_script, "script_coop_dlg_prep"),
      (str_store_string, OS, "str_coop_mt_%d" % index),
      (call_script, "script_coop_dlg_push_line"),
    ] + body))
    options[index] = True
  for k, block in enumerate(hourly):
    out.append(("cf_coop_mh_%d" % k, convert(block)))
  for k, block in enumerate(life):
    out.append(("cf_coop_life_%d" % k, convert(block, "life")))
  for name, block in events:
    out.append(("cf_coop_event_" + name, convert(block, "life")))

  # Every menu variable must have an owner: the player, the dialogue bridge or the world on purpose.
  written = set()
  for entry in out:
    _dlg._globals_written(entry[1], written)
  owned = frozenset(COOP_MENU_GLOBALS + _dlg.COOP_DLG_PLAYER_GLOBALS + _dlg.COOP_DLG_CTX_GLOBALS) | \
      frozenset(coop_ctx_native_globals) | frozenset(_dlg._cache["scratch"]) | _WORLD_OK
  direct = set()
  for block in blocks:
    _dlg._globals_written(block, direct)
  loose = sorted(g for g in direct if g not in owned and not g.startswith("$g_coop_") and g in written)
  if loose:
    raise Exception("COOP: sahipsiz menu degiskeni: " + " ".join(loose))

  out.append(("coop_mnu_de", [(store_script_param, ":m", 1), (assign, "$g_coop_mnu_known", 0)] + _dlg._tree(
    list(entries), ":m", lambda k: [(assign, "$g_coop_mnu_known", 1), (call_script, "script_coop_me_%d" % k)])))
  out.append(("coop_mnu_do", [(store_script_param, ":m", 1)] + _dlg._tree(
    list(options), ":m", lambda k: [(call_script, "script_coop_mo_%d" % k)])))
  out.append(("coop_mnu_dk", [(store_script_param, ":e", 1)] + _dlg._tree(
    list(results), ":e", lambda k: results[k] if isinstance(results[k], list) else [(call_script, "script_coop_mk_%d" % k)])))
  out += _bridge_scripts(a, menus)
  blocked = sorted(_cache.get("blocked", ()))
  print("[COOP] Menu koprusu: %d menu, %d secenek, %d kopya betik, karsiligi olmadigi icin gizlenen: %s" % (
    len(names), sum(len(_options(n, menus[n][1])) for n in names), len(copied),
    " ".join(sorted(set(blocked) | set("%s.%s" % (n, o[0]) for n in names for o in menus[n][1][5]
                                       if o[0] in _HIDE))) or "-"))
  return [_dlg._explicit_call_script(entry) for entry in out]


def _glob(name):
  return coop_menu_glob_slot(name)


def _send(kind, fields):
  return [
    (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
    (multiplayer_message_put_int, coop_msg_reg, kind, 4),
  ] + fields + [
    (multiplayer_send_composite_message_to_player, ":player", coop_ev_s2c_native_menu, coop_msg_reg),
  ]


def _int(value, bits):
  return (multiplayer_message_put_int, coop_msg_reg, value, bits)


def _owned_party(player=":player"):
  return [
    (multiplayer_is_server,), (multiplayer_is_campaign,),
    (call_script, "script_cf_coop_player_owns_party", player),
    (player_get_party_id, ":pp", player),
    (player_get_troop_id, ":pt", player),
    (party_is_active, ":pp"),
  ]


def _bridge_scripts(a, menus):
  OS, MS = a["out_sreg"], a["msg_sreg"]
  scratch = frozenset(_dlg._cache["scratch"])
  player_end = [(store_add, ":end", "p_coop_player_00", coop_max_players)]
  rows = [(k, g) for k, g in enumerate(COOP_MENU_GLOBALS) if g not in scratch]
  assert len(COOP_MENU_GLOBALS) <= coop_menu_glob_max
  assert slot_party_coop_mnu_world - slot_party_coop_mnu_glob >= coop_menu_glob_max
  mid = dict((n, "mnu_" + n) for n in menus)

  def guarded(ops):
    return [(store_script_param, ":pp", 1)] + player_end + [
      (try_begin,), (is_between, ":pp", "p_coop_player_00", ":end")] + ops + [(try_end,)]

  out = [
    # ---- menu variables of the player (called by the dialogue context as well)
    ("coop_mnu_glob_in", guarded(
      [(party_set_slot, ":pp", slot_party_coop_mnu_world + k, g) for k, g in rows] + [
      (try_begin,),
        (party_slot_eq, ":pp", slot_party_coop_mnu_seeded, 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_seeded, 1),
      ] + [(party_set_slot, ":pp", slot_party_coop_mnu_glob + k, g) for k, g in rows] + [
      (else_try,)] + [(party_get_slot, g, ":pp", slot_party_coop_mnu_glob + k) for k, g in rows] + [
      (try_end,)])),
    ("coop_mnu_glob_save", guarded(
      [(party_set_slot, ":pp", slot_party_coop_mnu_glob + k, g) for k, g in rows])),
    ("coop_mnu_glob_out", guarded(
      [(party_get_slot, g, ":pp", slot_party_coop_mnu_world + k) for k, g in rows])),

    ("coop_mnu_add_opt", [
      (store_script_param, ":e", 1),
      (store_script_param, ":action", 2),
      (store_script_param, ":arg", 3),
      (party_get_slot, ":n", "$g_coop_dlg_pp", slot_party_coop_mnu_nopts),
      (try_begin,),
        (lt, ":n", _MAX),
        (store_add, ":s", slot_party_coop_mnu_opt_e, ":n"), (party_set_slot, "$g_coop_dlg_pp", ":s", ":e"),
        (store_add, ":s", slot_party_coop_mnu_opt_c, ":n"), (party_set_slot, "$g_coop_dlg_pp", ":s", ":action"),
        (store_add, ":s", slot_party_coop_mnu_opt_a, ":n"), (party_set_slot, "$g_coop_dlg_pp", ":s", ":arg"),
        (val_add, ":n", 1),
        (party_set_slot, "$g_coop_dlg_pp", slot_party_coop_mnu_nopts, ":n"),
        (lua_set_top, 0), (lua_push_str, OS), (lua_call, "@coop_dlg_add_opt", 1), (lua_set_top, 0),
      (try_end,),
    ]),

    # Native opens the loot screen here. The items go straight into the bags, the rest stays where it was.
    ("coop_mnu_take_loot", [
      (store_script_param, ":from", 1),
      (assign, ":took", 0), (assign, ":left", 0),
      (try_begin,),
        (gt, ":from", 0),
        (neq, ":from", "$g_coop_dlg_pt"),
        (troop_get_inventory_capacity, ":cap", ":from"),
        (try_for_range, ":slot", 10, ":cap"),
          (troop_get_inventory_slot, ":item", ":from", ":slot"),
          (gt, ":item", 0),
          (store_free_inventory_capacity, ":free", "$g_coop_dlg_pt"),
          (try_begin,),
            (gt, ":free", 0),
            (troop_get_inventory_slot_modifier, ":modifier", ":from", ":slot"),
            (troop_add_item, "$g_coop_dlg_pt", ":item", ":modifier"),
            (troop_set_inventory_slot, ":from", ":slot", -1),
            (val_add, ":took", 1),
          (else_try,),
            (val_add, ":left", 1),
          (try_end,),
        (try_end,),
      (try_end,),
      # COOP v54: if village plunder generation produced zero items, fall back to direct raid goods so raids always drop loot
      (try_begin,),
        (eq, ":took", 0), (eq, ":left", 0),
        (eq, ":from", "trp_temp_troop"),
        (is_between, "$current_town", villages_begin, villages_end),
        (call_script, "script_coop_raid_loot_goods", "$g_coop_dlg_pt", "$current_town"),
        (assign, ":took", reg0),
      (try_end,),
      (assign, reg58, ":took"), (assign, reg59, ":left"),
      (str_store_string, MS, "@Items added to your bags: {reg58}. No room for: {reg59}."),
      (call_script, "script_coop_dlg_msg"),
    ]),

    # Shared Native menu/dialogue context. INPUT: party, 0 = before the step, 1 = after it, village.
    ("coop_mnu_volunteers", [
      (store_script_param, ":pp", 1),
      (store_script_param, ":after", 2),
      (store_script_param, ":center", 3),
      (try_begin,),
        (is_between, ":center", villages_begin, villages_end),
        (store_sub, ":used_slot", ":pp", "p_coop_player_00"),
        (is_between, ":used_slot", 0, coop_max_players),
        (val_add, ":used_slot", slot_party_coop_volunteers_used),
        (try_begin,),
          (eq, ":after", 0),
          (party_get_slot, "$g_coop_mnu_vol", ":center", slot_center_volunteer_troop_amount),
          (party_get_slot, ":used", ":center", ":used_slot"),
          (assign, ":mine", "$g_coop_mnu_vol"),
          (try_begin,),
            (gt, ":mine", 0), (gt, ":used", 0),
            (val_sub, ":mine", ":used"),
            (try_begin,), (le, ":mine", 0), (assign, ":mine", -1), (try_end,),
          (try_end,),
          (assign, "$g_coop_mnu_vol_mine", ":mine"),
          (party_set_slot, ":center", slot_center_volunteer_troop_amount, ":mine"),
        (else_try,),
          (try_begin,),
            (neg|party_slot_eq, ":center", slot_center_volunteer_troop_amount, "$g_coop_mnu_vol_mine"),
            (party_set_slot, ":center", ":used_slot", "$g_coop_mnu_vol"),
          (try_end,),
          (party_set_slot, ":center", slot_center_volunteer_troop_amount, "$g_coop_mnu_vol"),
        (try_end,),
      (try_end,),
    ]),

    # One step of one player. INPUT: player, menu, option (-1 = open the menu, -2 = one hour of waiting)
    ("coop_mnu_step", [
      (store_script_param, ":player", 1),
      (store_script_param, ":menu", 2),
      (store_script_param, ":opt", 3),
      (assign, ":done", 0),
      (assign, ":act", 0),
      (try_begin,),
    ] + _owned_party() + [
        (party_get_slot, ":target", ":pp", slot_party_coop_mnu_target),
        (assign, ":freed_menu", 0),
        (try_begin,),
          (party_slot_ge, ":pp", slot_party_coop_captive, 1),
          (party_get_slot, ":freed_menu", ":pp", slot_party_coop_mnu_active),
        (try_end,),
        (call_script, "script_coop_ctx_load", ":pt"),
        (eq, reg0, 1),
        (assign, ":center", 0),
        (try_begin,), (is_between, ":target", centers_begin, centers_end), (assign, ":center", ":target"), (try_end,),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_pparty, ":pp"),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_troop, 0),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_tparty, ":target"),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_center, ":center"),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_ctx, tc_town_talk),
        (call_script, "script_coop_dlg_ctx_enter", ":pt", 0),
        (assign, "$talk_context", 0),
        (store_faction_of_party, "$g_coop_mnu_fac", ":pp"),
        (call_script, "script_coop_dlg_lua_clear"),
        (assign, "$g_coop_mnu_next", -1),
        (assign, "$g_coop_mnu_rest", -1),
        (assign, "$g_coop_mnu_rest_free", 0),
        (assign, "$g_coop_mnu_act", 0),
        (assign, ":cur", ":menu"),
        (try_begin,),
          (ge, ":opt", 0),
          (call_script, "script_coop_mnu_regs_load", ":pp"),
          (call_script, "script_coop_mnu_dk", ":opt"),
          (try_begin,),
            (gt, "$g_coop_mnu_act", 0), (assign, ":cur", -2),
          (else_try,),
            (neq, "$g_coop_mnu_next", -1), (assign, ":cur", "$g_coop_mnu_next"),
          (else_try,),
            (ge, "$g_coop_mnu_rest", 0), (assign, ":cur", -2),
          (try_end,),
        (else_try,),
          (call_script, "script_coop_dlg_regs_fresh"),
          (eq, ":opt", -2),
          (try_begin,), (call_script, "script_cf_coop_mh_0"), (try_end,),
          (try_begin,), (eq, "$g_coop_mnu_next", -1), (call_script, "script_cf_coop_mh_1"), (try_end,),
          (assign, ":cur", -2),
          (neq, "$g_coop_mnu_next", -1), (assign, ":cur", "$g_coop_mnu_next"),
        (try_end,),
        (assign, ":shown", 0),
        (try_for_range, ":unused", 0, 12),
          (eq, ":shown", 0),
          (ge, ":cur", 0),
          (assign, "$g_coop_mnu_next", -1),
          (assign, "$g_coop_mnu_mesh", 0),
          (call_script, "script_coop_mnu_de", ":cur"),
          (try_begin,),
            (eq, "$g_coop_mnu_known", 0),
            (assign, reg1, ":cur"),
            (str_store_string, s60, "@[COOP] MENU koprude yok: menu={reg1}"),
            (call_script, "script_coop_server_log"),
            (assign, ":cur", -2),
          (else_try,),
            (neq, "$g_coop_mnu_next", -1),
            (assign, ":cur", "$g_coop_mnu_next"),
          (else_try,),
            (party_set_slot, ":pp", slot_party_coop_mnu_nopts, 0),
            (call_script, "script_coop_mnu_do", ":cur"),
            (assign, ":shown", 1),
            (party_slot_eq, ":pp", slot_party_coop_mnu_nopts, 0),
            (str_store_string, OS, "@Continue..."),
            (call_script, "script_coop_mnu_add_opt", -1, 0, 0),
          (try_end,),
        (try_end,),
        (try_begin,), (eq, ":shown", 1), (call_script, "script_coop_mnu_regs_save", ":pp"), (try_end,),

        # Waiting. Only this party waits, the world goes on.
        (try_begin,),
          (eq, "$g_coop_mnu_rest", 0),
          (party_set_slot, ":pp", slot_party_coop_mnu_rest_len, 0),
          (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
        (else_try,),
          (gt, "$g_coop_mnu_rest", 0),
          (party_set_slot, ":pp", slot_party_coop_mnu_rest_len, "$g_coop_mnu_rest"),
          (party_set_slot, ":pp", slot_party_coop_mnu_rest_free, "$g_coop_mnu_rest_free"),
        (try_end,),
        (assign, ":raid", 0),
        (try_begin,),
          (eq, ":shown", 0),
          (party_slot_ge, ":pp", slot_party_coop_mnu_rest_len, 1),
          (try_begin,),
            (gt, "$g_player_raiding_village", 0),
            (assign, ":raid", "$g_player_raiding_village"),
            (party_set_slot, ":pp", slot_party_coop_mnu_rest_len, 0),
          (else_try,),
            (call_script, "script_coop_mnu_rest_arm", ":pp", ":target"),
          (try_end,),
        (try_end,),
        (call_script, "script_coop_mnu_captive_sync", ":pp"),
        (assign, ":act", "$g_coop_mnu_act"),
        (assign, ":mesh", "$g_coop_mnu_mesh"),
        (val_clamp, ":mesh", 0, 65536),
        (assign, ":et", "$g_coop_mnu_et"), (assign, ":en", "$g_coop_mnu_en"),
        (assign, ":at", "$g_coop_mnu_at"), (assign, ":an", "$g_coop_mnu_an"),
        (assign, ":after", "$g_next_menu"),
        (call_script, "script_coop_dlg_ctx_leave", ":pt"),
        (call_script, "script_coop_ctx_save_and_diff", ":pt", ":player"),
        (assign, ":done", 1),
        (try_begin,),
          (party_slot_ge, ":pp", slot_party_coop_captive, 1),
          (party_set_faction, ":pp", "fac_neutral"),
        (try_end,),

        (call_script, "script_coop_mnu_send_notes", ":player"),
        (call_script, "script_coop_mnu_siege_sign", ":pp", ":target"),
        (call_script, "script_coop_warm_siege", ":pp", ":target"),
        (try_begin,),
          (eq, ":shown", 1),
          (try_begin,),
            (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
            (party_slot_eq, ":pp", slot_party_coop_captive, 0),
            (call_script, "script_coop_server_lock_party_pos", ":pp"),
          (try_end,),
          (store_add, ":active", ":cur", 1),
          (party_set_slot, ":pp", slot_party_coop_mnu_active, ":active"),
          (party_set_slot, ":pp", slot_party_coop_mnu_mesh, ":mesh"),
          (call_script, "script_coop_mnu_send", ":player"),
        (else_try,),
          (try_begin,),
            # Set free in this step: the server forgot the menu already, the player still looks at it.
            (gt, ":freed_menu", 0),
            (party_slot_eq, ":pp", slot_party_coop_captive, 0),
            (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
            (party_set_slot, ":pp", slot_party_coop_mnu_active, ":freed_menu"),
            (party_set_slot, ":pp", slot_party_coop_mnu_target, 0),
          (try_end,),
          (call_script, "script_coop_mnu_close", ":player"),
        (try_end,),
        (try_begin,),
          (neq, ":opt", -1),
          (call_script, "script_coop_server_send_party_sync", ":player"),
          (call_script, "script_coop_server_send_char_sync", ":player"),
          (call_script, "script_coop_server_send_inventory", ":player", ":pt"),
          (gt, ":center", 0),
          (call_script, "script_coop_server_broadcast_center", ":center"),
        (try_end,),
        (try_begin,),
          (gt, ":raid", 0),
          (call_script, "script_coop_mnu_raid_start", ":player", ":raid"),
        (try_end,),
      (try_end,),
      (try_begin,),
        (eq, ":done", 1),
        (try_begin,),
          (eq, ":act", coop_menu_act_siege),
          (call_script, "script_coop_mnu_siege_start", ":player", ":target"),
        (else_try,),
          (eq, ":act", coop_menu_act_walk_in),
          (call_script, "script_coop_mnu_walk_in", ":player", ":target"),
        (else_try,),
          (eq, ":act", coop_menu_act_sortie),
          (call_script, "script_coop_mnu_sortie", ":player", ":target"),
        (else_try,),
          (ge, ":act", coop_menu_act_charge),
          (call_script, "script_coop_def_act", ":player", ":act"),
        (else_try,),
          (gt, ":act", 0),
          (assign, "$g_coop_mnu_et", ":et"), (assign, "$g_coop_mnu_en", ":en"),
          (assign, "$g_coop_mnu_at", ":at"), (assign, "$g_coop_mnu_an", ":an"),
          (call_script, "script_coop_mnu_fight_start", ":player", ":act", ":after"),
        (try_end,),
      (try_end,),
      (assign, reg0, ":done"),
    ]),

    # Runs inside the step. The Native auto menu variables say what opens when the waiting ends.
    ("coop_mnu_rest_arm", [
      (store_script_param, ":pp", 1),
      (store_script_param, ":target", 2),
      (party_get_slot, ":hours", ":pp", slot_party_coop_mnu_rest_len),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_len, 0),
      (store_current_hours, ":now"),
      (assign, ":menu", 0),
      (assign, ":where", ":target"),
      (try_begin,),
        (gt, "$auto_menu", 0),
        (store_add, ":menu", "$auto_menu", 1),
      (else_try,),
        (this_or_next|gt, "$auto_enter_town", 0),
        (gt, "$auto_besiege_town", 0),
        (assign, ":where", "$auto_enter_town"),
        (try_begin,),
          (le, ":where", 0),
          (assign, ":where", "$auto_besiege_town"),
          (eq, "$g_siege_force_wait", 0),
          (ge, "$g_siege_method", 1),
          (store_sub, ":ready", "$g_siege_method_finish_hours", ":now"),
          (val_max, ":ready", 0),
          (val_min, ":hours", ":ready"),
        (try_end,),
        (assign, ":menu", mid["castle_outside"]),
        (try_begin,), (party_slot_eq, ":where", slot_party_type, spt_village), (assign, ":menu", mid["village"]), (try_end,),
        (val_add, ":menu", 1),
      (try_end,),
      (assign, "$auto_menu", -1),
      (assign, "$auto_enter_town", 0),
      (assign, "$auto_besiege_town", 0),
      (store_add, ":until", ":now", ":hours"),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_until, ":until"),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_hour, ":now"),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_menu, ":menu"),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_tgt, ":where"),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 1),
      (party_set_ai_behavior, ":pp", ai_bhvr_hold),
      (try_begin,),
        (gt, ":menu", 0),
        (assign, reg58, ":hours"),
        (try_begin,),
          (neq, "$g_player_is_captive", 0),
          (party_set_slot, ":pp", slot_party_coop_captive_menu, ":menu"),
          (str_store_string, MS, "@You are a prisoner. Hours until something changes: {reg58}."),
        (else_try,),
          (lt, ":hours", 200),
          (str_store_string, MS, "@Your party waits here. Hours: {reg58}."),
        (else_try,),
          (str_store_string, MS, "@Your party stays here and works. Ride away to stop."),
        (try_end,),
        (call_script, "script_coop_dlg_msg"),
      (try_end,),
    ]),

    # Runs inside the step: $g_player_is_captive -> party slots, and the way back to freedom.
    ("coop_mnu_captive_sync", [
      (store_script_param, ":pp", 1),
      (try_begin,),
        (neq, "$g_player_is_captive", 0),
        (assign, ":mark", 1),
        (try_begin,),
          (gt, "$capturer_party", 0), (party_is_active, "$capturer_party"),
          (store_add, ":mark", "$capturer_party", 1),
        (try_end,),
        (party_set_slot, ":pp", slot_party_coop_captive, ":mark"),
      (else_try,),
        (party_slot_ge, ":pp", slot_party_coop_captive, 1),
        (party_slot_eq, ":pp", slot_party_coop_captive_menu, 0),
        # total_defeat and permanent_damage run before Native sets the flag
      (else_try,),
        (party_slot_ge, ":pp", slot_party_coop_captive, 1),
        (call_script, "script_coop_mnu_set_free", ":pp"),
      (try_end,),
    ]),

    ("coop_mnu_set_free", [
      (store_script_param, ":pp", 1),
      (party_set_slot, ":pp", slot_party_coop_captive, 0),
      (party_set_slot, ":pp", slot_party_coop_captive_menu, 0),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_len, 0),
      (party_set_slot, ":pp", slot_party_coop_encounter_locked, 0),
      (party_set_slot, ":pp", slot_party_coop_mnu_active, 0),
      (party_set_slot, ":pp", slot_party_coop_mnu_force, 0),
      (party_set_slot, ":pp", slot_party_coop_in_post_btl, 0),
      (party_set_slot, ":pp", slot_party_coop_collide_cd, 0),
      (party_set_slot, ":pp", slot_party_coop_inside, 0),
      (call_script, "script_coop_server_map_interact_end", ":pp", 0),
      (try_begin,),
        (party_get_attached_to, ":host", ":pp"),
        (ge, ":host", 0),
        (party_detach, ":pp"),
      (try_end,),
      (call_script, "script_coop_gate_free", ":pp"),
      (call_script, "script_coop_party_home_faction", ":pp"),
      (call_script, "script_coop_server_fix_party", ":pp"),
      (party_leave_cur_battle, ":pp"),
      (party_set_ai_behavior, ":pp", ai_bhvr_hold),
      (store_application_time, ":ms"),
      (val_add, ":ms", coop_menu_capture_grace_ms),
      (party_set_slot, ":pp", slot_party_coop_interact_cd, ":ms"),
      (assign, reg1, ":pp"),
      (str_store_string, s60, "@[COOP] ESARET bitti: parti=#{reg1} serbest"),
      (call_script, "script_coop_server_log"),
    ]),

    # The engine does not move a party that has no member or is attached to another one.
    ("coop_server_fix_party", [
      (store_script_param, ":party", 1),
      (store_add, ":end", "p_coop_player_00", coop_max_players),
      (try_begin,),
        (is_between, ":party", "p_coop_player_00", ":end"),
        (party_is_active, ":party"),
        (party_slot_eq, ":party", slot_party_coop_char_created, 1),
        (try_begin,),
          (party_get_attached_to, ":host", ":party"),
          (ge, ":host", 0),
          (party_detach, ":party"),
          (assign, reg1, ":party"), (assign, reg2, ":host"),
          (str_store_string, s60, "@[COOP] PARTI_ONARIM: parti=#{reg1} baska birlige bagliydi (#{reg2}), ayrildi"),
          (call_script, "script_coop_server_log"),
        (try_end,),
        (store_sub, ":actor", ":party", "p_coop_player_00"),
        (val_add, ":actor", "trp_coop_player_00"),
        (party_count_members_of_type, ":present", ":party", ":actor"),
        (le, ":present", 0),
        (party_add_leader, ":party", ":actor"),
        (assign, reg1, ":party"),
        (str_store_string, s60, "@[COOP] PARTI_ONARIM: parti=#{reg1} icinde karakter yoktu, geri konuldu"),
        (call_script, "script_coop_server_log"),
      (try_end,),
    ]),

    ("coop_mnu_send_notes", [
      (store_script_param, ":player", 1),
      (assign, ":count", 0),
      (lua_set_top, 0), (lua_call, "@coop_mnu_note_count", 0), (lua_to_int, ":count", 1), (lua_set_top, 0),
      (val_clamp, ":count", 0, 13),
      (try_for_range, ":k", 0, ":count"),
        (lua_set_top, 0), (lua_push_int, ":k"), (lua_call, "@coop_mnu_note", 1), (lua_to_str, s61, 1), (lua_set_top, 0),
        (call_script, "script_coop_server_notice", ":player"),
      (try_end,),
      (lua_set_top, 0), (lua_call, "@coop_mnu_note_clear", 0), (lua_set_top, 0),
    ]),

    ("coop_mnu_send", [
      (store_script_param, ":player", 1),
      (player_get_party_id, ":pp", ":player"),
      (party_get_slot, ":serial", ":pp", slot_party_coop_mnu_serial),
      (val_add, ":serial", 1), (val_mod, ":serial", 65536),
      (party_set_slot, ":pp", slot_party_coop_mnu_serial, ":serial"),
      (party_get_slot, ":menu", ":pp", slot_party_coop_mnu_active), (val_sub, ":menu", 1),
      (party_get_slot, ":mesh", ":pp", slot_party_coop_mnu_mesh),
      (party_get_slot, ":n", ":pp", slot_party_coop_mnu_nopts),
    ] + _send(coop_menu_msg_begin, [_int(":menu", 16), _int(":serial", 16), _int(":n", 8), _int(":mesh", 16)]) + [
      (assign, ":count", 0),
      (lua_set_top, 0), (lua_call, "@coop_dlg_map_build", 0), (lua_set_top, 0),
      (lua_call, "@coop_dlg_map_count", 0), (lua_to_int, ":count", 1), (lua_set_top, 0),
      (try_for_range, ":k", 0, ":count"),
        (lua_set_top, 0), (lua_push_int, ":k"), (lua_call, "@coop_dlg_map_code", 1),
        (lua_to_int, ":code", 1), (lua_set_top, 0),
        (lua_push_int, ":k"), (lua_call, "@coop_dlg_map_text", 1), (lua_to_str, s53, 1), (lua_set_top, 0),
        (store_div, ":idx", ":code", 16),
        (store_mod, ":more", ":code", 16),
        (assign, ":action", 0), (assign, ":arg", 0),
        (try_begin,),
          (eq, ":idx", 254),
          (assign, ":idx", coop_menu_body),
        (else_try,),
          (store_add, ":s", slot_party_coop_mnu_opt_c, ":idx"), (party_get_slot, ":action", ":pp", ":s"),
          (store_add, ":s", slot_party_coop_mnu_opt_a, ":idx"), (party_get_slot, ":arg", ":pp", ":s"),
        (try_end,),
    ] + _send(coop_menu_msg_text, [_int(":idx", 8), _int(":more", 4), _int(":action", 8), _int(":arg", 16),
                                   (multiplayer_message_put_string, coop_msg_reg, s53)]) + [
      (try_end,),
    ] + _send(coop_menu_msg_show, [_int(":serial", 16)]) + [
      (assign, reg1, ":player"), (assign, reg2, ":menu"), (assign, reg3, ":n"),
      (str_store_string, s60, "@[COOP] MENU: oyuncu={reg1} menu={reg2} secenek={reg3}"),
      (call_script, "script_coop_server_log"),
    ]),

    # The player is back on the map.
    ("coop_mnu_close", [
      (store_script_param, ":player", 1),
      (player_get_party_id, ":pp", ":player"),
      (try_begin,),
        (party_slot_ge, ":pp", slot_party_coop_mnu_active, 1),
        (party_get_slot, ":target", ":pp", slot_party_coop_mnu_target),
        (gt, ":target", 0),
        (neg|is_between, ":target", centers_begin, centers_end),
        (party_is_active, ":target"),
        (neg|party_slot_eq, ":target", slot_party_type, spt_cattle_herd),
        # coop_note_open targets the player's own party. Only delay the next letter.
        (try_begin,),
          (eq, ":target", ":pp"),
          (store_application_time, ":ms"),
          (val_add, ":ms", coop_note_interval_ms),
          (player_set_slot, ":player", slot_player_coop_next_note_ms, ":ms"),
        (else_try,),
          (call_script, "script_coop_server_map_interact_end", ":pp", 0),
          (store_application_time, ":ms"),
          (val_add, ":ms", coop_battle_escape_ms),
          (party_set_slot, ":pp", slot_party_coop_interact_cd, ":ms"),
        (try_end,),
      (try_end,),
      (try_begin,),
        (this_or_next|party_slot_ge, ":pp", slot_party_coop_mnu_active, 1),
        (player_slot_ge, ":player", slot_player_coop_center, 1),
        (party_set_slot, ":pp", slot_party_coop_mnu_active, 0),
    ] + _send(coop_menu_msg_close, []) + [
        (party_get_slot, ":target", ":pp", slot_party_coop_mnu_target),
        (gt, ":target", 0),
        (party_is_active, ":target"),
        (party_slot_eq, ":target", slot_party_type, spt_cattle_herd),
        (store_application_time, ":ms"),
        (val_add, ":ms", coop_menu_herd_cd_ms),
        (neg|party_slot_ge, ":pp", slot_party_coop_interact_cd, ":ms"),
        (party_set_slot, ":pp", slot_party_coop_interact_cd, ":ms"),
      (try_end,),
    ]),

    # INPUT: player, menu, target (center, party or 0), 1 = a new Native encounter
    ("coop_mnu_open", [
      (store_script_param, ":player", 1),
      (store_script_param, ":menu", 2),
      (store_script_param, ":target", 3),
      (store_script_param, ":fresh", 4),
      (assign, reg0, 0),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
    ] + _owned_party() + [
        (party_slot_eq, ":pp", slot_party_coop_battle, 0),
        (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_target, ":target"),
        (party_set_slot, ":pp", slot_party_coop_mnu_rest_len, 0),
        (try_begin,),
          (eq, ":fresh", 1),
          (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
          (try_begin,),
            (party_slot_eq, ":pp", slot_party_coop_mnu_seeded, 0),
            (party_set_slot, ":pp", slot_party_coop_mnu_seeded, 1),
          ] + [(party_set_slot, ":pp", slot_party_coop_mnu_glob + k, g) for k, g in rows] + [
          (try_end,),
          (party_set_slot, ":pp", _glob("$new_encounter"), 1),
          (party_set_slot, ":pp", slot_party_coop_fled_hard, 0),
          (party_set_slot, ":pp", slot_party_coop_back_own, 0),
          (party_set_slot, ":pp", slot_party_coop_back_foe, 0),
          (party_set_slot, ":pp", _glob("$g_leave_encounter"), 0),
          (party_set_slot, ":pp", _glob("$g_leave_town"), 0),
          (party_set_slot, ":pp", _glob("$g_leave_town_outside"), 0),
          (party_set_slot, ":pp", _glob("$g_encountered_party_2"), -1),
          (party_set_slot, ":pp", _glob("$g_enemy_surrenders"), 0),
          (party_set_slot, ":pp", _glob("$g_engaged_enemy"), 0),
          (party_set_slot, ":pp", _glob("$auto_enter_town"), 0),
          (party_set_slot, ":pp", _glob("$auto_besiege_town"), 0),
          (try_begin,),
            (party_get_slot, ":second", ":pp", slot_party_coop_open_second),
            (gt, ":second", 0),
            (party_set_slot, ":pp", _glob("$g_encountered_party_2"), ":second"),
          (try_end,),
          (party_set_slot, ":pp", slot_party_coop_open_second, 0),
          (this_or_next|neg|is_between, ":target", centers_begin, centers_end),
          (is_between, ":target", walled_centers_begin, walled_centers_end),
          (party_set_slot, ":pp", _glob("$g_battle_result"), 0), # left over from another fight
        (try_end,),
        (call_script, "script_coop_mnu_step", ":player", ":menu", -1),
      (try_end,),
    ]),

    # A battle on the map. INPUT: player, defender, attacker. OUTPUT: reg0 = 1 -> the Native menu is open
    ("coop_mnu_open_battle", [
      (store_script_param, ":player", 1),
      (store_script_param, ":first", 2),
      (store_script_param, ":second", 3),
      (assign, ":open", 0),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
        (gt, ":first", 0), (party_is_active, ":first"),
        (gt, ":second", 0), (party_is_active, ":second"),
        (call_script, "script_cf_coop_player_can_manage", ":player"),
        (player_slot_eq, ":player", slot_player_coop_center, 0),
        (player_get_party_id, ":pp", ":player"),
        (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
        (party_slot_eq, ":pp", slot_party_coop_interact_with, 0),
        (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
        (party_set_slot, ":pp", slot_party_coop_open_second, ":second"),
        (call_script, "script_coop_mnu_open", ":player", mid["pre_join"], ":first", 1),
        (party_set_slot, ":pp", slot_party_coop_open_second, 0),
        (party_slot_ge, ":pp", slot_party_coop_mnu_active, 1),
        (assign, ":open", 1),
      (try_end,),
      (assign, reg0, ":open"),
    ]),
    # An enemy after the talk or instead of it. The encounter stays locked. OUTPUT: reg0 = 1 -> the menu is open
    ("coop_mnu_open_enemy", [
      (store_script_param, ":player", 1),
      (store_script_param, ":enemy", 2),
      (assign, ":open", 0),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
        (party_is_active, ":enemy"),
        (neg|party_slot_eq, ":enemy", slot_party_coop_beaten_party, 1),
        (player_get_party_id, ":pp", ":player"),
        (call_script, "script_cf_coop_party_hostile_to", ":enemy", ":pp"),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_send_composite_message_to_player, ":player", coop_ev_s2c_map_dlg_close, coop_msg_reg),
        (call_script, "script_coop_mnu_open", ":player", mid["simple_encounter"], ":enemy", 1),
        (party_slot_ge, ":pp", slot_party_coop_mnu_active, 1),
        (assign, ":open", 1),
      (else_try,),
        (party_is_active, ":enemy"),
        (party_slot_eq, ":enemy", slot_party_coop_beaten_party, 1),
        (player_get_party_id, ":pp", ":player"),
        (call_script, "script_coop_server_map_interact_end", ":pp", 0),
        (assign, ":open", 1),
      (try_end,),
      (assign, reg0, ":open"),
    ]),
    ("coop_mnu_pend_ransom", [
      (store_script_param, ":pp", 1),
      (store_script_param, ":lord", 2),
      (store_script_param, ":party", 3),
      (try_begin,),
        (party_slot_eq, ":pp", slot_party_coop_mnu_seeded, 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_seeded, 1),
      ] + [(party_set_slot, ":pp", slot_party_coop_mnu_glob + k, g) for k, g in rows] + [
      (try_end,),
      (party_set_slot, ":pp", _glob("$g_ransom_offer_troop"), ":lord"),
      (party_set_slot, ":pp", _glob("$g_ransom_offer_party"), ":party"),
      (call_script, "script_coop_mnu_pend", ":pp", mid["enemy_offer_ransom_for_prisoner"], 0),
    ]),
    # A settlement menu needs the prices and stock of message 205 first.
    ("coop_mnu_visit", [
      (store_script_param, ":player", 1),
      (store_script_param, ":menu", 2),
      (store_script_param, ":target", 3),
      (player_get_party_id, ":pp", ":player"),
      (assign, ":opened", 0),
      (try_begin,),
        (is_between, ":target", centers_begin, centers_end),
        (party_slot_eq, ":pp", slot_party_coop_captive, 0),
        (store_add, ":force", ":menu", 1),
        (party_set_slot, ":pp", slot_party_coop_mnu_force, ":force"),
        (call_script, "script_coop_server_center_enter", ":player", ":target"),
        (party_slot_eq, ":pp", slot_party_coop_mnu_force, 0),
        (assign, ":opened", 1),
      (try_end,),
      (party_set_slot, ":pp", slot_party_coop_mnu_force, 0),
      (try_begin,),
        (eq, ":opened", 0),
        (call_script, "script_coop_mnu_open", ":player", ":menu", ":target", 0),
      (try_end,),
    ]),

    # Called by center_enter after message 205.
    ("coop_mnu_center", [
      (store_script_param, ":player", 1),
      (store_script_param, ":center", 2),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
        (player_get_party_id, ":pp", ":player"),
        (party_get_slot, ":menu", ":pp", slot_party_coop_mnu_force),
        (party_set_slot, ":pp", slot_party_coop_mnu_force, 0),
        (assign, ":fresh", 0),
        (try_begin,),
          (gt, ":menu", 0),
          (val_sub, ":menu", 1),
          (this_or_next|eq, ":menu", mid["village"]),
          (eq, ":menu", mid["castle_outside"]),
          (assign, ":fresh", 1),
        (else_try,),
          (le, ":menu", 0),
          (assign, ":fresh", 1),
          (assign, ":menu", mid["castle_outside"]),
          (party_slot_eq, ":center", slot_party_type, spt_village),
          (assign, ":menu", mid["village"]),
        (try_end,),
        (call_script, "script_coop_mnu_open", ":player", ":menu", ":center", ":fresh"),
      (try_end,),
    ]),

    # A herd is an encounter with a menu instead of a talk. OUTPUT: reg0 = 1 -> handled
    ("coop_mnu_herd", [
      (store_script_param, ":player", 1),
      (store_script_param, ":herd", 2),
      (assign, ":handled", 0),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
        (party_is_active, ":herd"),
        (party_slot_eq, ":herd", slot_party_type, spt_cattle_herd),
        (assign, ":handled", 1),
        (call_script, "script_cf_coop_player_can_manage", ":player"),
        (player_slot_eq, ":player", slot_player_coop_center, 0),
        (player_get_party_id, ":pp", ":player"),
        (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
        (party_slot_eq, ":pp", slot_party_coop_interact_with, 0),
        (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
        # A driven herd keeps touching its driver. Ask again only when he rides at it.
        (get_party_ai_object, ":aim", ":pp"),
        (this_or_next|neg|party_slot_eq, ":herd", slot_cattle_driven_by_player, 1),
        (eq, ":aim", ":herd"),
        (call_script, "script_coop_mnu_open", ":player", mid["cattle_herd"], ":herd", 1),
      (else_try,), # v41: a training field, nobody lives there
        (eq, "$g_coop_native_menus", 1),
        (is_between, ":herd", training_grounds_begin, training_grounds_end),
        (assign, ":handled", 1),
        (call_script, "script_cf_coop_player_can_manage", ":player"),
        (player_slot_eq, ":player", slot_player_coop_center, 0),
        (player_get_party_id, ":pp", ":player"),
        (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
        (party_slot_eq, ":pp", slot_party_coop_interact_with, 0),
        (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
        (eq, "$g_coop_training_grounds", 1), # v44: closed, script_coop_close_grounds takes them off the map. 1 opens them again
        (party_set_ai_behavior, ":pp", ai_bhvr_hold),
        (call_script, "script_coop_mnu_open", ":player", menus["coop_training"][0], ":herd", 1),
      (try_end,),
      (assign, reg0, ":handled"),
    ]),

    # 137 C2S_MENU_PICK: serial(16), option(8)
    ("coop_server_menu_pick", [
      (store_script_param, ":player", 1),
      (multiplayer_cur_message_get_int, ":serial", 16),
      (multiplayer_cur_message_get_int, ":idx", 8),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
    ] + _owned_party() + [
        (try_begin,),
          (eq, ":idx", coop_menu_pick_camp),
          (call_script, "script_cf_coop_player_can_manage", ":player"),
          (player_slot_eq, ":player", slot_player_coop_center, 0),
          (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
          (party_slot_eq, ":pp", slot_party_coop_interact_with, 0),
          (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
          (call_script, "script_coop_mnu_open", ":player", mid["camp"], 0, 1),
        (else_try,),
          (eq, ":idx", coop_menu_pick_reports), # v41: the numbers of the server
          (call_script, "script_cf_coop_player_can_manage", ":player"),
          (player_slot_eq, ":player", slot_player_coop_center, 0),
          (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
          (party_slot_eq, ":pp", slot_party_coop_interact_with, 0),
          (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
          (call_script, "script_coop_mnu_open", ":player", mid["reports"], 0, 1),
        (else_try,),
          (eq, ":idx", coop_menu_pick_local),
          (party_set_slot, ":pp", slot_party_coop_mnu_active, 0),
        (else_try,),
          (eq, ":idx", coop_menu_pick_wake),
          (call_script, "script_coop_mnu_wake", ":player", ":pp"),
        (else_try,),
          (party_slot_eq, ":pp", slot_party_coop_mnu_serial, ":serial"),
          (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 0),
          (party_get_slot, ":menu", ":pp", slot_party_coop_mnu_active),
          (gt, ":menu", 0),
          (party_slot_eq, ":pp", slot_party_coop_battle, 0),
          (party_get_slot, ":n", ":pp", slot_party_coop_mnu_nopts),
          (is_between, ":idx", 0, ":n"),
          (store_add, ":s", slot_party_coop_mnu_opt_c, ":idx"),
          (party_slot_eq, ":pp", ":s", 0),
          (store_add, ":s", slot_party_coop_mnu_opt_e, ":idx"),
          (party_get_slot, ":e", ":pp", ":s"),
          (val_sub, ":menu", 1),
          (try_begin,),
            (lt, ":e", 0),
            (call_script, "script_coop_mnu_close", ":player"),
          (else_try,),
            (call_script, "script_coop_mnu_step", ":player", ":menu", ":e"),
          (try_end,),
        (else_try,),
          # v62c: he clicks in a menu that is closed here. Without an answer it would stay on his screen for ever.
          (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
          (call_script, "script_coop_mnu_close", ":player"),
        (try_end,),
      (try_end,),
    ]),

    # He clicked on the map while he waited: Native auto_enter_town. In a camp the map is there again.
    # INPUT: player, party
    ("coop_mnu_wake", [
      (store_script_param, ":player", 1),
      (store_script_param, ":pp", 2),
      (try_begin,),
        (party_slot_eq, ":pp", slot_party_coop_mnu_rest_on, 1),
        (party_slot_eq, ":pp", slot_party_coop_mnu_rest_free, 1),
        (party_slot_eq, ":pp", slot_party_coop_captive, 0),
        (party_slot_eq, ":pp", slot_party_coop_battle, 0),
        (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
        (player_slot_eq, ":player", slot_player_coop_center, 0),
        (party_get_slot, ":target", ":pp", slot_party_coop_mnu_rest_tgt),
        (call_script, "script_coop_mnu_rest_stop", ":pp"),
        (assign, reg1, ":player"), (assign, reg2, ":target"),
        (str_store_string, s60, "@[COOP] BEKLEME bitti: oyuncu={reg1} yer=#{reg2} (haritaya tikladi)"),
        (call_script, "script_coop_server_log"),
        (is_between, ":target", centers_begin, centers_end),
        (call_script, "script_coop_server_center_enter", ":player", ":target"),
      (try_end,),
    ]),
    # A stay that its player ends. INPUT: party
    ("coop_mnu_rest_stop", [
      (store_script_param, ":pp", 1),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
      (party_set_slot, ":pp", _glob("$g_town_visit_after_rest"), 0),
      (party_set_slot, ":pp", _glob("$auto_enter_menu_in_center"), 0),
      (party_set_slot, ":pp", _glob("$g_town_assess_trade_goods_after_rest"), 0),
      (party_set_slot, ":pp", _glob("$qst_train_peasants_against_bandits_currently_training"), 0),
      (party_set_slot, ":pp", _glob("$qst_collect_taxes_currently_collecting"), 0),
    ]),

    # ---- things that take time
    ("coop_mnu_raid_start", [
      (store_script_param, ":player", 1),
      (store_script_param, ":center", 2),
      (player_get_party_id, ":pp", ":player"),
      (call_script, "script_coop_village_raid_hours", ":center"),
      (assign, ":hours", reg0),
      (store_current_hours, ":until"),
      (val_add, ":until", ":hours"),
      (party_set_slot, ":pp", slot_party_coop_raid_center, ":center"),
      (party_set_slot, ":pp", slot_party_coop_raid_end_h, ":until"),
      (party_set_slot, ":pp", slot_party_coop_mnu_raid, 1),
      (call_script, "script_village_set_state", ":center", svs_being_raided),
      (party_set_slot, ":center", slot_village_raided_by, ":pp"),
      (party_set_ai_behavior, ":pp", ai_bhvr_hold),
      (store_faction_of_party, ":fac", ":center"),
      (call_script, "script_coop_server_make_hostile", ":pp", ":fac"),
      (str_store_party_name, s55, ":center"),
      (assign, reg1, ":hours"),
      (str_store_string, s61, "@[RAID] Raiding {s55} ({reg1} campaign hours). Moving away will cancel the raid!"),
      (call_script, "script_coop_server_notice", ":player"),
      (call_script, "script_coop_server_send_world_state", ":player"),
    ]),
    # INPUT: party, village, 1 = looted / 0 = cancelled. OUTPUT: reg0 = 1 if Native menus finish this raid
    ("coop_mnu_raid_end", [
      (store_script_param, ":pp", 1),
      (store_script_param, ":center", 2),
      (store_script_param, ":looted", 3),
      (assign, ":mine", 0),
      (try_begin,),
        (party_slot_eq, ":pp", slot_party_coop_mnu_raid, 1),
        (assign, ":mine", 1),
        (party_set_slot, ":pp", slot_party_coop_mnu_raid, 0),
        (party_set_slot, ":pp", _glob("$g_player_raiding_village"), 0),
        (eq, ":looted", 1),
        (party_set_slot, ":pp", _glob("$g_player_raid_complete"), 1),
        (call_script, "script_coop_mnu_pend", ":pp", mid["village"], ":center"),
      (try_end,),
      (assign, reg0, ":mine"),
    ]),
    ("coop_mnu_pend", [
      (store_script_param, ":pp", 1),
      (store_script_param, ":menu", 2),
      (store_script_param, ":target", 3),
      (val_add, ":menu", 1),
      (party_set_slot, ":pp", slot_party_coop_mnu_pending, ":menu"),
      (party_set_slot, ":pp", slot_party_coop_mnu_pend_tgt, ":target"),
    ]),

    # ---- battles that a menu starts
    ("coop_mnu_spawn", [ # INPUT: near party, troop (0 = the people of that settlement), count. OUTPUT: reg0 = party
      (store_script_param, ":near", 1),
      (store_script_param, ":troop", 2),
      (store_script_param, ":count", 3),
      (set_spawn_radius, 0),
      (spawn_around_party, ":near", "pt_looters"),
      (assign, ":gang", reg0),
      (try_begin,),
        (gt, ":gang", 0),
        (party_clear, ":gang"),
        (party_set_ai_behavior, ":gang", ai_bhvr_hold),
        (party_set_slot, ":gang", slot_party_coop_mnu_gang, 1),
        (try_begin,),
          (gt, ":troop", 0),
          (val_clamp, ":count", 1, 101),
          (party_add_members, ":gang", ":troop", ":count"),
        (else_try,),
          (assign, ":room", 60),
          (party_get_num_companion_stacks, ":stacks", ":near"),
          (try_for_range, ":i", 0, ":stacks"),
            (party_stack_get_troop_id, ":unit", ":near", ":i"),
            (neg|troop_is_hero, ":unit"),
            (party_stack_get_size, ":size", ":near", ":i"),
            (val_min, ":size", ":room"),
            (gt, ":size", 0),
            (party_add_members, ":gang", ":unit", ":size"),
            (val_sub, ":room", ":size"),
          (try_end,),
          (eq, ":room", 60),
          (party_add_members, ":gang", "trp_farmer", 15),
        (try_end,),
      (try_end,),
      (assign, reg0, ":gang"),
    ]),
    ("coop_mnu_fight_start", [
      (store_script_param, ":player", 1),
      (store_script_param, ":act", 2),
      (store_script_param, ":after", 3),
      (player_get_party_id, ":pp", ":player"),
      (party_get_slot, ":target", ":pp", slot_party_coop_mnu_target),
      (call_script, "script_coop_mnu_fight_clear", ":pp"),
      (assign, ":ok", 0),
      (call_script, "script_coop_menu_fight_rules", ":pp", ":act", ":after", ":target"), # who comes and what he wears
      # v65: the bandits in a village. They may have left while the menu was open: without them the people of the village
      # stood there as the enemy. A friend may fight them already: one battle, not one for each player.
      (assign, ":own", 1),
      (try_begin,),
        (eq, ":after", mid["village_infest_bandits_result"]),
        (assign, ":friend", 0),
        (store_add, ":pl_end", "p_coop_player_00", coop_max_players),
        (try_for_range, ":other", "p_coop_player_00", ":pl_end"),
          (eq, ":friend", 0), (neq, ":other", ":pp"),
          (party_slot_ge, ":other", slot_party_coop_battle, 1),
          (party_slot_ge, ":other", slot_party_coop_mnu_fight, 1),
          (party_slot_eq, ":other", slot_party_coop_mnu_fight_tgt, ":target"),
          (party_slot_eq, ":other", slot_party_coop_mnu_fight_win, ":after"),
          (assign, ":friend", ":other"),
        (try_end,),
        (try_begin,),
          (gt, ":friend", 0),
          (assign, ":own", 0),
          (call_script, "script_coop_def_reinforce", ":player", ":friend", 0), # says why if it is too early
          (assign, ":joined", reg0),
        (else_try,),
          (le, "$g_coop_mnu_et", 0),
          (assign, ":own", 0), (assign, ":joined", 0),
          (str_store_string, s61, "@[VILLAGE] The bandits have already left this village."),
          (call_script, "script_coop_server_notice", ":player"),
        (try_end,),
        (eq, ":own", 0), (eq, ":joined", 0),
        (call_script, "script_coop_mnu_pend", ":pp", mid["village"], ":target"), # the menu again, as the village is now
      (try_end,),
      (try_begin,),
        (eq, ":own", 1),
        (this_or_next|is_between, ":target", training_grounds_begin, training_grounds_end),
        (is_between, ":target", centers_begin, centers_end),
        (call_script, "script_coop_mnu_spawn", ":target", "$g_coop_mnu_et", "$g_coop_mnu_en"),
        (assign, ":gang", reg0),
        (gt, ":gang", 0),
        (party_set_faction, ":gang", "fac_outlaws"),
        (party_set_slot, ":pp", slot_party_coop_mnu_gang, ":gang"),
        (try_begin,),
          (gt, "$g_coop_mnu_at", 0),
          (call_script, "script_coop_mnu_spawn", ":target", "$g_coop_mnu_at", "$g_coop_mnu_an"),
          (gt, reg0, 0),
          (assign, ":ally", reg0),
          (store_faction_of_party, ":fac", ":pp"),
          (party_set_faction, ":ally", ":fac"),
          (party_set_slot, ":pp", slot_party_coop_mnu_ally, ":ally"),
        (try_end,),
        (party_set_slot, ":pp", slot_party_coop_mnu_fight, ":act"),
        (party_set_slot, ":pp", slot_party_coop_mnu_fight_tgt, ":target"),
        (assign, ":lose", ":after"),
        (try_begin,),
          (eq, ":act", coop_menu_act_revolt),
          (assign, ":after", mid["collect_taxes_rebels_killed"]),
          (assign, ":lose", mid["collect_taxes_failed"]),
        (try_end,),
        (party_set_slot, ":pp", slot_party_coop_mnu_fight_win, ":after"),
        (party_set_slot, ":pp", slot_party_coop_mnu_fight_lose, ":lose"),
        (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
        (call_script, "script_coop_server_battle_start", ":player", ":gang"),
        (party_slot_ge, ":pp", slot_party_coop_battle, 1),
        (assign, ":ok", 1),
      (try_end,),
      (try_begin,),
        (eq, ":ok", 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_fight, 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_kit, 0), (party_set_slot, ":pp", slot_party_coop_mnu_men, 0),
        (call_script, "script_coop_mnu_fight_clear", ":pp"),
      (try_end,),
    ]),
    ("coop_mnu_fight_clear", [
      (store_script_param, ":pp", 1),
      (try_for_range, ":which", 0, 2),
        (assign, ":field", slot_party_coop_mnu_gang),
        (try_begin), (eq, ":which", 1), (assign, ":field", slot_party_coop_mnu_ally), (try_end),
        (party_get_slot, ":gang", ":pp", ":field"),
        (gt, ":gang", 0),
        (party_set_slot, ":pp", ":field", 0),
        (party_is_active, ":gang"),
        (party_slot_eq, ":gang", slot_party_coop_mnu_gang, 1),
        (party_slot_eq, ":gang", slot_party_coop_battle, 0),
        (party_set_slot, ":gang", slot_party_coop_mnu_gang, 0),
        (call_script, "script_coop_party_remove", ":gang"),
      (try_end,),
    ]),
    # Called after the result of a battle was stored on the party.
    ("coop_mnu_fight_result", [
      (store_script_param, ":pp", 1),
      (store_script_param, ":outcome", 2),
      (try_begin,),
        (party_get_slot, ":act", ":pp", slot_party_coop_mnu_fight),
        (gt, ":act", 0),
        (neq, ":outcome", coop_outcome_none),
        (party_set_slot, ":pp", slot_party_coop_mnu_fight, 0),
        (party_get_slot, ":target", ":pp", slot_party_coop_mnu_fight_tgt),
        (try_begin,),
          (eq, ":outcome", coop_outcome_victory),
          (party_set_slot, ":pp", _glob("$g_battle_result"), 1),
          (party_set_slot, ":pp", _glob("$g_train_peasants_against_bandits_training_succeeded"), 1),
          (try_begin,), (party_slot_ge, ":pp", slot_party_coop_spar_n, 1), (party_set_slot, ":pp", slot_party_coop_spar_ratio, 100), (try_end,),
          (party_get_slot, ":menu", ":pp", slot_party_coop_mnu_fight_win),
        (else_try,),
          (party_set_slot, ":pp", _glob("$g_battle_result"), -1),
          (party_set_slot, ":pp", _glob("$g_train_peasants_against_bandits_training_succeeded"), 0),
          (party_get_slot, ":menu", ":pp", slot_party_coop_mnu_fight_lose),
          (try_begin,), # v41, Native: he got away from the guards
            (eq, ":outcome", coop_outcome_retreat),
            (this_or_next|party_slot_eq, ":pp", slot_party_coop_mnu_fight_win, mid["sneak_into_town_caught_dispersed_guards"]),
            (party_slot_eq, ":pp", slot_party_coop_mnu_fight_win, menus["coop_break_won"][0]),
            (assign, ":menu", mid["sneak_into_town_caught_ran_away"]),
          (try_end,),
        (try_end,),
        (try_begin,),
          (this_or_next|eq, ":act", coop_menu_act_train),
          (neq, ":outcome", coop_outcome_victory),
          (party_set_slot, ":pp", slot_party_coop_post_btl_ready, 0),
          (party_set_slot, ":pp", slot_party_coop_battle_outcome, coop_outcome_none),
        (try_end,),
        (try_begin,), # Native: nobody keeps a wound from the training
          (eq, ":act", coop_menu_act_train), (party_slot_ge, ":pp", slot_party_coop_spar_n, 1),
          (store_sub, ":pupil", ":pp", "p_coop_player_00"), (val_add, ":pupil", "trp_coop_player_00"),
          (party_get_slot, ":hp", ":pp", slot_party_coop_spar_hp), (troop_set_health, ":pupil", ":hp"),
        (try_end,),
        (gt, ":menu", 0),
        (call_script, "script_coop_mnu_pend", ":pp", ":menu", ":target"),
      (try_end,),
    ]),
    ("coop_mnu_siege_start", [
      (store_script_param, ":player", 1),
      (store_script_param, ":center", 2),
      (player_get_party_id, ":pp", ":player"),
      (party_set_slot, ":pp", slot_party_coop_storm_with, 0),
      (try_begin,),
      (call_script, "script_coop_def_running", ":player", ":center", 1), # a friend storms it already
      (eq, reg0, 1),
      (else_try,),
      (store_current_hours, ":now"),
      (val_max, ":now", 1),
      (party_set_slot, ":pp", slot_party_coop_siege_center, ":center"),
      (party_set_slot, ":pp", slot_party_coop_siege_ready_h, ":now"),
      (call_script, "script_coop_server_battle_start", ":player", ":center"),
      (party_set_slot, ":pp", slot_party_coop_siege_center, 0),
      (party_set_slot, ":pp", slot_party_coop_siege_ready_h, 0),
      (try_begin,),
        (party_slot_eq, ":pp", slot_party_coop_battle, 0),
        (party_set_slot, ":pp", _glob("$g_siege_method"), 1), # the ladders are still there
      (try_end,),
      (try_end,),
    ]),

    # ---- captivity. INPUT: party, battle meta party, winning side, outcome
    ("coop_mnu_defeated", [
      (store_script_param, ":pp", 1),
      (store_script_param, ":meta", 2),
      (store_script_param, ":winner", 3),
      (store_script_param, ":outcome", 4),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
        (eq, ":outcome", coop_outcome_defeat),
        (party_slot_eq, ":pp", slot_party_coop_mnu_pending, 0), # a menu battle has its own way on
        (party_slot_eq, ":pp", slot_party_coop_captive, 0),
        (is_between, ":winner", 0, 2),
        (store_add, ":lead_slot", slot_battle_meta_lead_0, ":winner"),
        (party_get_slot, ":lead", ":meta", ":lead_slot"),
        (gt, ":lead", 0),
        (party_is_active, ":lead"),
        (store_add, ":end", "p_coop_player_00", coop_max_players),
        (neg|is_between, ":lead", "p_coop_player_00", ":end"),
        (party_slot_eq, ":lead", slot_party_coop_mnu_gang, 0),
        (assign, ":next", mid["captivity_start_wilderness"]),
        (try_begin,),
          (is_between, ":lead", centers_begin, centers_end),
          (assign, ":next", mid["captivity_start_castle_defeat"]),
        (try_end,),
        (try_begin,),
          (party_slot_eq, ":pp", slot_party_coop_mnu_seeded, 0),
          (party_set_slot, ":pp", slot_party_coop_mnu_seeded, 1),
        ] + [(party_set_slot, ":pp", slot_party_coop_mnu_glob + k, g) for k, g in rows] + [
        (try_end,),
        (party_set_slot, ":pp", _glob("$g_enemy_party"), ":lead"),
        (party_set_slot, ":pp", _glob("$g_ally_party"), -1),
        (party_set_slot, ":pp", _glob("$capturer_party"), ":lead"),
        (party_set_slot, ":pp", _glob("$g_next_menu"), ":next"),
        (party_set_slot, ":pp", _glob("$g_player_is_captive"), 0),
        (store_add, ":mark", ":lead", 1),
        (party_set_slot, ":pp", slot_party_coop_captive, ":mark"),
        (party_set_slot, ":pp", slot_party_coop_captive_menu, 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_active, 0),
        (party_set_slot, ":pp", slot_party_coop_in_post_btl, 0),
        (call_script, "script_coop_server_map_interact_end", ":pp", 0),
        (party_set_slot, ":pp", slot_party_coop_post_btl_ready, 0),
        (party_set_slot, ":pp", slot_party_coop_battle_outcome, coop_outcome_none),
        (call_script, "script_coop_mnu_pend", ":pp", mid["total_defeat"], ":lead"),
        (assign, reg1, ":pp"), (assign, reg2, ":lead"),
        (str_store_string, s60, "@[COOP] ESARET basladi: parti=#{reg1} esir eden=#{reg2}"),
        (call_script, "script_coop_server_log"),
      (try_end,),
    ]),

    # The connection or the open menu is gone.
    ("coop_mnu_drop", [
      (store_script_param, ":pp", 1),
      (party_set_slot, ":pp", slot_party_coop_mnu_active, 0),
      (party_set_slot, ":pp", slot_party_coop_mnu_force, 0),
      (party_set_slot, ":pp", slot_party_coop_mnu_rest_len, 0),
      (try_begin,),
        (party_slot_eq, ":pp", slot_party_coop_captive, 0),
        (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
      (try_end,),
    ]),

    ("coop_mnu_tick", [
      (store_script_param, ":player", 1),
      (try_begin,),
        (eq, "$g_coop_native_menus", 1),
    ] + _owned_party() + [
        (party_slot_eq, ":pp", slot_party_coop_peer_captured, 0),
        (player_slot_ge, ":player", slot_player_coop_state, coop_state_hello_ok),
        (party_slot_eq, ":pp", slot_party_coop_char_created, 1),
        (party_slot_eq, ":pp", slot_party_coop_battle, 0),
        (store_current_hours, ":now"),
        (try_begin,),
          (this_or_next|party_slot_ge, ":pp", slot_party_coop_mnu_gang, 1),
          (party_slot_ge, ":pp", slot_party_coop_mnu_fight, 1),
          (call_script, "script_coop_mnu_fight_clear", ":pp"),
          (party_slot_ge, ":pp", slot_party_coop_mnu_fight, 1),
          (party_set_slot, ":pp", slot_party_coop_mnu_fight, 0), # the battle never took place
        (try_end,),
        (call_script, "script_coop_mnu_siege_leave", ":pp"),
        (party_get_slot, ":captive", ":pp", slot_party_coop_captive),
        (try_begin,),
          (gt, ":captive", 0),
          (party_set_faction, ":pp", "fac_neutral"), # nobody attacks a prisoner
          (gt, ":captive", 1),
          (store_sub, ":lord", ":captive", 1),
          (neg|party_is_active, ":lord"),
          (party_set_slot, ":pp", slot_party_coop_captive, 1),
          (party_set_slot, ":pp", slot_party_coop_mnu_rest_until, ":now"), # as in Native the waiting ends
          (call_script, "script_coop_server_lock_party_pos", ":pp"),
        (try_end,),
        (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
        (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 0),
        (party_slot_eq, ":pp", slot_party_coop_interact_with, 0),
        (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
        (party_slot_eq, ":pp", slot_party_coop_post_btl_ready, 0),
        (player_slot_eq, ":player", slot_player_coop_wait_slot, 0),
        (player_slot_eq, ":player", slot_player_coop_center, 0), # message 102 of the last visit is here
        (try_begin,),
          (party_slot_ge, ":pp", slot_party_coop_mnu_pending, 1),
          (party_get_slot, ":menu", ":pp", slot_party_coop_mnu_pending),
          (party_get_slot, ":target", ":pp", slot_party_coop_mnu_pend_tgt),
          (party_set_slot, ":pp", slot_party_coop_mnu_pending, 0),
          (val_sub, ":menu", 1),
          (try_begin,),
            (eq, ":menu", mid["total_defeat"]),
            (party_get_slot, reg1, ":pp", slot_party_coop_battle_dead),
            (party_get_slot, reg2, ":pp", slot_party_coop_battle_wounded),
            (str_store_string, s61, "@The battle was lost. Killed: {reg1}, wounded: {reg2}."),
            (call_script, "script_coop_server_notice", ":player"),
            (neg|party_is_active, ":target"), # the winner is gone, nobody holds the player
            (call_script, "script_coop_mnu_set_free", ":pp"),
          (else_try,),
            (call_script, "script_coop_mnu_visit", ":player", ":menu", ":target"),
            (party_slot_ge, ":pp", slot_party_coop_captive, 1),
            (party_slot_eq, ":pp", slot_party_coop_captive_menu, 0),
            # total_defeat has run. From here a lost connection continues at the prison.
            (assign, ":resume", mid["captivity_wilderness_taken_prisoner"]),
            (try_begin,),
              (is_between, ":target", centers_begin, centers_end),
              (assign, ":resume", mid["captivity_castle_taken_prisoner"]),
            (try_end,),
            (val_add, ":resume", 1),
            (party_set_slot, ":pp", slot_party_coop_captive_menu, ":resume"),
          (try_end,),
        (else_try,),
          (party_slot_eq, ":pp", slot_party_coop_mnu_rest_on, 1),
          (party_get_slot, ":target", ":pp", slot_party_coop_mnu_rest_tgt),
          (party_get_slot, ":until", ":pp", slot_party_coop_mnu_rest_until),
          (assign, ":moved", 0),
          (try_begin,),
            (party_slot_eq, ":pp", slot_party_coop_mnu_rest_free, 1),
            (try_begin,),
              (is_between, ":target", centers_begin, centers_end),
              (store_distance_to_party_from_party, ":distance", ":pp", ":target"),
              (gt, ":distance", 3),
              (assign, ":moved", 1),
            (else_try,),
              (neg|is_between, ":target", centers_begin, centers_end),
              (get_party_ai_behavior, ":behavior", ":pp"),
              (neq, ":behavior", ai_bhvr_hold),
              (assign, ":moved", 1),
            (try_end,),
          (try_end,),
          (try_begin,),
            (eq, ":moved", 1),
            (call_script, "script_coop_mnu_rest_stop", ":pp"),
          (else_try,),
            (ge, ":now", ":until"),
            (party_set_slot, ":pp", slot_party_coop_mnu_rest_on, 0),
            (party_get_slot, ":menu", ":pp", slot_party_coop_mnu_rest_menu),
            (gt, ":menu", 0),
            (val_sub, ":menu", 1),
            (call_script, "script_coop_mnu_visit", ":player", ":menu", ":target"),
          (else_try,),
            (party_get_slot, ":last", ":pp", slot_party_coop_mnu_rest_hour),
            (gt, ":now", ":last"),
            (val_add, ":last", 1),
            (party_set_slot, ":pp", slot_party_coop_mnu_rest_hour, ":last"),
            (this_or_next|party_slot_eq, ":pp", _glob("$qst_train_peasants_against_bandits_currently_training"), 1),
            (party_slot_eq, ":pp", _glob("$qst_collect_taxes_currently_collecting"), 1),
            (party_set_slot, ":pp", slot_party_coop_mnu_target, ":target"),
            (call_script, "script_coop_mnu_step", ":player", -1, -2),
          (try_end,),
        (else_try,),
          (gt, ":captive", 0), # never leave a prisoner without a way on
          (party_get_slot, ":menu", ":pp", slot_party_coop_captive_menu),
          (val_sub, ":menu", 1),
          (try_begin,), (lt, ":menu", 0), (assign, ":menu", mid["captivity_wilderness_taken_prisoner"]), (try_end,),
          (party_get_slot, ":target", ":pp", _glob("$capturer_party")),
          (call_script, "script_coop_mnu_visit", ":player", ":menu", ":target"),
        (try_end,),
      (try_end,),
    ]),

    # The siege ends when the besieger rides away or the place is his.
    ("coop_mnu_siege_leave", [
      (store_script_param, ":pp", 1),
      (party_get_slot, ":center", ":pp", _glob("$g_player_besiege_town")),
      (try_begin,),
        (is_between, ":center", walled_centers_begin, walled_centers_end),
        (store_distance_to_party_from_party, ":distance", ":pp", ":center"),
        (store_faction_of_party, ":fac", ":pp"),
        (store_faction_of_party, ":owner", ":center"),
        (this_or_next|gt, ":distance", coop_zone_max_dist),
        (eq, ":fac", ":owner"),
        (party_set_slot, ":pp", _glob("$g_player_besiege_town"), -1),
        (party_set_slot, ":pp", _glob("$g_siege_method"), 0),
        (party_slot_eq, ":center", slot_center_is_besieged_by, ":pp"),
        (call_script, "script_lift_siege", ":center", 0),
      (try_end,),
    ]),

    ("coop_mnu_init", [
      (assign, "$g_coop_native_menus", 1),
      (str_store_module_setting, s60, "@native_menus", "@Coop"),
      (try_begin,),
        (str_is_integer, s60),
        (str_to_num, ":value", s60),
        (eq, ":value", 0),
        (assign, "$g_coop_native_menus", 0),
      (try_end,),
      (assign, reg1, "$g_coop_native_menus"),
      (str_store_string, s60, "@[COOP] Native menu koprusu: {reg1} (server_config.ini, [Coop] native_menus)"),
      (call_script, "script_coop_server_log"),
      (call_script, "script_coop_field_settings"),
    ]),
  ]

  regs = [reg(i) for i in range(66)]
  strings = list(range(0, 68))
  save = [(store_script_param, ":pp", 1)] + [(party_set_slot, ":pp", slot_party_coop_mnu_regs + i, r)
                                             for i, r in enumerate(regs)]
  load = [(store_script_param, ":pp", 1)] + [(party_get_slot, r, ":pp", slot_party_coop_mnu_regs + i)
                                             for i, r in enumerate(regs)]
  save.append((store_add, ":key", ":pp", 100000))  # apart from the dialogue strings of the same player
  load.append((store_add, ":key", ":pp", 100000))
  for base in range(0, 68, 8):
    part = strings[base:base + 8]
    save += [(lua_set_top, 0), (lua_push_int, ":key"), (lua_push_int, base)] + [(lua_push_str, r) for r in part] + [
      (lua_call, "@coop_dlg_save_strings", 2 + len(part)), (lua_set_top, 0)]
    load += [(lua_set_top, 0), (lua_push_int, ":key"), (lua_push_int, base), (lua_call, "@coop_dlg_load_strings", 2)] + [
      (lua_to_str, r, i + 1) for i, r in enumerate(part)] + [(lua_set_top, 0)]
  out.append(("coop_mnu_regs_save", save))
  out.append(("coop_mnu_regs_load", load))
  return out


# ---------------------------------------------------------------------------
# Istemci
# ---------------------------------------------------------------------------
_BODY = s24
_FIRST = 25  # s25..s44 = secenek yazilari


def _key(text, number):
  return [(assign, reg20, number), (str_store_string, s23, text)]


coop_menu_client_scripts = [
  ("coop_client_nm_recv", [
    (multiplayer_cur_message_get_int, ":kind", 4),
    (try_begin),
      (neg|multiplayer_is_server),
      (multiplayer_is_campaign),
      (try_begin), (le, "$g_coop_nm_dict", 0), (dict_create, "$g_coop_nm_dict"), (try_end),
      (try_begin),
        (eq, ":kind", coop_menu_msg_begin),
        (multiplayer_cur_message_get_int, "$g_coop_nm_menu", 16),
        (multiplayer_cur_message_get_int, ":serial", 16),
        (multiplayer_cur_message_get_int, "$g_coop_nm_n", 8),
        (multiplayer_cur_message_get_int, "$g_coop_nm_mesh", 16),
        (assign, "$g_coop_nm_serial", -1),  # no picks until the menu is complete
        (assign, reg21, ":serial"),
      (else_try),
        (eq, ":kind", coop_menu_msg_text),
        (multiplayer_cur_message_get_int, ":idx", 8),
        (multiplayer_cur_message_get_int, ":more", 4),
        (multiplayer_cur_message_get_int, ":action", 8),
        (multiplayer_cur_message_get_int, ":arg", 16),
        (multiplayer_cur_message_get_string, s22),
        (assign, reg20, ":idx"),
        (str_store_string, s23, "@t{reg20}"),
        (try_begin),
          (eq, ":more", 1),
          (dict_get_str, s21, "$g_coop_nm_dict", s23),
          (str_store_string, s22, "@{s21}{s22}"),
        (try_end),
        (dict_set_str, "$g_coop_nm_dict", s23, s22),
        (str_store_string, s23, "@c{reg20}"), (dict_set_int, "$g_coop_nm_dict", s23, ":action"),
        (str_store_string, s23, "@a{reg20}"), (dict_set_int, "$g_coop_nm_dict", s23, ":arg"),
      (else_try),
        (eq, ":kind", coop_menu_msg_show),
        (multiplayer_cur_message_get_int, "$g_coop_nm_serial", 16),
        (assign, "$g_coop_nm_active", 1),
        (assign, "$g_coop_resting", 0),
        (assign, "$g_coop_load_close", 1),
        # v62c: a menu over an open talk took the keys from both and held the map after 'Leave'. The talk goes first,
        # coop_client_nm_poll opens the menu. The last words of a man stay until the click.
        (assign, "$g_coop_nm_wait", 0),
        (try_begin),
          (is_presentation_active, "prsnt_coop_dialog"),
          (neq, "$g_coop_give_open", 1),
          (assign, "$g_coop_nm_wait", 1),
          (try_begin), (eq, "$g_coop_dlg_close", 0), (assign, "$g_coop_dlg_kill", 1), (try_end),
        (else_try),
          (call_script, "script_coop_client_nm_show"),
        (try_end),
        (try_begin), (eq, "$g_coop_give_open", 1), (jump_to_menu, "mnu_coop_give"), (try_end), # v53: the lord of the hall waits for his men
      (else_try),
        (eq, ":kind", coop_menu_msg_close),
        (assign, ":was", "$g_coop_nm_active"),
        (assign, "$g_coop_nm_active", 0),
        (assign, "$g_coop_nm_lost", 0),
        (try_begin),
          (ge, "$g_coop_gar_wait", 2),
          (call_script, "script_coop_client_send_garrison_sync"),
        (try_end),
        (assign, "$g_coop_gar_wait", 0),
        (call_script, "script_coop_client_gar_limit", 0),
        (call_script, "script_coop_client_on_menu_leave"),
        (eq, ":was", 1),
        (jump_to_menu, "mnu_auto_return"),
      (else_try),
        (eq, ":kind", coop_menu_msg_rest),
        (multiplayer_cur_message_get_int, "$g_coop_resting", 4),
      (try_end),
    (try_end),
  ]),
  # Two equal menus take turns, so the engine always sees a change.
  ("coop_client_nm_show", [
    (assign, "$g_coop_nm_lost", 0),
    (try_begin),
      (eq, "$g_coop_nm_flip", 0),
      (assign, "$g_coop_nm_flip", 1),
      (jump_to_menu, "mnu_coop_native_a"),
    (else_try),
      (assign, "$g_coop_nm_flip", 0),
      (jump_to_menu, "mnu_coop_native_b"),
    (try_end),
  ]),
  ("coop_client_nm_entry", [
    (str_clear, _BODY),
    (try_begin),
      (eq, "$g_coop_nm_active", 1),
      (assign, "$g_coop_nm_lost", 0), (assign, "$g_coop_stall_window", 1),
      (try_begin), (gt, "$g_coop_in_center", 0), (call_script, "script_coop_client_check_trade"), (try_end),
      (try_begin), (gt, "$g_coop_nm_mesh", 0), (set_background_mesh, "$g_coop_nm_mesh"), (try_end),
      (assign, reg20, coop_menu_body),
      (str_store_string, s23, "@t{reg20}"),
      (dict_get_str, _BODY, "$g_coop_nm_dict", s23),
    ] + own_words(_BODY) + [
    (else_try),
      (change_screen_return),
    (try_end),
  ]),
  ("coop_client_nm_send", [
    (store_script_param_1, ":idx"),
    (store_and, ":serial", "$g_coop_nm_serial", 65535),
    (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
    (multiplayer_message_put_int, coop_msg_reg, ":serial", 16),
    (multiplayer_message_put_int, coop_msg_reg, ":idx", 8),
    (multiplayer_send_composite_message_to_server, coop_ev_c2s_menu_pick, coop_msg_reg),
  ]),
  ("coop_client_nm_pick", [
    (store_script_param_1, ":idx"),
    (call_script, "script_coop_client_window_flush"), # v53: a scene takes him as the server knows him, afterwards he is locked
    (try_begin),
      (eq, "$g_coop_nm_active", 1),
      (ge, "$g_coop_nm_serial", 0),
      (assign, reg20, ":idx"),
      (str_store_string, s23, "@c{reg20}"), (dict_get_int, ":action", "$g_coop_nm_dict", s23, 0),
      (str_store_string, s23, "@a{reg20}"), (dict_get_int, ":arg", "$g_coop_nm_dict", s23, 0),
      (try_begin),
        (eq, ":action", 0),
        (call_script, "script_coop_client_nm_send", ":idx"),
        (assign, "$g_coop_nm_serial", -1),  # one answer for each menu
      (else_try),
        (eq, ":action", coop_menu_do_market),
        (call_script, "script_cf_coop_client_open_market", ":arg"),
      (else_try),
        (eq, ":action", coop_menu_do_scene),
        (call_script, "script_coop_client_req_scene", "$current_town", ":arg"),
      (else_try),
        (eq, ":action", coop_menu_do_rest),
        (call_script, "script_coop_client_set_rest", ":arg"),
      (else_try),
        (eq, ":action", coop_menu_do_talk),
        (call_script, "script_coop_client_dlg_pick_any", ":arg"),
      (else_try),
        (eq, ":action", coop_menu_do_tournament),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_message_put_int, coop_msg_reg, ":arg", coop_bits_order),
        (multiplayer_message_put_int, coop_msg_reg, "$current_town", coop_bits_troop),
        (multiplayer_send_composite_message_to_server, coop_ev_c2s_tourn_reg, coop_msg_reg),
      (else_try),
        (eq, ":action", coop_menu_do_enterprise),
        (call_script, "script_cf_coop_client_market_request", coop_economy_enterprise, 0),
      (else_try),
        (this_or_next|eq, ":action", coop_menu_do_dungeon), # v46: the window of the garrison holds the prisoners too, as in Native
        (eq, ":action", coop_menu_do_garrison),
        (multiplayer_get_my_player, ":me"),
        (player_set_slot, ":me", slot_player_coop_garrison_view, "$current_town"),
        (player_set_slot, ":me", slot_player_coop_garrison_side, 1),
        (player_set_slot, ":me", slot_player_coop_garrison_pick, 0),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_message_put_int, coop_msg_reg, "$current_town", coop_bits_troop),
        (multiplayer_send_composite_message_to_server, coop_ev_c2s_garrison_req, coop_msg_reg),
      (else_try),
        # These open a menu of this client. The server session ends here.
        (call_script, "script_coop_client_nm_send", coop_menu_pick_local),
        (assign, "$g_coop_nm_active", 0),
        (try_begin),
          (eq, ":action", coop_menu_do_books),
          (jump_to_menu, "mnu_coop_camp_books"),
        (else_try),
          (eq, ":action", coop_menu_do_friends),
          (jump_to_menu, "mnu_coop_friends"),
        (else_try),
          (eq, ":action", coop_menu_do_cheat),
          (assign, "$g_coop_test_center", centers_begin),
          (jump_to_menu, "mnu_coop_developer"),
        (else_try),
          (jump_to_menu, "mnu_auto_return"),
          (eq, ":action", coop_menu_do_banner),
          (start_presentation, "prsnt_banner_selection"),
        (else_try),
          (eq, ":action", coop_menu_do_rename),
          (jump_to_menu, "mnu_auto_return"),
          (start_presentation, "prsnt_name_kingdom"),
        (try_end),
      (try_end),
    (try_end),
  ]),
  # Every 250 ms while a menu is open on the server. OUTPUT: reg0 = 1 -> a Native menu is open, stay in the settlement
  ("coop_client_nm_poll", [
    (assign, ":open", 0),
    (try_begin),
      (eq, "$g_coop_nm_active", 1),
      (assign, ":open", 1),
      (call_script, "script_coop_client_garrison_poll"),
      (try_begin),
        (eq, "$g_coop_nm_wait", 1), # v62c
        (neg|is_presentation_active, "prsnt_coop_dialog"),
        (assign, "$g_coop_nm_wait", 0),
        (call_script, "script_coop_client_nm_show"),
      (else_try),
        (eq, "$g_coop_nm_wait", 0),
        (eq, "$g_coop_gar_wait", 0),
        (map_free),
        (eq, "$nr_window", 0),
        (neg|is_presentation_active, "prsnt_coop_dialog"),
        (neg|is_presentation_active, "prsnt_coop_loading"),
        (val_add, "$g_coop_nm_lost", 1),
        (ge, "$g_coop_nm_lost", coop_menu_lost_polls),
        (call_script, "script_coop_client_nm_show"),
      (try_end),
    (try_end),
    (assign, reg0, ":open"),
  ]),
  # Old settlement and camp menus hand over to the bridge. OUTPUT: reg0 = 1 -> handed over
  ("coop_client_nm_redirect", [
    (store_script_param_1, ":camp"),
    (assign, ":moved", 0),
    (try_begin),
      (multiplayer_is_campaign),
      (neg|multiplayer_is_server),
      (try_begin),
        (eq, "$g_coop_nm_active", 1),
        (call_script, "script_coop_client_nm_show"),
        (assign, ":moved", 1),
      (else_try),
        (eq, ":camp", 1),
        (eq, "$g_coop_native_menus", 1),
        (call_script, "script_coop_client_nm_send", coop_menu_pick_camp),
        (change_screen_return),
        (assign, ":moved", 1),
      (else_try),
        (eq, ":camp", 2),
        (eq, "$g_coop_native_menus", 1),
        (call_script, "script_coop_client_nm_send", coop_menu_pick_reports),
        (change_screen_return),
        (assign, ":moved", 1),
      (try_end),
    (try_end),
    (assign, reg0, ":moved"),
  ]),
]


def coop_menu_client_menus():
  from header_game_menus import mnf_enable_hot_keys, mnf_scale_picture
  def options():
    return [("coop_nm_%d" % k, [
      (gt, "$g_coop_nm_n", k),
      (str_clear, _FIRST + k),
      (assign, reg20, k),
      (str_store_string, s23, "@t{reg20}"),
      (dict_get_str, _FIRST + k, "$g_coop_nm_dict", s23),
    ] + own_words(_FIRST + k), "{s%d}" % (_FIRST + k), [(call_script, "script_coop_client_nm_pick", k)]) for k in range(_MAX)]
  return [(name, mnf_enable_hot_keys | mnf_scale_picture, "{s24}", "none",
           [(call_script, "script_coop_client_nm_entry")], options()) for name in ("coop_native_a", "coop_native_b")]

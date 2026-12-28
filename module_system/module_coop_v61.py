# -*- coding: utf-8 -*-
# Co-op v61. How fast the map runs: 0 stops it, 1 is Native, 2 and 3 are two and three times as fast.
#
# The programs of the launcher (golauncher/files.go) multiply the time of the map with register 127 on the server and on
# every client, so the parties, the days, the wages and the food all keep step, as when one waits in Native. Nobody may lose
# a day while he fights: as long as a player is in a battle or in a scene the map cannot run faster than Native.
#
# Python 2.7 (Module System) and Python 3.
from header_common import *
from header_operations import *
from header_parties import *
from header_triggers import *
from module_constants import *
from module_coop_constants import *

_log = lambda text: [(str_store_string, s60, text), (call_script, "script_coop_server_log")]
_NOW = reg(coop_pace_register)


def _setting(key, target, default, allowed):
  return [
    (assign, target, default), (str_store_module_setting, s60, "@" + key, "@Coop"),
    (try_begin), (str_is_integer, s60), (str_to_num, ":wanted", s60)] + [(this_or_next|eq, ":wanted", one) for one in allowed[:-1]] + [(eq, ":wanted", allowed[-1])] + [
      (assign, target, ":wanted"),
    (try_end)]


_server = [
  # A world begins, or goes on: with the pace the host chose in the launcher.
  ("coop_pace_loaded", _setting("map_speed", "$g_coop_pace", 1, (1, 2, 3)) + _setting("map_speed_who", "$g_coop_pace_who", coop_pace_host, (coop_pace_host, coop_pace_all)) + [
    (assign, _NOW, 1), (assign, "$g_coop_pace_told", -1),
  ]),

  # Who fights or walks through a scene? OUTPUT: reg0 = troop of a player or -1
  ("coop_pace_busy", [
    (assign, ":who", -1),
    (store_add, ":end", "p_coop_player_00", coop_max_players),
    (try_for_range, ":party", "p_coop_player_00", ":end"),
      (eq, ":who", -1), (party_slot_ge, ":party", slot_party_coop_owner_uid, 1),
      (assign, ":busy", 0),
      (try_begin), # the scene goes on, an old mark does not count (coop_server_fix_stale_battle)
        (party_get_slot, ":scene", ":party", slot_party_coop_battle), (is_between, ":scene", 1, coop_battle_max_slots + 1),
        (store_add, ":meta", "p_coop_player_00", ":scene"), (val_sub, ":meta", 1),
        (party_slot_eq, ":meta", slot_battle_meta_active, 1),
        (party_get_slot, ":number", ":party", slot_party_coop_battle_id), (party_slot_eq, ":meta", slot_battle_meta_id, ":number"),
        (assign, ":busy", 1),
      (else_try), # a battle on the map
        (party_slot_ge, ":party", slot_party_coop_player, 1),
        (party_get_battle_opponent, ":foe", ":party"), (ge, ":foe", 0),
        (assign, ":busy", 1),
      (try_end),
      (eq, ":busy", 1),
      (store_sub, ":who", ":party", "p_coop_player_00"), (val_add, ":who", "trp_coop_player_00"),
    (try_end),
    (assign, reg0, ":who"),
  ]),

  # 151: the pace of the map. INPUT: player
  ("coop_pace_send", [
    (store_script_param_1, ":player"),
    (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
    # A HELLO can precede the first pace tick. Never serialize the -1 sentinel.
    (assign, ":pace", "$g_coop_pace_told"),
    (try_begin), (neg|is_between, ":pace", 0, coop_pace_most + 1), (assign, ":pace", 1), (try_end),
    (multiplayer_message_put_int, coop_msg_reg, ":pace", 4),
    (multiplayer_send_composite_message_to_player, ":player", coop_ev_s2c_pace, coop_msg_reg),
  ]),

  # s61 to everybody
  ("coop_pace_say", [
    (str_store_string_reg, s62, s61),
    (try_for_players, ":player", 1),
      (player_is_active, ":player"), (player_slot_ge, ":player", slot_player_coop_state, coop_state_hello_ok),
      (str_store_string_reg, s61, s62), (call_script, "script_coop_server_notice", ":player"),
    (try_end),
  ]),

  # The map stands still or goes on. INPUT: 1 = it stands
  ("coop_pace_hold", [
    (store_script_param_1, ":hold"),
    (try_begin),
      (eq, ":hold", 1), (neq, "$g_coop_world_paused", 1),
      (assign, "$g_coop_world_paused", 1),
      (get_campaign_time, "$g_coop_pause_time"), (set_fixed_point_multiplier, 100),
      (try_for_parties, ":pp"),
        (gt, ":pp", 0), (party_is_active, ":pp"), (neg|is_between, ":pp", centers_begin, centers_end),
        (party_get_position, pos61, ":pp"), (position_get_x, ":px", pos61), (position_get_y, ":py", pos61),
        (party_set_slot, ":pp", slot_party_coop_pause_x, ":px"), (party_set_slot, ":pp", slot_party_coop_pause_y, ":py"),
      (try_end),
  ] + _log("@[COOP] PAUSE_STATE: 1") + [
    (else_try),
      (eq, ":hold", 0), (eq, "$g_coop_world_paused", 1),
      (assign, "$g_coop_world_paused", 0),
      (get_campaign_time, "$g_coop_time_last"), (assign, "$g_coop_time_rem", 0),
  ] + _log("@[COOP] PAUSE_STATE: 0") + [
    (try_end),
  ]),

  # Somebody pressed 0, 1, 2 or 3. INPUT: player, pace
  ("coop_pace_asked", [
    (store_script_param, ":player", 1), (store_script_param, ":pace", 2),
    (player_get_party_id, ":party", ":player"), (player_get_troop_id, ":troop", ":player"),
    (assign, ":now", "$g_coop_pace"), (try_begin), (eq, "$g_coop_world_paused", 1), (assign, ":now", 0), (try_end),
    (try_begin),
      (neg|is_between, ":pace", 0, coop_pace_most + 1),
    (else_try),
      (neq, "$g_coop_pace_who", coop_pace_all), (neq, ":party", "$g_coop_host_party"),
      (str_store_string, s61, "str_coop_v61_host"), (call_script, "script_coop_server_notice", ":player"),
    (else_try),
      (eq, ":pace", ":now"), # nothing to do
    (else_try),
      (ge, ":pace", 2), (call_script, "script_coop_pace_busy"), (ge, reg0, 0),
      (str_store_troop_name, s1, reg0), (str_store_string, s61, "str_coop_v61_busy"), (call_script, "script_coop_server_notice", ":player"),
    (else_try),
      (str_store_troop_name, s1, ":troop"),
      (try_begin),
        (eq, ":pace", 0),
        (call_script, "script_coop_pace_hold", 1), (str_store_string, s61, "str_coop_v61_stops"),
      (else_try),
        (call_script, "script_coop_pace_hold", 0), (assign, "$g_coop_pace", ":pace"),
        (assign, reg1, ":pace"), (str_store_string, s61, "str_coop_v61_runs"),
      (try_end),
      (call_script, "script_coop_pace_say"),
      (assign, reg1, ":player"), (assign, reg2, ":pace"),
  ] + _log("@[COOP] HARITA_HIZI: {reg2} (player_no={reg1})") + [
    (try_end),
  ]),

  # With every tick of the server. The register is empty after a start and says how fast the engine runs.
  ("coop_pace_tick", [
    (try_begin),
      (neg|is_between, "$g_coop_pace", 1, coop_pace_most + 1), (assign, "$g_coop_pace", 1),
    (try_end),
    (try_begin),
      (ge, "$g_coop_pace", 2), (call_script, "script_coop_pace_busy"), (ge, reg0, 0),
      (assign, "$g_coop_pace", 1),
      (str_store_troop_name, s1, reg0), (str_store_string, s61, "str_coop_v61_back"), (call_script, "script_coop_pace_say"),
  ] + _log("@[COOP] HARITA_HIZI: 1 ({s1} savasta ya da sahnede)") + [
    (try_end),
    (assign, _NOW, "$g_coop_pace"),
    (try_begin), (eq, "$g_coop_world_paused", 1), (assign, _NOW, 1), (try_end), # it stands anyway (coop_server_realtime_tick)
    (assign, ":tell", "$g_coop_pace"), (try_begin), (eq, "$g_coop_world_paused", 1), (assign, ":tell", 0), (try_end),
    (try_begin),
      (neq, ":tell", "$g_coop_pace_told"), (assign, "$g_coop_pace_told", ":tell"),
      (try_for_players, ":player", 1),
        (player_is_active, ":player"), (player_slot_ge, ":player", slot_player_coop_state, coop_state_hello_ok),
        (call_script, "script_coop_pace_send", ":player"),
      (try_end),
    (try_end),
  ]),
]

# v61c: the register again in every frame of the map (module_triggers.py), whatever became of it in a scene.
pace_now = [
    (try_begin), (is_between, "$g_coop_pace_told", 1, coop_pace_most + 1), (assign, _NOW, "$g_coop_pace_told"), (else_try), (assign, _NOW, 1), (try_end),
]

_client = [
  # Apply 151 on receipt, including HELLO and forced slowdowns. The input
  # trigger does not run on an idle client. Pause is held by the server.
  ("coop_client_pace", [
    (multiplayer_cur_message_get_int, ":pace", 4),
    (try_begin),
      (is_between, ":pace", 0, coop_pace_most + 1),
      (assign, "$g_coop_pace_told", ":pace"),
      (val_max, ":pace", 1),
      (assign, _NOW, ":pace"),
    (try_end),
  ]),

  # The number row sends requests only. Ctrl shortcuts control the calendar.
  ("coop_client_pace_tick", [
    (assign, ":pace", -1),
    (try_begin),
      (eq, "$g_coop_boot_guard_done", 1), (eq, "$nr_window", 0),
      (eq, "$g_coop_creating_char", 0), (neg|is_presentation_active, "prsnt_coop_char_name"), (neg|is_presentation_active, "prsnt_name_kingdom"),
      (neg|is_presentation_active, "prsnt_coop_loading"), (neg|is_presentation_active, "prsnt_coop_chat"), (neg|is_presentation_active, "prsnt_coop_dialog"),
      (neg|key_is_down, key_left_control), (neg|key_is_down, key_right_control),
      (try_begin), (key_clicked, key_0), (assign, ":pace", 0),
      (else_try), (key_clicked, key_1), (assign, ":pace", 1),
      (else_try), (key_clicked, key_2), (assign, ":pace", 2),
      (else_try), (key_clicked, key_3), (assign, ":pace", 3), (try_end),
    (try_end),
    (try_begin),
      (ge, ":pace", 0), (val_add, ":pace", coop_pace_first),
      (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
      (multiplayer_message_put_int, coop_msg_reg, 6, coop_bits_order), (multiplayer_message_put_int, coop_msg_reg, ":pace", coop_bits_troop),
      (multiplayer_send_composite_message_to_server, coop_ev_c2s_camp_action, coop_msg_reg),
    (try_end),
  ]),
]

coop_v61_strings = [
  ("coop_v61_runs", "{s1} lets the map run at {reg1}x speed."),
  ("coop_v61_stops", "{s1} has stopped the map."),
  ("coop_v61_back", "{s1} is in a battle or in a scene, the map runs at normal speed again."),
  ("coop_v61_busy", "The map cannot run faster while {s1} is in a battle or in a scene."),
  ("coop_v61_host", "Only the host of this world may change the speed of the map."),
]
# v63, append only. Native remove_cattles_if_herd_is_close_to_party for a player: it spares the herd that anybody has to drive
# somewhere, the Native lines know one such herd. INPUT: party that gets the cattle, how many. OUTPUT: reg0
_herds = [
  ("coop_herd_arrives", [
    (store_script_param, ":to", 1), (store_script_param, ":wanted", 2),
    (assign, ":left", ":wanted"),
    (store_add, ":pl_end", "p_coop_player_00", coop_max_players),
    (try_for_parties, ":herd"),
      (gt, ":left", 0),
      (party_slot_eq, ":herd", slot_party_type, spt_cattle_herd),
      (store_distance_to_party_from_party, ":distance", ":herd", ":to"), (lt, ":distance", 3),
      (assign, ":errand", 0),
      (try_for_range, ":party", "p_coop_player_00", ":pl_end"),
        (eq, ":errand", 0), (party_slot_ge, ":party", slot_party_coop_owner_uid, 1),
        (call_script, "script_coop_life_center", ":party", "qst_move_cattle_herd", slot_quest_target_party),
        (eq, reg0, ":herd"),
        (assign, ":errand", 1),
      (try_end),
      (eq, ":errand", 0),
      (party_count_members_of_type, ":n", ":herd", "trp_cattle"),
      (try_begin),
        (le, ":n", ":left"), (remove_party, ":herd"),
      (else_try),
        (assign, ":n", ":left"), (party_remove_members, ":herd", "trp_cattle", ":n"),
      (try_end),
      (val_sub, ":left", ":n"),
      (party_slot_eq, ":to", slot_party_type, spt_village),
      (party_get_slot, ":cattle", ":to", slot_village_number_of_cattle), (val_add, ":cattle", ":n"),
      (party_set_slot, ":to", slot_village_number_of_cattle, ":cattle"),
    (try_end),
    (store_sub, reg0, ":wanted", ":left"),
  ]),
]

coop_v61_scripts = _server + _client + _herds

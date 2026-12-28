# -*- coding: utf-8 -*-
# Warband Co-op Campaign - Paket YAYIN, Kisim 2: savas (protokol v34)
#
# Savas sunucusu : birbirini bulamayan taraflar, dogmayan asker, oyuncunun askerinin hucumu, merdiven sirasi,
#                  kusatmaya disaridan gelenler, olu ya da baygin karari.
# Kampanya       : savastan cekilenin karsilasma menusune donmesi, ayni yerde suren savasa katilma.
# Istemci        : olum yazilari, Native emir ekrani (Backspace).
#
# Emir ekrani elle yazilmadi: _panel() Native "battle" sunumunu ve betiklerini derlemede cevirir. Degisen yalnizca
# "hangi asker benim" sorusu ve emrin sunucuya gitmesi.
#
# Python 2.7 (Module System) ve Python 3 ile uyumlu.
from header_common import *
from header_operations import *
from header_parties import *
from header_items import *
from header_mission_templates import *
from header_presentations import *
from header_triggers import *
from module_constants import *
from module_coop_constants import *

_T = coop_btl_agent_table
_PLAYERS_END = [(store_add, ":pl_end", "p_coop_player_00", coop_max_players)]
_LADDERS = ["spr_siege_ladder_%s%dm" % (kind, size) for kind in ("", "move_") for size in (6, 8, 10, 12, 14)]
_BATTLE = [(multiplayer_is_server), (neg|multiplayer_is_campaign), (eq, "$g_coop_btl_state", 1), (eq, "$g_coop_btl_mode", 0)]
# Hundredths of cosine and sine, the first free direction is taken.
_AROUND = ((100, 0), (94, 34), (94, -34), (77, 64), (77, -64), (50, 87), (50, -87))


def _log(text):
  return [(str_store_string, s60, text), (server_add_message_to_log, s60)]


def _campaign_log(text):
  return [(str_store_string, s60, text), (call_script, "script_coop_server_log")]


def _key(text, i=":i", j=":j"):
  return [(assign, reg20, i), (assign, reg21, j), (str_store_string, s51, text)]


def _direction():
  out = [(assign, ":cos", 100), (assign, ":sin", 0)]
  for k, (cos, sin) in enumerate(_AROUND):
    out += [(try_begin), (eq, ":turn", k), (assign, ":cos", cos), (assign, ":sin", sin), (try_end)]
  return out


_server = [
  # ---- who may be led to the enemy?
  # A man without a player always. The man of a player only while his class has the order to charge.
  # INPUT: agent. OUTPUT: reg0 = 1
  ("coop_btl_may_march", [
    (store_script_param_1, ":agent"),
    (assign, ":may", 1),
    (agent_get_group, ":chief", ":agent"),
    (try_begin),
      (ge, ":chief", 0),
      (assign, ":may", 0),
      (player_is_active, ":chief"),
      (agent_get_class, ":class", ":agent"),
      (val_clamp, ":class", 0, 9),
      (store_add, ":slot", slot_player_coop_btl_div_ord_begin, ":class"), # panel and our own keys
      (player_slot_eq, ":chief", ":slot", coop_btl_order_charge),
      (store_add, ":slot", slot_player_coop_btl_said, ":class"), # keys of the engine
      (player_slot_eq, ":chief", ":slot", 0),
      (assign, ":may", 1),
    (try_end),
    (assign, reg0, ":may"),
  ]),

  # An order of the engine (F keys). It replaces what the order screen said before.
  # INPUT: player, mordr_*, mask of the classes
  ("coop_btl_engine_order", [
    (store_script_param, ":player", 1),
    (store_script_param, ":order", 2),
    (store_script_param, ":mask", 3),
    (assign, ":kept", -1),
    (try_begin),
      (eq, ":order", mordr_charge),
      (assign, ":kept", 0),
    (else_try),
      (this_or_next|eq, ":order", mordr_hold), (this_or_next|eq, ":order", mordr_follow),
      (this_or_next|eq, ":order", mordr_advance), (this_or_next|eq, ":order", mordr_fall_back),
      (this_or_next|eq, ":order", mordr_stand_ground), (eq, ":order", mordr_retreat),
      (store_add, ":kept", ":order", 1),
    (try_end),
    (try_begin),
      (is_between, ":mask", 1, 512),
      (ge, ":kept", 0),
      (call_script, "script_coop_btl_let_go", ":player", ":mask"),
      (assign, ":has_hpos", 0),
      (try_begin),
        (eq, ":order", mordr_hold),
        (player_get_agent_id, ":pag", ":player"),
        (ge, ":pag", 0), (agent_is_active, ":pag"), (agent_is_alive, ":pag"),
        (agent_get_position, pos50, ":pag"),
        (assign, ":has_hpos", 1),
      (try_end),
      (assign, ":bit", 1),
      (try_for_range, ":class", 0, 9),
        (store_div, ":told", ":mask", ":bit"),
        (val_mod, ":told", 2),
        (val_mul, ":bit", 2),
        (eq, ":told", 1),
        (store_add, ":slot", slot_player_coop_btl_said, ":class"),
        (player_set_slot, ":player", ":slot", ":kept"),
        (store_add, ":slot", slot_player_coop_btl_div_ord_begin, ":class"),
        (player_set_slot, ":player", ":slot", coop_btl_order_charge), # = nothing of ours stands in its way
        # COOP v54: anchor Hold position to the player's actual spot so missed engine events never send troops to (0,0)
        (try_begin),
          (eq, ":order", mordr_hold), (eq, ":has_hpos", 1),
          (team_set_order_position, ":player", ":class", pos50),
        (try_end),
        # Absolute orders are safe to repeat if the engine's original event was missed.
        # Advance/fall back are relative and must not be issued twice.
        (try_begin),
          (neq, ":order", mordr_advance), (neq, ":order", mordr_fall_back),
          (team_get_movement_order, ":current", ":player", ":class"),
          (neq, ":current", ":order"),
          (team_give_order, ":player", ":class", ":order"),
        (try_end),
      (try_end),
      (assign, reg1, ":player"), (assign, reg2, ":order"), (assign, reg3, ":mask"),
      (store_application_time, reg4), (try_begin), (gt, "$g_coop_btl_fight_ms", 0), (val_sub, reg4, "$g_coop_btl_fight_ms"), (else_try), (assign, reg4, -1), (try_end),
      # v54d: into the file, players say that the first orders are lost
      (str_store_string, s60, "@[COOP] EMIR: oyuncu={reg1} emir={reg2} (0 dur, 1 izle, 2 hucum, 11 yerinde dur, 14 cekil) siniflar={reg3} an={reg4}ms"),
      (call_script, "script_coop_server_log"),
    (try_end),
  ]),

  # Release only the divisions that received this engine movement order. INPUT: player, class mask.
  ("coop_btl_let_go", [
    (store_script_param_1, ":player"),
    (store_script_param, ":mask", 2),
    (player_get_slot, ":party_idx", ":player", slot_player_coop_btl_pidx),
    (player_get_slot, ":side", ":player", slot_player_coop_battle_side),
    (assign, ":changed", 0),
    (try_for_agents, ":agent"),
      (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
      (agent_get_group, ":chief", ":agent"),
      (agent_get_team, ":team", ":agent"),
      (try_begin),
        (eq, ":team", ":side"), (agent_slot_eq, ":agent", slot_agent_coop_side, ":side"),
        (agent_slot_eq, ":agent", slot_agent_coop_party_idx, ":party_idx"),
        # The party row is authoritative even when the engine group was lost or reused.
        (try_begin),
          (neq, ":chief", ":player"), (agent_set_group, ":agent", ":player"),
          (agent_set_slot, ":agent", slot_agent_coop_sent, 0), (assign, ":changed", 1),
        (try_end),
        (try_begin),
          (agent_slot_eq, ":agent", slot_agent_is_running_away, 0),
          (agent_get_class, ":class", ":agent"), (is_between, ":class", 0, 9),
          (store_shl, ":bit", 1, ":class"),
          (store_div, ":selected", ":mask", ":bit"), (val_mod, ":selected", 2), (eq, ":selected", 1),
          (agent_set_slot, ":agent", slot_agent_coop_rush, 0),
          (agent_set_slot, ":agent", slot_agent_coop_queue, 0),
          (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 0),
          (agent_clear_scripted_mode, ":agent"), (agent_force_rethink, ":agent"),
        (try_end),
      (else_try),
        (eq, ":chief", ":player"),
        (agent_get_slot, ":other_idx", ":agent", slot_agent_coop_party_idx),
        (assign, ":owner", -1),
        (try_for_players, ":candidate", 1),
          (neq, ":candidate", ":player"),
          (player_slot_eq, ":candidate", slot_player_coop_btl_pidx, ":other_idx"),
          (player_slot_eq, ":candidate", slot_player_coop_battle_side, ":team"),
          (call_script, "script_cf_coop_order_owner", ":candidate"), (assign, ":owner", ":candidate"),
        (try_end),
        (agent_set_group, ":agent", ":owner"), (agent_set_slot, ":agent", slot_agent_coop_sent, 0),
        (assign, ":changed", 1),
      (try_end),
    (try_end),
    (try_begin), (eq, ":changed", 1), (call_script, "script_coop_btl_send_agents", -1), (try_end),
  ]),

  # INPUT: agent. OUTPUT: reg0 = nearest enemy or -1, reg1 = distance
  ("coop_btl_nearest_foe", [
    (store_script_param_1, ":agent"),
    (set_fixed_point_multiplier, 100),
    (agent_get_team, ":side", ":agent"),
    (agent_get_position, pos56, ":agent"),
    (assign, ":best", -1), (assign, ":least", 1000000),
    (try_for_agents, ":foe"),
      (agent_is_human, ":foe"),
      (agent_is_alive, ":foe"),
      (agent_get_team, ":other", ":foe"),
      (is_between, ":other", 0, 2),
      (neq, ":other", ":side"),
      (agent_slot_eq, ":foe", slot_agent_is_running_away, 0),
      (agent_get_position, pos57, ":foe"),
      (get_distance_between_positions, ":distance", pos56, pos57),
      (lt, ":distance", ":least"),
      (assign, ":least", ":distance"),
      (assign, ":best", ":foe"),
    (try_end),
    (assign, reg0, ":best"), (assign, reg1, ":least"),
  ]),

  # To the place where an enemy stands: unlike the middle of their army somebody can always walk there. INPUT: agent, enemy
  ("coop_btl_walk_to", [
    (store_script_param, ":agent", 1),
    (store_script_param, ":foe", 2),
    (agent_get_position, pos58, ":foe"),
    (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 1),
    (agent_set_scripted_destination, ":agent", pos58, 0, 0),
  ]),

  # Roughly how near are the two sides? INPUT: none. OUTPUT: reg0 = cm, -1 when one side has nobody on the field
  ("coop_btl_gap", [
    (set_fixed_point_multiplier, 100),
    (assign, ":n", 0), (assign, ":x", 0), (assign, ":y", 0),
    (try_for_agents, ":agent"),
      (agent_is_human, ":agent"), (agent_is_alive, ":agent"),
      (agent_get_team, ":team", ":agent"),
      (eq, ":team", 0),
      (agent_get_position, pos56, ":agent"),
      (position_get_x, ":ax", pos56), (position_get_y, ":ay", pos56),
      (val_add, ":n", 1), (val_add, ":x", ":ax"), (val_add, ":y", ":ay"),
    (try_end),
    (assign, ":least", -1),
    (try_begin),
      (gt, ":n", 0),
      (val_div, ":x", ":n"), (val_div, ":y", ":n"),
      (init_position, pos55),
      (position_set_x, pos55, ":x"), (position_set_y, pos55, ":y"),
      (position_set_z_to_ground_level, pos55),
      (try_for_range, ":turn", 0, 4), # their nearest man, our nearest to him, and once more
        (store_mod, ":want", ":turn", 2),
        (val_sub, ":want", 1), (val_mul, ":want", -1), # 1, 0, 1, 0
        (assign, ":least", 1000000), (assign, ":found", -1),
        (try_for_agents, ":agent"),
          (agent_is_human, ":agent"), (agent_is_alive, ":agent"),
          (agent_get_team, ":team", ":agent"),
          (eq, ":team", ":want"),
          (agent_get_position, pos56, ":agent"),
          (get_distance_between_positions, ":distance", pos55, pos56),
          (lt, ":distance", ":least"),
          (assign, ":least", ":distance"), (assign, ":found", ":agent"),
        (try_end),
        (try_begin), (lt, ":found", 0), (assign, ":least", -1), (else_try), (agent_get_position, pos55, ":found"), (try_end),
      (try_end),
    (try_end),
    (assign, reg0, ":least"),
  ]),

  # A battle where nobody finds anybody. After 30 seconds all who may go to the nearest enemy, after 60 those who
  # do not get forward are put down where the other side can see them. Once per second, before the other orders.
  ("coop_btl_apart_tick", [
    (try_begin),
  ] + _BATTLE + [
      (eq, "$g_coop_btl_had_player", 1),
      (gt, "$g_coop_btl_fight_ms", 0),
      (store_application_time, ":now"),
      (call_script, "script_coop_btl_gap"),
      (assign, ":gap", reg0),
      (store_sub, ":since", ":now", "$g_coop_btl_touch_ms"),
      (assign, ":before", "$g_coop_btl_rush"),
      (try_begin),
        (this_or_next|eq, "$g_coop_btl_apart_ms", 0),
        (this_or_next|lt, ":gap", coop_apart_cm), # also -1, the next wave is on its way
        (is_between, ":since", 0, 10000),
        (assign, "$g_coop_btl_apart_ms", ":now"),
        (assign, "$g_coop_btl_gap_best", 1000000),
      (else_try), # they are on their way to each other
        (store_sub, ":best", "$g_coop_btl_gap_best", 1000),
        (lt, ":gap", ":best"),
        (assign, "$g_coop_btl_gap_best", ":gap"),
        (eq, "$g_coop_btl_rush", 0),
        (assign, "$g_coop_btl_apart_ms", ":now"),
      (try_end),
      (store_sub, ":spent", ":now", "$g_coop_btl_apart_ms"),
      (assign, "$g_coop_btl_rush", 0),
      (try_begin), (ge, ":spent", coop_apart_bring_ms), (assign, "$g_coop_btl_rush", 2),
      (else_try), (ge, ":spent", coop_apart_rush_ms), (assign, "$g_coop_btl_rush", 1), (try_end),
      (try_begin),
        (neq, ":before", "$g_coop_btl_rush"),
        (assign, reg1, "$g_coop_btl_rush"), (assign, reg2, ":gap"), (assign, reg3, ":spent"),
  ] + _log("@[COOP-BTL] IZ-UZAK durum={reg1} (0 temas var, 1 en yakin dusmana yuru, 2 ilerlemeyeni tasi) aralik={reg2} cm, sure={reg3} ms") + [
      (try_end),
      (try_begin),
        (eq, "$g_coop_btl_rush", 0),
        (try_begin),
          (gt, ":before", 0),
          (try_for_agents, ":agent"),
            (agent_slot_eq, ":agent", slot_agent_coop_rush, 1),
            (agent_set_slot, ":agent", slot_agent_coop_rush, 0),
            (agent_is_alive, ":agent"),
            (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 0),
            (agent_clear_scripted_mode, ":agent"),
            (agent_force_rethink, ":agent"),
          (try_end),
        (try_end),
      (else_try),
        (try_for_range, ":side", 0, 2), # nobody waits on his hill any longer
          (store_mul, ":slot", ":side", 10),
          (val_add, ":slot", coop_war_tac),
          (troop_set_slot, _T, ":slot", 1),
          (val_add, ":slot", 1),
          (troop_set_slot, _T, ":slot", 0),
        (try_end),
        (assign, ":moved", 0),
        (try_for_agents, ":agent"),
          (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
          (agent_slot_eq, ":agent", slot_agent_is_running_away, 0),
          (agent_get_team, ":team", ":agent"),
          (is_between, ":team", 0, 2),
          (assign, ":waited", ":spent"),
          (try_begin),
            (eq, "$g_coop_btl_is_siege", 1), (eq, ":team", 1),
            (agent_slot_eq, ":agent", slot_agent_coop_outside, 0),
            (val_sub, ":waited", coop_apart_wall_ms),
          (try_end),
          (try_begin),
            (assign, ":goes", 0),
            (ge, ":waited", coop_apart_rush_ms),
            (call_script, "script_coop_btl_may_march", ":agent"),
            (eq, reg0, 1),
            (call_script, "script_coop_btl_nearest_foe", ":agent"),
            (assign, ":foe", reg0), (assign, ":distance", reg1),
            (ge, ":foe", 0),
            (assign, ":goes", 1),
          (try_end),
          (try_begin),
            (eq, ":goes", 0),
            (agent_set_slot, ":agent", slot_agent_coop_rush, 0),
          (else_try),
            (try_begin),
              (agent_slot_eq, ":agent", slot_agent_coop_rush, 0),
              (agent_set_slot, ":agent", slot_agent_coop_rush, 1),
              (agent_set_slot, ":agent", slot_agent_coop_was_ms, 0),
            (try_end),
            (call_script, "script_coop_btl_walk_to", ":agent", ":foe"),
            (agent_get_position, pos56, ":agent"),
            (position_get_x, ":x", pos56), (position_get_y, ":y", pos56),
            (agent_get_slot, ":was", ":agent", slot_agent_coop_was_ms),
            (store_sub, ":age", ":now", ":was"),
            (assign, ":mark", 0),
            (try_begin),
              (eq, ":was", 0),
              (assign, ":mark", 1),
            (else_try),
              (ge, ":age", 10000),
              (assign, ":mark", 1),
              (ge, ":waited", coop_apart_bring_ms),
              (ge, ":distance", coop_apart_cm),
              (agent_get_slot, ":ox", ":agent", slot_agent_coop_was_x),
              (agent_get_slot, ":oy", ":agent", slot_agent_coop_was_y),
              (copy_position, pos59, pos56),
              (position_set_x, pos59, ":ox"), (position_set_y, pos59, ":oy"),
              (get_distance_between_positions, ":way", pos56, pos59),
              (this_or_next|lt, ":way", 500),
              (ge, ":waited", 2 * coop_apart_bring_ms), # walks in circles
              (call_script, "script_coop_btl_bring", ":agent", ":foe", ":moved"),
              (val_add, ":moved", 1),
              (agent_get_position, pos56, ":agent"),
              (position_get_x, ":x", pos56), (position_get_y, ":y", pos56),
            (try_end),
            (eq, ":mark", 1),
            (agent_set_slot, ":agent", slot_agent_coop_was_ms, ":now"),
            (agent_set_slot, ":agent", slot_agent_coop_was_x, ":x"),
            (agent_set_slot, ":agent", slot_agent_coop_was_y, ":y"),
          (try_end),
        (try_end),
        (gt, ":moved", 0),
        (assign, reg1, ":moved"), (assign, reg2, ":gap"),
  ] + _log("@[COOP-BTL] IZ-UZAK yol bulamayan {reg1} asker dusmanin gorebilecegi yere alindi (aralik={reg2} cm)") + [
      (try_end),
    (try_end),
  ]),

  # An entry point of the scene 15 to 60 metres from the enemy: there is firm ground. Without one, 35 metres before him.
  # INPUT: agent, enemy, men moved before him
  ("coop_btl_bring", [
    (store_script_param, ":agent", 1),
    (store_script_param, ":foe", 2),
    (store_script_param, ":rank", 3),
    (set_fixed_point_multiplier, 100),
    (agent_get_position, pos57, ":foe"),
    (assign, ":best", 1000000), (assign, ":entry", -1),
    (try_for_range, ":k", 0, 64),
      (entry_point_get_position, pos50, ":k"),
      (position_get_x, ":x", pos50), (position_get_y, ":y", pos50),
      (this_or_next|neq, ":x", 0), (neq, ":y", 0),
      (get_distance_between_positions, ":distance", pos50, pos57),
      (is_between, ":distance", 1500, coop_apart_cm),
      (val_sub, ":distance", 3000), (val_abs, ":distance"),
      (lt, ":distance", ":best"),
      (assign, ":best", ":distance"), (assign, ":entry", ":k"),
    (try_end),
    (try_begin),
      (ge, ":entry", 0),
      (entry_point_get_position, pos50, ":entry"),
    (else_try),
      (agent_get_position, pos56, ":agent"),
      (get_distance_between_positions, ":distance", pos56, pos57),
      (val_max, ":distance", 1),
      (position_get_x, ":fx", pos57), (position_get_y, ":fy", pos57),
      (position_get_x, ":x", pos56), (position_get_y, ":y", pos56),
      (val_sub, ":x", ":fx"), (val_mul, ":x", 3500), (val_div, ":x", ":distance"), (val_add, ":x", ":fx"),
      (val_sub, ":y", ":fy"), (val_mul, ":y", 3500), (val_div, ":y", ":distance"), (val_add, ":y", ":fy"),
      (init_position, pos50),
      (position_set_x, pos50, ":x"), (position_set_y, pos50, ":y"),
      (position_set_z_to_ground_level, pos50),
    (try_end),
    (store_mod, ":dx", ":rank", 5), (val_sub, ":dx", 2), (val_mul, ":dx", 110),
    (store_div, ":dy", ":rank", 5), (val_mod, ":dy", 4), (val_mul, ":dy", -120),
    (position_move_x, pos50, ":dx"), (position_move_y, pos50, ":dy"),
    (agent_set_position, ":agent", pos50),
  ]),

  # A reserve that can never take the field must not keep the battle open. Nobody of it is dead or wounded.
  # INPUT: party row, stack, men, 1 = the engine did not create them / 2 = unknown troop / 3 = no wave took them
  ("coop_btl_unborn", [
    (store_script_param, ":i", 1),
    (store_script_param, ":j", 2),
    (store_script_param, ":men", 3),
    (store_script_param, ":why", 4),
  ] + _key("@p{reg20}_s{reg21}_rem") + [
    (dict_get_int, ":rem", "$g_coop_btl_dict", s51, 0),
    (val_sub, ":rem", ":men"), (val_max, ":rem", 0),
    (dict_set_int, "$g_coop_btl_dict", s51, ":rem"),
  ] + _key("@p{reg20}_s{reg21}_due") + [
    (dict_set_int, "$g_coop_btl_dict", s51, 0),
  ] + _key("@p{reg20}_s{reg21}_t") + [
    (dict_get_int, reg3, "$g_coop_btl_dict", s51, -1),
    (assign, reg1, ":i"), (assign, reg2, ":j"), (assign, reg4, ":men"), (assign, reg5, ":why"),
  ] + _log("@[COOP-BTL] IZ-DOGAMADI parti={reg1} yigin={reg2} asker={reg3} adet={reg4} neden={reg5} (1 motor dogurmadi, 2 asker bilinmiyor, 3 dalga almadi), siradan dusuldu"),
  ),

  # Every second, after the waves were planned: a side with nobody on the field whose reserve nobody calls.
  ("coop_btl_reserve_look", [
    (store_script_param_1, ":now"),
    (try_for_range, ":i", 0, "$g_coop_btl_num_p"), # a party whose player never came
  ] + _key("@p{reg20}_wait", j=0) + [
      (dict_get_int, ":wait", "$g_coop_btl_dict", s51, 0),
      (gt, ":wait", 0),
      (store_sub, ":spent", ":now", ":wait"),
      (neg|is_between, ":spent", 0, 2 * coop_wave_player_ms),
      (dict_set_int, "$g_coop_btl_dict", s51, 0),
    (try_end),
    (try_for_range, ":side", 0, 2),
      (call_script, "script_coop_btl_side_count", ":side"),
      (store_mul, ":slot", ":side", 10),
      (val_add, ":slot", coop_war_tac + 4),
      (try_begin),
        (this_or_next|gt, reg0, 0),
        (this_or_next|gt, reg2, 0),
        (le, reg1, 0),
        (troop_set_slot, _T, ":slot", 0),
      (else_try),
        (troop_slot_eq, _T, ":slot", 0),
        (troop_set_slot, _T, ":slot", ":now"),
      (else_try),
        (troop_get_slot, ":start", _T, ":slot"),
        (store_sub, ":spent", ":now", ":start"),
        (ge, ":spent", coop_unborn_ms),
        (troop_set_slot, _T, ":slot", 0),
        (try_for_range, ":i", 0, "$g_coop_btl_num_p"),
  ] + _key("@p{reg20}_side", j=0) + [
          (dict_get_int, ":own", "$g_coop_btl_dict", s51, 0),
          (eq, ":own", ":side"),
  ] + _key("@p{reg20}_n", j=0) + [
          (dict_get_int, ":stacks", "$g_coop_btl_dict", s51, 0),
          (try_for_range, ":j", 0, ":stacks"),
  ] + _key("@p{reg20}_s{reg21}_rem") + [
            (dict_get_int, ":men", "$g_coop_btl_dict", s51, 0),
            (gt, ":men", 0),
            (call_script, "script_coop_btl_unborn", ":i", ":j", ":men", 3),
          (try_end),
        (try_end),
      (try_end),
    (try_end),
  ]),

  # ---- siege
  # Does this man come from outside the walls? Only the garrison gets its men from inside, who rides to its rescue arrives far
  # behind the besiegers. The besiegers get all their men at their own camp. INPUT: party row, side (not used). OUTPUT: reg0 = 1
  ("coop_btl_outside", [
    (store_script_param, ":i", 1),
    (store_script_param, ":side", 2),
    (assign, ":out", 0),
    (try_begin),
      (eq, "$g_coop_btl_is_siege", 1),
  ] + _key("@p{reg20}_late", j=0) + [
      (dict_get_int, ":late", "$g_coop_btl_dict", s51, 0),
      (eq, ":late", 1),
  ] + _key("@p{reg20}_side", j=0) + [
      (dict_get_int, ":own", "$g_coop_btl_dict", s51, 0),
      (eq, ":own", 1),
      (assign, ":out", 1),
    (try_end),
    (assign, reg0, ":out"),
  ]),

  # A place outside, dry and inside the scene. The rescue (side 1) comes from far behind the camp of the besiegers, 90 metres and
  # less, or where the scene ends there, from its side. Never nearer than 120 metres to the breach if there is room. INPUT: side, number of the man. OUTPUT: pos50
  ("coop_btl_outer_place", [
    (store_script_param, ":side", 1),
    (store_script_param, ":k", 2),
    (set_fixed_point_multiplier, 100),
    (store_mul, ":base", ":side", 10),
    (val_add, ":base", coop_outer_row + 20),
    (try_begin),
      (troop_slot_eq, _T, ":base", 0),
      (entry_point_get_position, pos51, 10), # the breach
      (entry_point_get_position, pos52, 0),  # the camp
      (position_get_x, ":bx", pos51), (position_get_y, ":by", pos51),
      (position_get_x, ":x", pos52), (position_get_y, ":y", pos52),
      (position_get_z, ":camp_z", pos52),
      (get_distance_between_positions, ":length", pos51, pos52),
      (val_max, ":length", 1),
      (store_sub, ":ux", ":x", ":bx"), (val_mul, ":ux", 100), (val_div, ":ux", ":length"),
      (store_sub, ":uy", ":y", ":by"), (val_mul, ":uy", 100), (val_div, ":uy", ":length"),
      (assign, ":far", ":length"),
      (assign, ":rings", 6),
      (try_begin), (eq, ":side", 1), (val_add, ":far", coop_rescue_behind_cm), (assign, ":rings", 12), (try_end),
      (val_max, ":far", coop_outer_cm + 1000),
      (get_scene_boundaries, pos53, pos54),
      (position_get_x, ":min_x", pos53), (position_get_y, ":min_y", pos53),
      (position_get_x, ":max_x", pos54), (position_get_y, ":max_y", pos54),
      (val_add, ":min_x", 1500), (val_add, ":min_y", 1500), (val_sub, ":max_x", 1500), (val_sub, ":max_y", 1500),
      (assign, ":found", 0),
      (val_mul, ":rings", len(_AROUND)),
      (try_for_range, ":try", 0, ":rings"),
        (eq, ":found", 0),
        (store_div, ":ring", ":try", len(_AROUND)),
        (store_mod, ":turn", ":try", len(_AROUND)),
        (val_mul, ":ring", -1500),
        (store_add, ":radius", ":far", ":ring"),
  ] + _direction() + [
        (store_mul, ":vx", ":ux", ":cos"), (store_mul, ":z", ":uy", ":sin"), (val_sub, ":vx", ":z"), (val_div, ":vx", 100),
        (store_mul, ":vy", ":uy", ":cos"), (store_mul, ":z", ":ux", ":sin"), (val_add, ":vy", ":z"), (val_div, ":vy", 100),
        (store_mul, ":px", ":vx", ":radius"), (val_div, ":px", 100), (val_add, ":px", ":bx"),
        (store_mul, ":py", ":vy", ":radius"), (val_div, ":py", 100), (val_add, ":py", ":by"),
        (is_between, ":px", ":min_x", ":max_x"),
        (is_between, ":py", ":min_y", ":max_y"),
        (init_position, pos50),
        (position_set_x, pos50, ":px"), (position_set_y, pos50, ":py"),
        (position_set_z_to_ground_level, pos50),
        (position_get_z, ":pz", pos50),
        (ge, ":pz", 30), # not in the water
        (store_sub, ":climb", ":pz", ":camp_z"),
        (is_between, ":climb", -2500, 2500),
        (get_distance_between_positions, ":gap", pos50, pos52),
        (this_or_next|neq, ":side", 1),
        (ge, ":gap", coop_rescue_gap_cm), # not in the middle of their camp
        (assign, ":found", 1),
        (assign, ":x", ":px"), (assign, ":y", ":py"),
        (assign, ":ux", ":vx"), (assign, ":uy", ":vy"),
      (try_end),
      (troop_set_slot, _T, ":base", 1),
      (store_add, ":slot", ":base", 1), (troop_set_slot, _T, ":slot", ":x"),
      (store_add, ":slot", ":base", 2), (troop_set_slot, _T, ":slot", ":y"),
      (store_add, ":slot", ":base", 3), (troop_set_slot, _T, ":slot", ":ux"),
      (store_add, ":slot", ":base", 4), (troop_set_slot, _T, ":slot", ":uy"),
      (init_position, pos50),
      (position_set_x, pos50, ":x"), (position_set_y, pos50, ":y"),
      (position_set_z_to_ground_level, pos50),
      (get_distance_between_positions, reg3, pos50, pos51),
      (assign, reg1, ":side"), (assign, reg2, ":found"),
  ] + _log("@[COOP-BTL] KUSATMA disaridan gelenlerin yeri: taraf={reg1} bulundu={reg2} gedige uzaklik={reg3} cm") + [
    (try_end),
    (store_add, ":slot", ":base", 1), (troop_get_slot, ":x", _T, ":slot"),
    (store_add, ":slot", ":base", 2), (troop_get_slot, ":y", _T, ":slot"),
    (store_add, ":slot", ":base", 3), (troop_get_slot, ":ux", _T, ":slot"),
    (store_add, ":slot", ":base", 4), (troop_get_slot, ":uy", _T, ":slot"),
    # Rows of ten, side by side. They look at the walls from there.
    (store_mod, ":right", ":k", 10), (val_mul, ":right", 180), (val_sub, ":right", 810),
    (store_div, ":back", ":k", 10), (val_mod, ":back", 5), (val_mul, ":back", 200),
    (store_mul, ":dx", ":ux", ":back"), (store_mul, ":z", ":uy", ":right"), (val_add, ":dx", ":z"), (val_div, ":dx", 100),
    (store_mul, ":dy", ":uy", ":back"), (store_mul, ":z", ":ux", ":right"), (val_sub, ":dy", ":z"), (val_div, ":dy", 100),
    (val_add, ":x", ":dx"), (val_add, ":y", ":dy"),
    (init_position, pos50),
    (position_set_x, pos50, ":x"), (position_set_y, pos50, ":y"),
    (position_set_z_to_ground_level, pos50),
  ]),

  # The besiegers before the wall. A few for each ladder go to the breach, the others stand back until it is their
  # turn. Who is up there looks for the nearest enemy himself. Once per second, only in a siege.
  ("coop_btl_storm_tick", [
    (set_fixed_point_multiplier, 100),
    (assign, ":ladders", 0),
  ] + sum([[(scene_prop_get_num_instances, ":n", prop), (val_add, ":ladders", ":n")] for prop in _LADDERS], []) + [
    (store_mul, ":places", ":ladders", coop_queue_per_ladder),
    (try_begin), (eq, ":ladders", 0), (assign, ":places", 1000), (try_end), # v46: a tower or a breach, nobody waits
    (store_application_time, ":now"),
    (entry_point_get_position, pos55, 10),
    (entry_point_get_position, pos52, 0),
    (position_get_x, ":bx", pos55), (position_get_y, ":by", pos55),
    (position_get_x, ":ux", pos52), (position_get_y, ":uy", pos52),
    (val_sub, ":ux", ":bx"), (val_sub, ":uy", ":by"),
    (get_distance_between_positions, ":length", pos52, pos55),
    (val_max, ":length", 1),
    (val_mul, ":ux", 100), (val_div, ":ux", ":length"),
    (val_mul, ":uy", 100), (val_div, ":uy", ":length"),
    # Who has a place before the wall already?
    (try_for_agents, ":agent"),
      (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
      (agent_get_team, ":team", ":agent"),
      (eq, ":team", 0),
      (agent_slot_eq, ":agent", slot_agent_coop_queue, 1),
      (agent_get_position, pos56, ":agent"),
      (get_distance_between_positions, ":distance", pos55, pos56),
      (ge, ":distance", coop_siege_breach_cm), # he is not up yet
      (agent_get_slot, ":since", ":agent", slot_agent_coop_queue_ms), (store_sub, ":spent", ":now", ":since"),
      (lt, ":spent", coop_queue_turn_ms), # v46: whoever is held up somewhere no longer keeps the others back
      (call_script, "script_coop_btl_may_march", ":agent"), (eq, reg0, 1), # nor the men a player lets wait
      (val_sub, ":places", 1),
    (try_end),
    (assign, ":k", 0),
    (try_for_agents, ":agent"),
      (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
      (agent_get_team, ":team", ":agent"),
      (eq, ":team", 0),
      (agent_slot_eq, ":agent", slot_agent_coop_rush, 0),
      (call_script, "script_coop_btl_may_march", ":agent"),
      (eq, reg0, 1),
      (agent_get_position, pos56, ":agent"),
      (get_distance_between_positions, ":distance", pos55, pos56),
      (try_begin), # nobody rides up a ladder
        (lt, ":distance", coop_queue_dismount_cm),
        (agent_get_horse, ":horse", ":agent"),
        (ge, ":horse", 0),
        (agent_set_horse, ":agent", -1),
        (remove_agent, ":horse"),
      (try_end),
      (try_begin),
        (agent_slot_eq, ":agent", slot_agent_coop_queue, 0),
        (gt, ":places", 0),
        (is_between, ":distance", coop_siege_breach_cm, coop_queue_wait_cm + 2500),
        (val_sub, ":places", 1),
        (agent_set_slot, ":agent", slot_agent_coop_queue, 1), (agent_set_slot, ":agent", slot_agent_coop_queue_ms, ":now"),
        (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 0), # a new goal below
      (try_end),
      (assign, ":goal", 0), # 1 = the breach, 2 = wait, 3 = the nearest enemy
      (assign, ":foe", -1),
      (try_begin),
        (lt, ":distance", coop_siege_breach_cm),
        (call_script, "script_coop_btl_nearest_foe", ":agent"),
        (assign, ":foe", reg0),
        (ge, ":foe", 0),
        (gt, reg1, 1200), # nearer ones he sees himself
        (assign, ":goal", 3),
      (else_try),
        (ge, ":distance", coop_siege_breach_cm),
        (assign, ":goal", 1),
        (agent_slot_eq, ":agent", slot_agent_coop_queue, 0),
        (lt, ":places", 1),
        (assign, ":goal", 2),
      (try_end),
      (try_begin),
        (eq, ":goal", 0),
        (try_begin),
          (agent_slot_eq, ":agent", slot_agent_is_in_scripted_mode, 1),
          (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 0),
          (agent_clear_scripted_mode, ":agent"),
        (try_end),
      (else_try),
        (eq, ":goal", 3),
        (call_script, "script_coop_btl_walk_to", ":agent", ":foe"),
      (else_try),
        (eq, ":goal", 1),
        (agent_slot_eq, ":agent", slot_agent_is_in_scripted_mode, 0),
        (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 1),
        (copy_position, pos58, pos55),
        (store_mod, ":dx", ":agent", 5), (val_sub, ":dx", 2), (val_mul, ":dx", 70),
        (position_move_x, pos58, ":dx"),
        (agent_set_scripted_destination, ":agent", pos58, 0, 0),
      (else_try),
        (eq, ":goal", 2),
        (store_mod, ":right", ":k", 12), (val_mul, ":right", 170), (val_sub, ":right", 935),
        # They stand to the left and to the right. The way to the ladders stays open for those whose turn it is.
        (try_begin), (ge, ":right", 0), (val_add, ":right", 400), (else_try), (val_sub, ":right", 400), (try_end),
        (store_div, ":back", ":k", 12), (val_mul, ":back", 200), (val_add, ":back", coop_queue_wait_cm),
        (val_add, ":k", 1),
        (store_mul, ":x", ":ux", ":back"), (store_mul, ":z", ":uy", ":right"), (val_add, ":x", ":z"), (val_div, ":x", 100), (val_add, ":x", ":bx"),
        (store_mul, ":y", ":uy", ":back"), (store_mul, ":z", ":ux", ":right"), (val_sub, ":y", ":z"), (val_div, ":y", 100), (val_add, ":y", ":by"),
        (init_position, pos58),
        (position_set_x, pos58, ":x"), (position_set_y, pos58, ":y"),
        (position_set_z_to_ground_level, pos58),
        (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 1),
        (agent_set_scripted_destination, ":agent", pos58, 1, 0),
      (try_end),
    (try_end),
    (call_script, "script_coop_btl_unstick_tick"),
    (set_fixed_point_multiplier, 100),
    # Who came to the rescue falls on the besiegers from behind.
    (try_for_agents, ":agent"),
      (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
      (agent_get_team, ":team", ":agent"),
      (eq, ":team", 1),
      (agent_slot_eq, ":agent", slot_agent_coop_outside, 1),
      (agent_slot_eq, ":agent", slot_agent_coop_rush, 0),
      (call_script, "script_coop_btl_may_march", ":agent"),
      (eq, reg0, 1),
      (call_script, "script_coop_btl_nearest_foe", ":agent"),
      (ge, reg0, 0),
      (try_begin),
        (gt, reg1, 1200),
        (call_script, "script_coop_btl_walk_to", ":agent", reg0),
      (else_try),
        (agent_slot_eq, ":agent", slot_agent_is_in_scripted_mode, 1),
        (agent_set_slot, ":agent", slot_agent_is_in_scripted_mode, 0),
        (agent_clear_scripted_mode, ":agent"),
      (try_end),
    (try_end),
  ]),

  # ---- dead or only unconscious
  # ti_on_agent_hit. INPUT: who was hit, who hit him, kind of damage
  ("coop_btl_blow", [
    (store_script_param, ":hurt", 1),
    (store_script_param, ":from", 2),
    (store_script_param, ":kind", 3),
    (try_begin),
      (eq, "$g_coop_btl_mode", 0),
      (ge, ":hurt", 0), (ge, ":from", 0),
      (neq, ":hurt", ":from"),
      (agent_is_active, ":hurt"), (agent_is_active, ":from"),
      (agent_is_human, ":hurt"),
      (assign, ":blunt", 0),
      (try_begin),
        (this_or_next|eq, ":kind", blunt),
        (neg|agent_is_human, ":from"), # run over by a horse
        (assign, ":blunt", 1),
      (try_end),
      (agent_set_slot, ":hurt", slot_agent_coop_blunt, ":blunt"),
      (agent_get_team, ":a", ":hurt"), (agent_get_team, ":b", ":from"),
      (neq, ":a", ":b"),
      (store_application_time, "$g_coop_btl_touch_ms"),
    (try_end),
  ]),

  # The engine kills everybody in multiplayer. Native: heroes and whoever a blunt weapon fells only lose consciousness,
  # the others survive with 25 of 100, four more for each level of the best surgeon in their party.
  # INPUT: agent, what the engine says. OUTPUT: reg0 = 1 unconscious
  ("coop_btl_survives", [
    (store_script_param, ":agent", 1),
    (store_script_param, ":wounded", 2),
    (try_begin),
      (eq, ":wounded", 0),
      (agent_get_troop_id, ":troop", ":agent"),
      (try_begin),
        (this_or_next|troop_is_hero, ":troop"),
        (this_or_next|agent_slot_eq, ":agent", slot_agent_coop_is_player, 1),
        (agent_slot_eq, ":agent", slot_agent_coop_blunt, 1),
        (assign, ":wounded", 1),
      (else_try),
        (agent_get_slot, ":i", ":agent", slot_agent_coop_party_idx),
  ] + _key("@p{reg20}_surgery", j=0) + [
        (dict_get_int, ":save", "$g_coop_btl_dict", s51, 0),
        (val_mul, ":save", 4),
        (val_add, ":save", 25),
        (store_random_in_range, ":luck", 0, 100),
        (lt, ":luck", ":save"),
        (assign, ":wounded", 1),
      (try_end),
    (try_end),
    (assign, reg0, ":wounded"),
  ]),

  # 245: everybody reads the same decision that goes into the result. INPUT: dead, killer, 1 = unconscious
  ("coop_btl_tell_fallen", [
    (store_script_param, ":dead", 1),
    (store_script_param, ":killer", 2),
    (store_script_param, ":wounded", 3),
    (val_add, ":killer", 1),
    (val_clamp, ":killer", 0, 65536),
    (try_for_players, ":player", 1),
      (player_is_active, ":player"),
      (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
      (multiplayer_message_put_int, coop_msg_reg, ":dead", 16),
      (multiplayer_message_put_int, coop_msg_reg, ":killer", 16),
      (multiplayer_message_put_int, coop_msg_reg, ":wounded", 4),
      (multiplayer_send_composite_message_to_player, ":player", coop_ev_btl_s2c_fallen, coop_msg_reg),
    (try_end),
  ]),

  # Native cf_check_enemies_nearby: a living man cannot leave with an enemy within 15 metres. INPUT: player. OUTPUT: reg0 = 1 he may
  ("coop_btl_may_leave", [
    (store_script_param_1, ":player"),
    (assign, ":may", 1),
    (try_begin),
      (eq, "$g_coop_btl_mode", 0),
      (eq, "$g_coop_btl_state", 1),
      (player_get_agent_id, ":agent", ":player"),
      (ge, ":agent", 0),
      (agent_is_active, ":agent"),
      (agent_is_alive, ":agent"),
      (agent_slot_eq, ":agent", slot_agent_coop_is_player, 1), # v48: who only leads a soldier now has fallen already
      (call_script, "script_coop_btl_nearest_foe", ":agent"),
      (ge, reg0, 0),
      (le, reg1, coop_enemy_near_cm),
      (assign, ":may", 0),
    (try_end),
    (assign, reg0, ":may"),
  ]),
]

_campaign = [
  # ---- back from a battle the player ran from
  # The result is applied. Who met the enemy in the encounter menu returns there, as after a Native retreat.
  # INPUT: player party, enemy who led the other side, own losses, losses of the enemy
  ("coop_back_note", [
    (store_script_param, ":pp", 1),
    (store_script_param, ":enemy", 2),
    (store_script_param, ":own", 3),
    (store_script_param, ":foe", 4),
    (party_set_slot, ":pp", slot_party_coop_back_enemy, 0),
    (store_add, ":mark", ":enemy", 1),
    (try_begin),
      (eq, "$g_coop_native_menus", 1),
      (gt, ":enemy", 0),
      (party_slot_eq, ":pp", slot_party_coop_back_from, ":mark"),
      (party_set_slot, ":pp", slot_party_coop_back_own, ":own"),
      (party_set_slot, ":pp", slot_party_coop_back_foe, ":foe"),
      (party_set_slot, ":pp", slot_party_coop_back_ms, 0),
      (party_set_slot, ":pp", slot_party_coop_back_enemy, ":mark"),
    (try_end),
    (party_set_slot, ":pp", slot_party_coop_back_from, 0),
  ]),

  # Is this enemy still in front of him? INPUT: player party, enemy. OUTPUT: reg0 = 1
  ("coop_back_faces", [
    (store_script_param, ":pp", 1),
    (store_script_param, ":enemy", 2),
    (assign, ":faces", 0),
  ] + _PLAYERS_END + [
    (try_begin),
      (gt, ":enemy", 0),
      (party_is_active, ":enemy"),
      (neg|is_between, ":enemy", centers_begin, centers_end),
      (neg|is_between, ":enemy", "p_coop_player_00", ":pl_end"),
      (party_slot_eq, ":enemy", slot_party_coop_battle, 0),
      (party_slot_eq, ":enemy", slot_party_coop_mnu_gang, 0),
      (this_or_next|party_slot_eq, ":enemy", slot_party_coop_interact_with, 0),
      (party_slot_eq, ":enemy", slot_party_coop_interact_with, ":pp"),
      (party_slot_eq, ":pp", slot_party_coop_battle, 0),
      (party_slot_eq, ":pp", slot_party_coop_captive, 0),
      (call_script, "script_party_count_fit_for_battle", ":enemy"),
      (gt, reg0, 0),
      (store_distance_to_party_from_party, ":distance", ":pp", ":enemy"),
      (le, ":distance", 3),
      (assign, ":faces", 1),
    (try_end),
    (assign, reg0, ":faces"),
  ]),

  # Every 250 ms on the campaign server. The enemy waits until the player is back on the map, a minute at most.
  ("coop_back_tick", [
    (store_application_time, ":now"),
  ] + _PLAYERS_END + [
    (try_for_range, ":pp", "p_coop_player_00", ":pl_end"),
      (party_slot_ge, ":pp", slot_party_coop_back_enemy, 1),
      (party_get_slot, ":enemy", ":pp", slot_party_coop_back_enemy),
      (val_sub, ":enemy", 1),
      (party_get_slot, ":start", ":pp", slot_party_coop_back_ms),
      (try_begin),
        (eq, ":start", 0),
        (assign, ":start", ":now"),
        (party_set_slot, ":pp", slot_party_coop_back_ms, ":now"),
      (try_end),
      (store_sub, ":spent", ":now", ":start"),
      (call_script, "script_coop_back_near", ":pp", ":enemy"), # v51
      (call_script, "script_coop_back_faces", ":pp", ":enemy"),
      (try_begin),
        (this_or_next|eq, reg0, 0),
        (neg|is_between, ":spent", 0, coop_back_wait_ms),
        (call_script, "script_coop_back_lost", ":pp", ":enemy", ":spent", reg0),
        (call_script, "script_coop_back_end", ":pp", ":enemy"),
      (else_try),
        (try_begin),
          (party_slot_eq, ":enemy", slot_party_coop_encounter_locked, 0),
          (call_script, "script_nr_encounter_lock", ":enemy"),
        (try_end),
        (party_get_slot, ":player", ":pp", slot_party_coop_player),
        (gt, ":player", 0),
        (val_sub, ":player", 1),
        (player_is_active, ":player"),
        (player_slot_ge, ":player", slot_player_coop_state, coop_state_hello_ok),
        (party_slot_eq, ":pp", slot_party_coop_post_btl_ready, 0), # the losses were shown
        (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
        (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
        (party_slot_eq, ":pp", slot_party_coop_mnu_pending, 0),
        (player_slot_eq, ":player", slot_player_coop_center, 0),
        (player_slot_eq, ":player", slot_player_coop_wait_slot, 0),
        (party_set_slot, ":pp", slot_party_coop_back_enemy, 0),
        (call_script, "script_coop_back_open", ":player", ":pp", ":enemy"),
      (try_end),
    (try_end),
  ]),

  # Nothing comes of it. INPUT: player party, enemy
  ("coop_back_end", [
    (store_script_param, ":pp", 1),
    (store_script_param, ":enemy", 2),
    (party_set_slot, ":pp", slot_party_coop_back_enemy, 0),
    (try_begin),
      (gt, ":enemy", 0),
      (party_is_active, ":enemy"),
      (party_slot_eq, ":enemy", slot_party_coop_encounter_locked, 1),
      (party_slot_eq, ":enemy", slot_party_coop_battle, 0),
      (party_slot_eq, ":enemy", slot_party_coop_interact_with, 0),
      (call_script, "script_nr_encounter_unlock", ":enemy"),
    (try_end),
  ]),

  # The Native menu, second turn: $new_encounter is 0 and who could not leave before cannot leave now.
  # INPUT: player, his party, enemy
  ("coop_back_open", [
    (store_script_param, ":player", 1),
    (store_script_param, ":pp", 2),
    (store_script_param, ":enemy", 3),
    (party_get_slot, ":own", ":pp", slot_party_coop_back_own),
    (party_get_slot, ":foe", ":pp", slot_party_coop_back_foe),
    (call_script, "script_coop_back_end", ":pp", ":enemy"), # the lock of the encounter takes its place
    (party_set_slot, ":pp", slot_party_coop_interact_cd, 0),
    (call_script, "script_coop_server_map_interact_start", ":player", ":enemy"),
    (assign, ":ok", reg0),
    (try_begin),
      (eq, ":ok", 1),
      (party_set_slot, ":pp", coop_menu_glob_slot("$new_encounter"), 0),
      (party_set_slot, ":pp", coop_menu_glob_slot("$g_battle_result"), 0),
      (party_set_slot, ":pp", coop_menu_glob_slot("$g_leave_encounter"), 0),
      (party_set_slot, ":pp", coop_menu_glob_slot("$g_enemy_surrenders"), 0),
      (party_set_slot, ":pp", coop_menu_glob_slot("$g_encountered_party_2"), -1),
      # "We can leave battle only after some troops have been killed." The menu reads these two.
      (party_set_slot, ":pp", slot_party_coop_back_own, ":own"),
      (party_set_slot, ":pp", slot_party_coop_back_foe, ":foe"),
      (call_script, "script_coop_mnu_open", ":player", "mnu_simple_encounter", ":enemy", 0),
      (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
      (party_slot_eq, ":pp", slot_party_coop_captive, 0), # who has nobody left is taken prisoner, as in Native
      (call_script, "script_coop_server_map_interact_end", ":pp", 0),
    (try_end),
    (assign, reg1, ":pp"), (assign, reg2, ":enemy"), (assign, reg3, ":ok"), (assign, reg4, ":own"), (assign, reg5, ":foe"),
  ] + _campaign_log("@[COOP] SAVASTAN_DONUS: parti=#{reg1} dusman=#{reg2} karsilasma={reg3} kayip={reg4} dusman kaybi={reg5}")),

  # party_count_members_with_full_health of the party as it was before the battle: the Native backup parties belong to
  # whoever met somebody last. INPUT: player party, 0 = his own / 1 = the enemy. OUTPUT: reg0
  ("coop_back_count", [
    (store_script_param, ":pp", 1),
    (store_script_param, ":which", 2),
    (party_get_slot, ":party", ":pp", slot_party_coop_mnu_target),
    (party_get_slot, ":lost", ":pp", slot_party_coop_back_foe),
    (try_begin),
      (eq, ":which", 0),
      (assign, ":party", ":pp"),
      (party_get_slot, ":lost", ":pp", slot_party_coop_back_own),
    (try_end),
    (assign, reg0, 0),
    (try_begin), (gt, ":party", 0), (party_is_active, ":party"),
      (call_script, "script_party_count_members_with_full_health", ":party"),
    (try_end),
    (val_add, reg0, ":lost"),
  ]),

  # ---- one place, one battle
  # A battle about this place runs already, perhaps before its gates: the choice of the menu leads into it.
  # INPUT: player, party in the battle, 1 = against him. OUTPUT: reg0 = 1 -> nothing else to do
  ("coop_def_running", [
    (store_script_param, ":player", 1),
    (store_script_param, ":fighter", 2),
    (store_script_param, ":against", 3),
    (assign, ":running", 0),
    (try_begin),
      (gt, ":fighter", 0),
      (party_is_active, ":fighter"),
      (call_script, "script_coop_server_fix_stale_battle", ":fighter", 0),
      (party_get_slot, ":lock", ":fighter", slot_party_coop_battle),
      (is_between, ":lock", 1, coop_battle_max_slots + 1),
      (store_add, ":meta", "p_coop_player_00", ":lock"),
      (val_sub, ":meta", 1),
      (party_slot_eq, ":meta", slot_battle_meta_active, 1),
      (party_slot_eq, ":meta", slot_battle_meta_mode, 0),
      (party_get_slot, ":side", ":fighter", slot_party_coop_battle_side),
      (try_begin), (eq, ":against", 1), (val_sub, ":side", 1), (val_mul, ":side", -1), (try_end),
      (call_script, "script_coop_def_reinforce", ":player", ":fighter", ":side"),
      (assign, reg3, reg0),
      (assign, ":running", 1),
      (assign, reg1, ":player"), (assign, reg2, ":fighter"), (assign, reg4, ":side"),
  ] + _campaign_log("@[COOP] SUREN_SAVASA_KATILMA: oyuncu={reg1} savasan=#{reg2} taraf={reg4} girdi={reg3}") + [
    (try_end),
    (assign, reg0, ":running"),
  ]),
]

_client = [
  # 245
  ("coop_client_fallen", [
    (multiplayer_cur_message_get_int, ":dead", 16),
    (multiplayer_cur_message_get_int, ":killer", 16),
    (multiplayer_cur_message_get_int, ":wounded", 4),
    (val_sub, ":killer", 1),
    (try_begin),
      (agent_is_active, ":dead"),
      (store_add, ":fell", ":wounded", 1),
      (agent_set_slot, ":dead", slot_agent_coop_fell, ":fell"),
    (try_end),
    (call_script, "script_coop_client_kill_line", ":dead", ":killer", ":wounded"),
  ]),

  # ti_on_order_issued on the client, 249: the server does not say what the F keys of the engine told the men.
  # INPUT: order, agent who gave it
  ("coop_client_engine_order", [
    (store_script_param, ":order", 1),
    (store_script_param, ":from", 2),
    (try_begin),
      (eq, "$g_coop_cur_battle_mode", 0),
      (eq, "$g_coop_btl_native_orders", 1),
      (multiplayer_get_my_player, ":me"),
      (ge, ":me", 0),
      (player_get_agent_id, ":mine", ":me"),
      (ge, ":mine", 0),
      (this_or_next|eq, ":from", ":mine"),
      (lt, ":from", 0),
      (is_between, ":order", 0, 32),
      (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
      (multiplayer_message_put_int, coop_msg_reg, ":order", coop_bits_tact_ord),
      (multiplayer_message_put_int, coop_msg_reg, "$g_coop_ord_mask", 10),
      (multiplayer_send_composite_message_to_server, coop_ev_btl_c2s_engine_order, coop_msg_reg),
      (call_script, "script_coop_panel_note", ":order", "$g_coop_ord_mask"),
    (try_end),
  ]),

  # Every frame: which classes listen to the keys? Native: 1-9 one class, 0 everybody.
  ("coop_client_order_classes", [
    (try_begin),
      (game_key_clicked, gk_everyone_hear),
      (assign, "$g_coop_ord_mask", 511),
    (try_end),
  ] + sum([[(try_begin), (game_key_clicked, key), (assign, "$g_coop_ord_mask", 1 << k), (try_end)] for k, key in enumerate(
      (gk_group0_hear, gk_group1_hear, gk_group2_hear, gk_group3_hear, gk_group4_hear, gk_group5_hear, gk_group6_hear,
       gk_group7_hear, gk_group8_hear))], [])
  + [(call_script, "script_coop_client_order_whose")]), # v57: the flag of F1 is coop_client_flag_frame

  # ---- order screen
  # Backspace. Native common_battle_order_panel.
  ("coop_panel_open", [
    (try_begin),
      (eq, "$g_coop_cur_battle_mode", 0),
      (eq, "$g_coop_btl_returning", 0),
      (neg|is_presentation_active, "prsnt_coop_battle_panel"),
      (neg|is_presentation_active, "prsnt_coop_loading"),
      (neg|is_presentation_active, "prsnt_coop_dialog"),
      (neg|is_presentation_active, "prsnt_coop_npc_panel"),
      (call_script, "script_coop_panel_me"),
      (ge, "$g_coop_panel_agent", 0),
      (assign, "$g_coop_panel_close", 0),
      (start_presentation, "prsnt_coop_battle_panel"),
    (try_end),
  ]),

  # Native common_battle_order_panel_tick. Who falls has nothing to command.
  ("coop_panel_tick", [
    (try_begin),
      (is_presentation_active, "prsnt_coop_battle_panel"),
      (call_script, "script_coop_panel_me"),
      (try_begin),
        (this_or_next|eq, "$g_coop_btl_returning", 1),
        (lt, "$g_coop_panel_agent", 0),
        (assign, "$g_coop_panel_close", 1),
      (else_try),
        (call_script, "script_coop_panel_update_order_panel_statistics_and_map"),
      (try_end),
    (try_end),
  ]),

  # OUTPUT: $g_coop_panel_agent = my living agent or -1
  ("coop_panel_me", [
    (assign, "$g_coop_panel_agent", -1),
    (multiplayer_get_my_player, ":me"),
    (try_begin),
      (ge, ":me", 0),
      (player_get_agent_id, ":agent", ":me"),
      (ge, ":agent", 0),
      (agent_is_active, ":agent"),
      (agent_is_alive, ":agent"),
      (assign, "$g_coop_panel_agent", ":agent"),
    (try_end),
  ]),

  # Is he one of my men? INPUT: agent. OUTPUT: $g_coop_panel_own = p_main_party or -1 (what agent_get_party_id says in Native)
  ("coop_panel_owner", [
    (store_script_param_1, ":agent"),
    (assign, "$g_coop_panel_own", -1),
    (multiplayer_get_my_player, ":me"),
    (try_begin),
      (agent_is_non_player, ":agent"),
      (agent_get_group, ":chief", ":agent"),
    (else_try),
      (agent_get_player_id, ":chief", ":agent"),
    (try_end),
    (try_begin), (eq, ":chief", ":me"), (assign, "$g_coop_panel_own", "p_main_party"), (try_end),
  ]),

  # INPUT: class. OUTPUT: reg0 = the class when I have such men, or -1
  ("coop_panel_class", [
    (store_script_param_1, ":class"),
    (assign, ":found", -1),
    (multiplayer_get_my_player, ":me"),
    (try_for_agents, ":agent"),
      (lt, ":found", 0),
      (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
      (agent_get_group, ":chief", ":agent"),
      (eq, ":chief", ":me"),
      (agent_get_class, ":own", ":agent"),
      (eq, ":own", ":class"),
      (assign, ":found", ":class"),
    (try_end),
    (assign, reg0, ":found"),
  ]),

  ("coop_panel_class_name", [ # OUTPUT: s1
    (store_script_param_1, ":class"),
    (try_begin), (eq, ":class", grc_infantry), (str_store_string, s1, "@Infantry"),
    (else_try), (eq, ":class", grc_archers), (str_store_string, s1, "@Archers"),
    (else_try), (eq, ":class", grc_cavalry), (str_store_string, s1, "@Cavalry"),
    (else_try), (store_add, reg61, ":class", 1), (str_store_string, s1, "@Group {reg61}"),
    (try_end),
  ]),

  # The screen shows the last order of every class. INPUT: mordr_*, mask
  ("coop_panel_note", [
    (store_script_param, ":order", 1),
    (store_script_param, ":mask", 2),
    (assign, ":row", -1),
    (try_begin),
      (this_or_next|eq, ":order", mordr_mount), (eq, ":order", mordr_dismount),
      (assign, ":row", 10),
      (assign, ":value", rordr_mount),
      (try_begin), (eq, ":order", mordr_dismount), (assign, ":value", rordr_dismount), (try_end),
    (else_try),
      (this_or_next|eq, ":order", mordr_use_any_weapon), (eq, ":order", mordr_use_blunt_weapons),
      (assign, ":row", 20),
      (assign, ":value", wordr_use_any_weapon),
      (try_begin), (eq, ":order", mordr_use_blunt_weapons), (assign, ":value", wordr_use_blunt_weapons), (try_end),
    (else_try),
      (this_or_next|eq, ":order", mordr_fire_at_will), (eq, ":order", mordr_hold_fire),
      (assign, ":row", 30),
      (assign, ":value", aordr_fire_at_will),
      (try_begin), (eq, ":order", mordr_hold_fire), (assign, ":value", aordr_hold_your_fire), (try_end),
    (else_try),
      (this_or_next|is_between, ":order", mordr_hold, mordr_charge + 1),
      (this_or_next|is_between, ":order", mordr_advance, mordr_spread_out + 1),
      (eq, ":order", mordr_stand_ground),
      (assign, ":row", 0),
      (assign, ":value", ":order"),
    (try_end),
    (try_begin),
      (ge, ":row", 0),
      (set_fixed_point_multiplier, 100),
      (assign, ":x", 0), (assign, ":y", 0),
      (try_begin),
        (call_script, "script_coop_panel_me"),
        (ge, "$g_coop_panel_agent", 0),
        (agent_get_position, pos58, "$g_coop_panel_agent"),
        (position_get_x, ":x", pos58), (position_get_y, ":y", pos58),
      (try_end),
      (assign, ":bit", 1),
      (try_for_range, ":class", 0, 9),
        (store_div, ":told", ":mask", ":bit"),
        (val_mod, ":told", 2),
        (val_mul, ":bit", 2),
        (eq, ":told", 1),
        (store_add, ":slot", coop_panel, ":row"), (val_add, ":slot", ":class"),
        (troop_set_slot, _T, ":slot", ":value"),
        (eq, ":row", 0),
        (eq, ":order", mordr_hold),
        (store_add, ":slot", coop_panel + 50, ":class"), (troop_set_slot, _T, ":slot", ":x"),
        (store_add, ":slot", coop_panel + 60, ":class"), (troop_set_slot, _T, ":slot", ":y"),
      (try_end),
      (set_fixed_point_multiplier, 1000),
    (try_end),
  ]),

  # A button of the screen. Goes the way of coop_ev_btl_c2s_order, one message for each selected class. INPUT: leader, mordr_*
  ("coop_panel_give", [
    (store_script_param, ":unused_leader", 1),
    (store_script_param, ":order", 2),
    (assign, reg61, ":unused_leader"),
    (assign, ":mask", 0), (assign, ":bit", 1),
  ] + sum([[(try_begin), (eq, "$g_formation_group%d_selected" % k, 1), (val_add, ":mask", ":bit"), (try_end), (val_mul, ":bit", 2)]
           for k in range(9)], []) + [
    (assign, ":ours", 0),
  ] + sum([[(try_begin), (eq, ":order", native), (assign, ":ours", own), (try_end)] for native, own in (
      (mordr_hold, coop_tord_hold), (mordr_follow, coop_tord_follow), (mordr_charge, coop_tord_charge),
      (mordr_stand_ground, coop_tord_stand_ground), (mordr_advance, coop_tord_advance), (mordr_fall_back, coop_tord_fallback),
      (mordr_spread_out, coop_tord_spread), (mordr_stand_closer, coop_tord_closer), (mordr_mount, coop_tord_mount),
      (mordr_dismount, coop_tord_dismount), (mordr_hold_fire, coop_tord_hold_fire), (mordr_fire_at_will, coop_tord_fire_at_will),
      (mordr_use_blunt_weapons, coop_tord_blunt_only), (mordr_use_any_weapon, coop_tord_any_weapon))], []) + [
    (try_begin),
      (gt, ":ours", 0),
      (gt, ":mask", 0),
      (assign, ":bit", 1),
      (try_for_range, ":class", 0, 9),
        (store_div, ":told", ":mask", ":bit"),
        (val_mod, ":told", 2),
        (val_mul, ":bit", 2),
        (eq, ":told", 1),
        (store_add, ":group", ":class", 1),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_message_put_int, coop_msg_reg, ":ours", coop_bits_tact_ord),
        (multiplayer_message_put_int, coop_msg_reg, ":group", coop_bits_tact_grp),
        (multiplayer_message_put_int, coop_msg_reg, 0, 4), # at my own place
        (multiplayer_send_composite_message_to_server, coop_ev_btl_c2s_order, coop_msg_reg),
      (try_end),
      (call_script, "script_coop_panel_note", ":order", ":mask"),
    (try_end),
  ]),

  # A click on the map of the screen. INPUT: class, pos3 = place
  ("coop_panel_send_to", [
    (store_script_param_1, ":class"),
    (set_fixed_point_multiplier, 100),
    (position_get_x, ":x", pos3), (position_get_y, ":y", pos3),
    (store_add, ":slot", coop_panel, ":class"), (troop_set_slot, _T, ":slot", mordr_hold),
    (store_add, ":slot", coop_panel + 50, ":class"), (troop_set_slot, _T, ":slot", ":x"),
    (store_add, ":slot", coop_panel + 60, ":class"), (troop_set_slot, _T, ":slot", ":y"),
    (val_add, ":x", 1000000), (val_clamp, ":x", 0, 2000000),
    (val_add, ":y", 1000000), (val_clamp, ":y", 0, 2000000),
    (store_add, ":group", ":class", 1),
    (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
    (multiplayer_message_put_int, coop_msg_reg, coop_tord_hold, coop_bits_tact_ord),
    (multiplayer_message_put_int, coop_msg_reg, ":group", coop_bits_tact_grp),
    (multiplayer_message_put_int, coop_msg_reg, 1, 4),
    (multiplayer_message_put_int, coop_msg_reg, ":x", 24),
    (multiplayer_message_put_int, coop_msg_reg, ":y", 24),
    (multiplayer_send_composite_message_to_server, coop_ev_btl_c2s_order, coop_msg_reg),
    (set_fixed_point_multiplier, 1000),
  ]),

  # A battle opens: everybody charges, everybody listens.
  ("coop_panel_reset", [
    (assign, "$g_coop_ord_mask", 511),
    (assign, "$g_coop_panel_close", 0),
    (assign, "$g_coop_panel_agent", -1),
    (try_for_range, ":class", 0, 9),
      (store_add, ":slot", coop_panel, ":class"), (troop_set_slot, _T, ":slot", mordr_charge),
      (store_add, ":slot", coop_panel + 10, ":class"), (troop_set_slot, _T, ":slot", rordr_free),
      (store_add, ":slot", coop_panel + 20, ":class"), (troop_set_slot, _T, ":slot", wordr_use_any_weapon),
      (store_add, ":slot", coop_panel + 30, ":class"), (troop_set_slot, _T, ":slot", aordr_fire_at_will),
      (store_add, ":slot", coop_panel + 40, ":class"), (troop_set_slot, _T, ":slot", 1),
    (try_end),
    (assign, "$g_latest_order_1", 1), (assign, "$g_latest_order_2", 1),
    (assign, "$g_latest_order_3", 0), (assign, "$g_latest_order_4", 1),
  ]),
]


# ---------------------------------------------------------------- Native order screen
_PANEL_SCRIPTS = ("update_order_panel", "update_order_panel_checked_classes", "update_order_panel_statistics_and_map",
                  "update_agent_position_on_map", "update_order_flags_on_map", "store_movement_order_name_to_s1",
                  "store_riding_order_name_to_s1", "store_weapon_usage_order_name_to_s1")
_PANEL_ROWS = {team_get_movement_order: 0, team_get_riding_order: 10, team_get_weapon_usage_order: 20, team_get_hold_fire_order: 30}


def _panel(ops):
  """Native emir ekraninin satirlari, sorulari oyuncunun kendi askerlerine yoneltilmis halde."""
  out, k = [], 0
  ops = [inst if isinstance(inst, tuple) else (inst,) for inst in ops]
  while k < len(ops):
    inst = ops[k]
    code, args = inst[0], inst[1:]
    flags = code & (neg | this_or_next)
    code &= ~(neg | this_or_next)
    if code == get_player_agent_no:
      out += [(call_script, "script_coop_panel_me"), (assign, args[0], "$g_coop_panel_agent")]
    elif code == agent_get_party_id:
      out += [(call_script, "script_coop_panel_owner", args[1]), (assign, args[0], "$g_coop_panel_own")]
    elif code == agent_is_ally:
      assert not flags, inst
      out += [(agent_get_team, ":team_x", args[0]), (eq, ":team_x", "$g_coop_cur_battle_side")]
    elif code == agent_get_division:
      out.append((agent_get_class,) + args)
    elif code == agent_is_wounded:
      out.append((flags | agent_slot_eq, args[0], slot_agent_coop_fell, 2))
    elif code == agent_is_routed:
      assert not flags, inst
      out.append((eq, 0, 1)) # who ran off the field is no agent any more
    elif code == party_get_num_companion_stacks:
      assert args[1] == "p_main_party", inst
      out.append((assign, args[0], 9))
    elif code == party_stack_get_troop_id:
      out += [(call_script, "script_coop_panel_class", args[2]), (assign, ":class_x", reg0), (assign, args[0], -1)]
    elif code == troop_get_class:
      out.append((assign, args[0], ":class_x"))
    elif code in _PANEL_ROWS:
      out += [(store_add, ":slot_x", coop_panel + _PANEL_ROWS[code], args[2]), (troop_get_slot, args[0], _T, ":slot_x")]
    elif code == team_get_order_position:
      out += [(store_add, ":slot_x", coop_panel + 50, args[2]), (troop_get_slot, ":x_x", _T, ":slot_x"),
              (store_add, ":slot_x", coop_panel + 60, args[2]), (troop_get_slot, ":y_x", _T, ":slot_x"),
              (set_fixed_point_multiplier, 100), (init_position, args[0]),
              (position_set_x, args[0], ":x_x"), (position_set_y, args[0], ":y_x"), (set_fixed_point_multiplier, 1000)]
    elif code == class_is_listening_order:
      out.append((flags | troop_slot_eq, _T, coop_panel + 40 + args[1], 1))
    elif code == team_set_order_listener:
      classes = range(9) if args[1] in (-1, grc_everyone) else [args[1]]
      out += [(troop_set_slot, _T, coop_panel + 40 + c, 0 if args[1] == -1 else 1) for c in classes]
    elif code == team_give_order:
      assert args[2] == mordr_hold and ops[k + 1][0] == team_set_order_position, inst
      out.append((call_script, "script_coop_panel_send_to", args[1]))
      k += 1
    elif code == str_store_class_name:
      out.append((call_script, "script_coop_panel_class_name", args[1]))
    elif code == call_script and args[0][7:] in _PANEL_SCRIPTS:
      out.append((inst[0], "script_coop_panel_" + args[0][7:]) + args[1:])
    elif code == call_script and args[0] == "script_team_give_order_from_order_panel":
      out.append((inst[0], "script_coop_panel_give") + args[1:])
    else:
      assert code != team_set_order_position, inst
      out.append(inst)
    k += 1
  return out


def coop_battle_scripts(scripts):
  native = dict((s[0], s[1]) for s in scripts if s[0] in _PANEL_SCRIPTS)
  return _server + _campaign + _client + [("coop_panel_" + name, _panel(native[name])) for name in _PANEL_SCRIPTS]


def coop_battle_presentations(presentations):
  native = [p for p in presentations if p[0] == "battle"][0]
  triggers = []
  for when, ops in native[3]:
    ops = _panel(ops)
    if when == ti_on_presentation_run:
      ops += [(try_begin), (eq, "$g_coop_panel_close", 1), (presentation_set_duration, 0), (try_end)]
    triggers.append((when, ops))
  return [("coop_battle_panel",) + tuple(native[1:3]) + (triggers,)]

# v65, append only: module_scripts.py puts them behind everything a saved world knows.
coop_v65_scripts = [
  # v65: the engine shows and carries out 0-9 and F1-F6 only for men whom this game knows as his. A player pressed 1-4 and nothing
  # came: when none of his men listens here, the server looks after them and tells their commander again.
  ("coop_client_order_whose", [
    (try_begin),
      (eq, "$g_coop_cur_battle_mode", 0), (eq, "$g_coop_btl_native_orders", 1), (eq, "$g_coop_btl_returning", 0),
      (assign, ":pressed", 0),
      (try_for_range, ":key", gk_order_1, gk_order_6 + 1), (game_key_clicked, ":key"), (assign, ":pressed", 1), (try_end),
      (try_for_range, ":key", gk_group0_hear, gk_group8_hear + 1), (game_key_clicked, ":key"), (assign, ":pressed", 1), (try_end),
      (try_begin), (game_key_clicked, gk_everyone_hear), (assign, ":pressed", 1), (try_end),
      (eq, ":pressed", 1),
      (store_application_time, ":now"), (store_sub, ":since", ":now", "$g_coop_ord_whose_ms"),
      (this_or_next|lt, ":since", 0), (ge, ":since", coop_order_whose_ms),
      (multiplayer_get_my_player, ":me"), (ge, ":me", 0),
      (player_get_agent_id, ":mine", ":me"), (ge, ":mine", 0), (agent_is_active, ":mine"), (agent_is_alive, ":mine"),
      (assign, ":listen", 0),
      (try_for_agents, ":agent"),
        (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
        (agent_get_group, ":chief", ":agent"), (eq, ":chief", ":me"), (val_add, ":listen", 1),
      (try_end),
      (eq, ":listen", 0),
      (assign, "$g_coop_ord_whose_ms", ":now"),
      (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
      (multiplayer_message_put_int, coop_msg_reg, coop_order_whose, coop_bits_tact_ord),
      (multiplayer_message_put_int, coop_msg_reg, 0, 10),
      (multiplayer_send_composite_message_to_server, coop_ev_btl_c2s_engine_order, coop_msg_reg),
    (try_end),
  ]),

  # v65: his game knows no man of his. INPUT: player. One line in the file says what the server itself knows.
  ("coop_btl_whose", [
    (store_script_param_1, ":player"),
    (try_begin),
      (player_slot_eq, ":player", slot_player_coop_btl_spawned, 1),
      (player_get_slot, ":row", ":player", slot_player_coop_btl_pidx),
      (assign, ":men", 0), (assign, ":his", 0), (assign, ":owner", 0),
      (try_for_agents, ":agent"),
        (agent_is_human, ":agent"), (agent_is_alive, ":agent"), (agent_is_non_player, ":agent"),
        (agent_slot_eq, ":agent", slot_agent_coop_party_idx, ":row"),
        (val_add, ":men", 1),
        (agent_get_group, ":chief", ":agent"), (eq, ":chief", ":player"), (val_add, ":his", 1),
      (try_end),
      (try_begin),
        (call_script, "script_cf_coop_order_owner", ":player"),
        (assign, ":owner", 1),
        (call_script, "script_coop_btl_let_go", ":player", 0), # no class: nobody is released from what he does
        (gt, ":men", 0),
        (call_script, "script_coop_btl_send_agents", ":player"),
      (try_end),
      (assign, reg1, ":player"), (assign, reg2, ":row"), (assign, reg3, ":men"), (assign, reg4, ":his"), (assign, reg5, ":owner"),
      (str_store_string, s60, "@[COOP] EMIR_SAHIBI: oyuncu={reg1} sira={reg2} asker={reg3} sunucuda ona bagli={reg4} yetki={reg5}"),
      (call_script, "script_coop_server_log"),
    (try_end),
  ]),

  # v65: the voice of the scenes. It goes from launcher to launcher and never through the game; the game only says who stands
  # where. The launcher writes a number into [Coop] voice_key of the client, the client tells it to the scene server.
  ("coop_client_voice_key", [
    (assign, ":key", 0),
    (str_store_module_setting, s60, "@voice_key", "@Coop"),
    (try_begin), (str_is_integer, s60), (str_to_num, ":key", s60), (try_end),
    (try_begin),
      (is_between, ":key", 1, coop_voice_key_end),
      (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
      (multiplayer_message_put_int, coop_msg_reg, coop_order_voice, coop_bits_tact_ord),
      (multiplayer_message_put_int, coop_msg_reg, 0, 10),
      (multiplayer_message_put_int, coop_msg_reg, ":key", 31),
      (multiplayer_send_composite_message_to_server, coop_ev_btl_c2s_engine_order, coop_msg_reg),
    (try_end),
  ]),

  # Scene server, four times per second and only while the launcher of the host wants it: who can hear whom, main.lua.
  ("coop_voice_tick", [
    (try_begin),
      (multiplayer_is_server), (neg|multiplayer_is_campaign), (eq, "$g_coop_btl_state", 1),
      (assign, ":n", 0),
      (try_for_players, ":player", 1),
        (player_is_active, ":player"), (player_slot_ge, ":player", slot_player_coop_voice_key, 1), (val_add, ":n", 1),
      (try_end),
      (this_or_next|gt, ":n", 0), (eq, "$g_coop_voice_told", 1),
      (lua_get_top, ":top"), (eq, ":top", 0),
      (lua_call, "@coop_voice_wanted", 0), (lua_to_int, ":wanted", 1), (lua_set_top, 0),
      (eq, ":wanted", 1),
      (assign, "$g_coop_voice_told", 0),
      (set_fixed_point_multiplier, 100),
      (try_for_players, ":player", 1),
        (player_is_active, ":player"), (player_slot_ge, ":player", slot_player_coop_voice_key, 1),
        (player_get_slot, ":key", ":player", slot_player_coop_voice_key),
        (assign, ":x", 0), (assign, ":y", 0), (assign, ":z", 0), (assign, ":turn", 0), (assign, ":alive", 0),
        (player_get_agent_id, ":agent", ":player"),
        (try_begin),
          (ge, ":agent", 0), (agent_is_active, ":agent"), (agent_is_alive, ":agent"),
          (agent_get_position, pos56, ":agent"),
          (position_get_x, ":x", pos56), (position_get_y, ":y", pos56), (position_get_z, ":z", pos56),
          (agent_get_look_position, pos56, ":agent"), (position_get_rotation_around_z, ":turn", pos56),
          (assign, ":alive", 1),
        (try_end),
        (lua_push_int, ":key"), (lua_push_int, ":x"), (lua_push_int, ":y"), (lua_push_int, ":z"), (lua_push_int, ":turn"), (lua_push_int, ":alive"),
        (lua_call, "@coop_voice_body", 6), (lua_set_top, 0),
        (assign, "$g_coop_voice_told", 1),
      (try_end),
      (lua_push_int, "$g_coop_btl_slot"), (lua_push_int, "$g_coop_btl_id"), (lua_call, "@coop_voice_flush", 2), (lua_set_top, 0),
    (try_end),
  ]),
]

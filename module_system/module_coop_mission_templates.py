# -*- coding: utf-8 -*-
# Warband Co-op Campaign — Battle & Shared 3D Scene Mission Template (mt_coop_battle)

from header_common import *
from header_operations import *
from header_mission_templates import *
from header_triggers import *
from header_items import *
from module_constants import *
from module_coop_constants import *

_coop_battle_spawn_records = (
  [(ep, mtef_visitor_source | mtef_no_auto_reset, 0, aif_start_alarmed, 1, []) for ep in range(0, 64)]
)

coop_mission_templates = [
  (
    "coop_battle", mtf_battle_mode, -1,
    "Co-op Campaign Battle",
    _coop_battle_spawn_records,
    [
      # 1) Before mission start: initialize server slot & Lua IPC only
      (ti_before_mission_start, 0, 0, [], [
        # Men got stuck on the sharpened stakes before the walls. v38 took their bodies away, v46 the stakes themselves (his wish).
        # Both the server and every client build the scene, so both do it.
        (replace_scene_props, "spr_spike_group_a", "spr_empty"),
        (replace_scene_props, "spr_spike_a", "spr_empty"),
        (assign, "$g_coop_pose_seen", 0),
        (assign, "$g_coop_doors_open", 0), # v48
        (try_begin),
          (multiplayer_is_server),
          (call_script, "script_coop_btl_init_slot"),
          (assign, "$g_coop_btl_tidy_now", "$g_coop_btl_tidy"), (assign, "$g_coop_btl_tidy", 0), # v48
          (try_begin), (eq, "$g_coop_btl_tidy_now", 1), (call_script, "script_remove_siege_objects"), (try_end),
        (else_try),
          (assign, "$g_coop_air", 0), # v48
          (try_begin),
            (eq, "$g_coop_cur_battle_mode", 1),
            (store_current_scene, ":scene"), (call_script, "script_coop_yard_tidy", ":scene"), (eq, reg0, 1), (call_script, "script_remove_siege_objects"),
          (try_end),
          (call_script, "script_coop_btl_client_reset"),
          (call_script, "script_coop_client_war_reset"),
          (call_script, "script_coop_panel_reset"),
        (try_end),
      ]),

      # 2) After mission start: server loads pending battle/scene; client immediately opens Native loading screen until spawn
      (ti_after_mission_start, 0, 0, [], [
        (try_begin),
          (multiplayer_is_server),
          (call_script, "script_coop_btl_after_mission_start"),
        (else_try),
          (assign, "$g_coop_btl_returning", 0),
          (assign, "$g_coop_film", 0),
          (assign, "$g_coop_ch_window", 0), # v55
          (assign, "$g_coop_con_phase", 0),
          (assign, "$g_coop_btl_sel_grp", 0),
          (assign, "$g_coop_ord_menu", 0),
          (assign, "$g_coop_ord_menu_ms", 0),
          (assign, "$g_coop_hud_welcomed", 0),
          (assign, "$g_coop_body_miss", 0),
          (assign, "$g_coop_link_scene_state", 1),
          (call_script, "script_coop_link_client_log", 111, 0),
          # One order system at a time. Native: the engine acts on F1-F6 and 0-9 for the group set by
          # agent_set_group. Custom: [Coop] native_orders=0 in client/rgl_config.ini.
          (assign, "$g_coop_btl_native_orders", 1),
          (str_store_module_setting, s60, "@native_orders", "@Coop"),
          (try_begin),
            (str_is_integer, s60),
            (str_to_num, ":native", s60),
            (eq, ":native", 0),
            (assign, "$g_coop_btl_native_orders", 0),
            (game_key_set_disabled, gk_order_1, 1),
            (game_key_set_disabled, gk_order_2, 1),
            (game_key_set_disabled, gk_order_3, 1),
            (game_key_set_disabled, gk_order_4, 1),
            (game_key_set_disabled, gk_order_5, 1),
            (game_key_set_disabled, gk_order_6, 1),
          (try_end),
          (assign, "$g_coop_ord_whose_ms", -100000), # v65
          (assign, "$g_coop_cur_battle_mode", -1),
          (call_script, "script_coop_client_scene_curtain"),
        (try_end),
      ]),

      # 3) Player joined battle/scene server: initialize all 9 divisions, send HUD/banner context, poll IPC & spawn immediately
      (ti_server_player_joined, 0, 0, [], [
        (store_trigger_param_1, ":player_no"),
        (try_begin),
          (multiplayer_is_server),
          (player_is_active, ":player_no"),
          # A connection number may be reused; detach its old bot group before admission.
          (try_for_agents, ":bot"),
            (agent_is_alive, ":bot"), (agent_is_human, ":bot"), (agent_is_non_player, ":bot"),
            (agent_get_group, ":group", ":bot"),
            (eq, ":group", ":player_no"),
            (agent_set_group, ":bot", -1),
            (agent_set_slot, ":bot", slot_agent_coop_sent, 0),
            (agent_clear_scripted_mode, ":bot"),
          (try_end),
          (player_set_slot, ":player_no", slot_player_coop_btl_admitted, 0),
          (player_get_unique_id, ":join_uid", ":player_no"),
          (try_begin),
            (le, ":join_uid", 0),
            (call_script, "script_coop_link_log", 125, ":player_no", "$g_coop_btl_slot", "$g_coop_btl_id", "$g_coop_btl_generation", "$g_coop_btl_mode", coop_kick_invalid_player),
            (call_script, "script_coop_kick", ":player_no", coop_kick_invalid_player),
          (else_try),
            (call_script, "script_cf_coop_uid_available", ":player_no", ":join_uid"),
            (player_set_slot, ":player_no", slot_player_coop_btl_admitted, 1),
          (else_try),
            (call_script, "script_coop_link_log", 125, ":player_no", "$g_coop_btl_slot", "$g_coop_btl_id", "$g_coop_btl_generation", "$g_coop_btl_mode", coop_kick_duplicate_uid),
            (call_script, "script_coop_kick", ":player_no", coop_kick_duplicate_uid),
          (try_end),
          (player_slot_eq, ":player_no", slot_player_coop_btl_admitted, 1),
          (call_script, "script_coop_link_log", 131, ":player_no", "$g_coop_btl_slot", "$g_coop_btl_id", "$g_coop_btl_generation", "$g_coop_btl_mode", 0),
          (try_begin),
            (eq, "$g_coop_btl_state", 1),
            (gt, "$g_coop_btl_generation", 0),
            (call_script, "script_coop_perf_log", 12, "$g_coop_btl_slot", "$g_coop_btl_id", "$g_coop_btl_generation"),
          (try_end),
          (player_set_slot, ":player_no", slot_player_coop_btl_spawned, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_kills, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_bye, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_retell, 0), # v54d
          (player_set_slot, ":player_no", slot_player_coop_voice_key, 0), # v65
          (player_set_slot, ":player_no", slot_player_coop_ch_table, 0), (player_set_slot, ":player_no", slot_player_coop_ch_ask, 0), # v55
          (player_set_slot, ":player_no", slot_player_coop_btl_fell_ms, 0), (player_set_slot, ":player_no", slot_player_coop_btl_soldier, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_fixes, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_body, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_body_ms, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_diag, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_wait, 0),
          (player_set_slot, ":player_no", slot_player_coop_ar_in, 0),
          (player_set_slot, ":player_no", slot_player_coop_ar_out, 0),
          (player_set_slot, ":player_no", slot_player_coop_ad_page, 0),
          (player_set_slot, ":player_no", slot_player_coop_tn_state, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_troop, 0),
          (player_set_slot, ":player_no", slot_player_coop_btl_pidx, -1),
          (player_set_slot, ":player_no", slot_player_coop_btl_order, coop_btl_order_charge),
          (player_set_slot, ":player_no", slot_player_coop_btl_ord_1, coop_btl_order_charge),
          (player_set_slot, ":player_no", slot_player_coop_btl_ord_2, coop_btl_order_charge),
          (player_set_slot, ":player_no", slot_player_coop_btl_ord_3, coop_btl_order_charge),
          (player_set_slot, ":player_no", slot_player_coop_btl_retreated, 0),
          (try_for_range, ":di", 0, 9),
            (store_add, ":sl_e", slot_player_coop_btl_said, ":di"),
            (player_set_slot, ":player_no", ":sl_e", 0),
            (store_add, ":sl_o", slot_player_coop_btl_div_ord_begin, ":di"),
            (store_add, ":sl_x", slot_player_coop_btl_div_hx_begin, ":di"),
            (store_add, ":sl_y", slot_player_coop_btl_div_hy_begin, ":di"),
            (store_add, ":sl_s", slot_player_coop_btl_div_sp_begin, ":di"),
            (store_add, ":sl_f", slot_player_coop_btl_div_fire_begin, ":di"),
            (store_add, ":sl_w", slot_player_coop_btl_div_weap_begin, ":di"),
            (store_add, ":sl_m", slot_player_coop_btl_div_mnt_begin, ":di"),
            (player_set_slot, ":player_no", ":sl_o", coop_btl_order_charge),
            (player_set_slot, ":player_no", ":sl_x", 0),
            (player_set_slot, ":player_no", ":sl_y", 0),
            (player_set_slot, ":player_no", ":sl_s", 140),
            (player_set_slot, ":player_no", ":sl_f", 0),
            (player_set_slot, ":player_no", ":sl_w", 0),
            (player_set_slot, ":player_no", ":sl_m", 0),
          (try_end),
          (call_script, "script_coop_btl_ipc_poll_now"),
          # Send mode & team banners BEFORE spawning so client ti_on_agent_spawn already knows ally vs enemy team!
          (player_get_unique_id, ":j_uid", ":player_no"),
          (assign, ":j_side", 0),
          (try_begin),
            (gt, "$g_coop_btl_dict", 0),
            (gt, ":j_uid", 0),
            (assign, reg22, ":j_uid"),
            (str_store_string, s51, "@pl_{reg22}_side"),
            (dict_get_int, ":j_side", "$g_coop_btl_dict", s51, 0),
          (try_end),
          (call_script, "script_coop_btl_send_hud", ":player_no", ":j_side"),
          (call_script, "script_coop_btl_send_agents", ":player_no"), # everybody who is on the field already
          (call_script, "script_coop_btl_spawn_player", ":player_no"),
        (try_end),
      ]),

      (ti_on_player_exit, 0, 0, [], [
        (store_trigger_param_1, ":player_no"),
        (multiplayer_is_server),
        (call_script, "script_coop_btl_exit_log", ":player_no"), # v56b
        (try_begin), (eq, "$g_coop_btl_mode", 1), (call_script, "script_coop_btl_visitor_strip", ":player_no"), (try_end),
        (eq, "$g_coop_btl_mode", 0),
        (try_for_agents, ":bot"),
          (agent_is_alive, ":bot"), (agent_is_human, ":bot"), (agent_is_non_player, ":bot"),
          (agent_get_group, ":group", ":bot"),
          (eq, ":group", ":player_no"),
          (agent_set_group, ":bot", -1),
          (agent_set_slot, ":bot", slot_agent_coop_sent, 0),
          (agent_clear_scripted_mode, ":bot"),
        (try_end),
        # A lost connection takes the same way back as Tab.
        (call_script, "script_coop_btl_player_leaves", ":player_no"),
      ]),

      # 4) Agent spawn: friendly-only kingdom/player floating banner on client + human player tracking on server
      (ti_on_agent_spawn, 0, 0, [], [
        (store_trigger_param_1, ":agent_no"),
        (agent_set_slot, ":agent_no", slot_agent_coop_placed, 0), (agent_set_slot, ":agent_no", slot_agent_coop_glide_ms, 0), # v48
        (try_begin),
          (neg|multiplayer_is_server),
          (agent_is_human, ":agent_no"),
          (agent_get_troop_id, ":trp_no", ":agent_no"),
          (call_script, "script_coop_btl_agent_set_banner", ":agent_no", ":trp_no"),
        (try_end),
        (try_begin),
          (multiplayer_is_server),
          (agent_is_human, ":agent_no"),
          (neg|agent_is_non_player, ":agent_no"),
          (agent_get_team, ":tm", ":agent_no"),
          (agent_set_slot, ":agent_no", slot_agent_coop_is_player, 1),
          (agent_set_slot, ":agent_no", slot_agent_coop_side, ":tm"),
          (agent_set_slot, ":agent_no", slot_agent_coop_counted, 0),
          (agent_set_slot, ":agent_no", slot_agent_coop_born, 0), # v54d
        (try_end),
      ]),

      # 4b) Zero friendly-fire damage in battle mode & protect social NPCs / Arena Master (Team 7)
      (ti_on_agent_hit, 0, 0, [], [
        (assign, ":weapon", reg0),
        (store_trigger_param_1, ":damaged_agent"),
        (store_trigger_param_2, ":inflictor_agent"),
        (store_trigger_param_3, ":damage"),
        (store_trigger_param, ":damage_type", 9),
        (assign, ":friends", 0),
        (assign, ":spared", 0),
        (try_begin),
          (multiplayer_is_server),
          (call_script, "script_coop_btl_blow", ":damaged_agent", ":inflictor_agent", ":damage_type"),
          (call_script, "script_coop_btl_practice", ":damaged_agent", ":inflictor_agent", ":damage", ":weapon"),
        (try_end),
        (try_begin),
          (multiplayer_is_server),
          (ge, ":damaged_agent", 0),
          (agent_is_active, ":damaged_agent"),
          (try_begin),
            (eq, "$g_coop_btl_field", coop_field_duel),
            (eq, "$g_coop_btl_duel_started", 0),
            (assign, ":spared", 1),
            (set_trigger_result, 0),
          (else_try),
            # Protect peaceful 3D social scene NPCs & Arena Master (Team 7 or $g_coop_ar_state == 0)
            (eq, "$g_coop_btl_mode", 1),
            (agent_get_team, ":dtm", ":damaged_agent"),
            (this_or_next|eq, "$g_coop_ar_state", 0),
            (this_or_next|eq, "$g_coop_ar_state", 3), # between two rounds
            (eq, ":dtm", 7),
            (assign, ":spared", 1),
            (set_trigger_result, 0),
          (else_try), # v49: only those who take part in the bout
            (eq, "$g_coop_btl_mode", 1), (gt, "$g_coop_ar_state", 0),
            (call_script, "script_coop_ar_blow", ":damaged_agent", ":inflictor_agent"), (eq, reg0, 0),
            (assign, ":spared", 1),
            (set_trigger_result, 0),
          (else_try),
            # Battle mode: a blow between men of the same side (including mounts)
            (eq, "$g_coop_btl_mode", 0),
            (ge, ":inflictor_agent", 0),
            (neq, ":damaged_agent", ":inflictor_agent"),
            (agent_is_active, ":inflictor_agent"),
            (assign, ":att_h", ":inflictor_agent"),
            (try_begin),
              (neg|agent_is_human, ":att_h"),
              (agent_get_rider, ":r1", ":att_h"),
              (ge, ":r1", 0),
              (assign, ":att_h", ":r1"),
            (try_end),
            (assign, ":vic_h", ":damaged_agent"),
            (try_begin),
              (neg|agent_is_human, ":vic_h"),
              (agent_get_rider, ":r2", ":vic_h"),
              (ge, ":r2", 0),
              (assign, ":vic_h", ":r2"),
            (try_end),
            (neq, ":att_h", ":vic_h"),
            (agent_is_active, ":att_h"),
            (agent_is_active, ":vic_h"),
            (agent_get_team, ":tm_a", ":att_h"),
            (agent_get_team, ":tm_b", ":vic_h"),
            (eq, ":tm_a", ":tm_b"),
            (assign, ":friends", 1),
          (try_end),
          # The rules of this world: friendly fire and the damage players take.
          (eq, ":spared", 0),
          (eq, "$g_coop_btl_mode", 0),
          (call_script, "script_coop_btl_rule_damage", ":damaged_agent", ":inflictor_agent", ":damage", ":friends"),
          (eq, reg1, 1),
          (set_trigger_result, reg0),
        (try_end),
      ]),

      # 5) Track kills & knockdowns
      (ti_on_agent_killed_or_wounded, 0, 0, [], [
        (store_trigger_param_1, ":dead_agent"),
        (store_trigger_param_2, ":killer_agent"),
        (store_trigger_param_3, ":is_wounded"),
        (call_script, "script_coop_btl_on_agent_killed", ":dead_agent", ":killer_agent", ":is_wounded"),
        (call_script, "script_coop_ar_on_killed", ":dead_agent", ":killer_agent"),
      ]),

      # 6) Fast Lua IPC poll every frame (25ms internal throttle)
      (0, 0, 0, [], [
        (multiplayer_is_server),
        (call_script, "script_coop_btl_ipc_poll"),
      ]),

      # Bounded server-side presence for captive owners during scene transitions.
      (10, 0, 0, [], [
        (multiplayer_is_server),
        (eq, "$g_coop_btl_state", 1),
        (gt, "$g_coop_btl_dict", 0),
        (try_for_players, ":p", 1),
          (player_is_active, ":p"),
          (player_slot_eq, ":p", slot_player_coop_btl_admitted, 1),
          (player_slot_eq, ":p", slot_player_coop_btl_retreated, 0),
          (player_get_unique_id, ":uid", ":p"), (gt, ":uid", 0),
          (assign, reg22, ":uid"),
          (str_store_string, s51, "@pl_{reg22}_side"),
          (dict_has_key, "$g_coop_btl_dict", s51),
          (lua_set_top, 0),
          (lua_push_int, "$g_coop_btl_id"), (lua_push_int, "$g_coop_btl_generation"),
          (lua_push_int, ":uid"),
          (lua_call, "@coop_ipc_battle_scene_presence", 3),
          (lua_set_top, 0),
        (try_end),
      ]),

      # 6b) Fast unspawned player check (0.15s instead of 1.0s so transition finishes ~850ms faster!)
      (0.15, 0, 0, [], [
        (multiplayer_is_server),
        (eq, "$g_coop_btl_state", 1),
        (try_for_players, ":p", 1),
          (player_is_active, ":p"),
          (player_slot_eq, ":p", slot_player_coop_btl_spawned, 0),
          (call_script, "script_coop_btl_spawn_player", ":p"),
        (try_end),
        (try_begin), (eq, "$g_coop_btl_mode", 1), (gt, "$g_coop_ar_state", 0), (call_script, "script_coop_ar_colours"), (try_end), # v56b
      ]),
      # v54d: the engine only notes player_spawn_new_agent and makes the body later. Every frame, or he is seen unhurt first.
      # v57: in a shared scene as well, he may have come without his armour.
      (0, 0, 0, [(multiplayer_is_server), (eq, "$g_coop_btl_state", 1)], [
        (try_for_players, ":p", 1),
          (player_is_active, ":p"), (player_slot_eq, ":p", slot_player_coop_btl_spawned, 1),
          (player_get_agent_id, ":body", ":p"), (ge, ":body", 0),
          (agent_is_active, ":body"), (agent_is_alive, ":body"),
          (agent_slot_eq, ":body", slot_agent_coop_is_player, 1), (agent_slot_eq, ":body", slot_agent_coop_born, 0),
          (try_begin), (eq, "$g_coop_btl_mode", 0), (call_script, "script_coop_btl_player_born", ":p", ":body"),
          (else_try), (call_script, "script_coop_btl_guest_born", ":p", ":body"), (try_end),
        (try_end),
      ]),

      # 7) Tactical orders refresh, player equipment verify & Arena wave tick (1.0s)
      (1.0, 0, 0, [], [
        (multiplayer_is_server),
        (eq, "$g_coop_btl_state", 1),
        (call_script, "script_coop_btl_orders_tick"),
        (call_script, "script_coop_btl_apart_tick"),
        (call_script, "script_coop_btl_siege_tick"),
        (call_script, "script_coop_btl_advance_tick"),
        (call_script, "script_coop_btl_morale_tick"),
        (call_script, "script_coop_btl_verify_players"),
        (call_script, "script_coop_btl_dress_tick"), # v57
        (call_script, "script_coop_ar_tick"),
      ]),

      (0.25, 0, 0, [], [ # v48
        (multiplayer_is_server),
        (call_script, "script_coop_btl_soldier_tick"),
        (call_script, "script_coop_voice_tick"), # v65
      ]),
      (3, 0, 0, [], [(multiplayer_is_server), (call_script, "script_coop_btl_walkers")]), # v48
      (2, 0, 0, [], [(neg|multiplayer_is_server), (call_script, "script_coop_client_air")]),

      # 8) Bot waves: looks once per second, a wave arrives within a second (module_coop_war.py)
      (0.1, 0, 0, [], [
        (multiplayer_is_server),
        (call_script, "script_coop_btl_spawn_wave"),
      ]),

      # 9) Victory / defeat / empty social scene check (0.4s)
      (0.4, 0, 0, [], [
        (multiplayer_is_server),
        (call_script, "script_coop_btl_check_end"),
      ]),

      # 9b) Client: marks over friends, lines about the fallen
      (0, 0, 0, [], [
        (neg|multiplayer_is_server),
        (call_script, "script_coop_client_label_tick"),
        (call_script, "script_coop_client_show_tick"),
      ]),

      # 9c) Native common_battle_order_panel and its tick: Backspace. The F keys of the engine are told to the server.
      (0, 0, 0, [], [
        (neg|multiplayer_is_server),
        (call_script, "script_coop_client_order_classes"),
        (call_script, "script_coop_client_flag_frame"), # v57
        (game_key_clicked, gk_view_orders),
        (call_script, "script_coop_panel_open"),
      ]),
      (0.1, 0, 0, [], [
        (neg|multiplayer_is_server),
        (call_script, "script_coop_panel_tick"),
      ]),
      (ti_on_order_issued, 0, 0, [], [
        (store_trigger_param_1, ":order"),
        (store_trigger_param_2, ":from"),
        (neg|multiplayer_is_server),
        (call_script, "script_coop_client_engine_order", ":order", ":from"),
      ]),

      # 10) Client Full Native Warband Tactical Orders: 0-9 Divisions + F1 (Movement) / F2 (Formation) / F3 (Fire & Weapon) Sub-Menus
      (0, 0, 0, [], [
        (neg|multiplayer_is_server),
        (eq, "$g_coop_cur_battle_mode", 0),
        (eq, "$g_coop_btl_native_orders", 0),
        (call_script, "script_coop_btl_client_orders_frame"),
      ]),

      # 10a) Client: he is in the scene and has no body, he only looks on
      (1.0, 0, 0, [], [
        (neg|multiplayer_is_server),
        (call_script, "script_coop_client_body_watch"),
        (call_script, "script_coop_client_dress_tick"), # v57
      ]),

      # 10b) Client shared 3D scene F key: interact with nearby NPC
      (0, 0, 0, [], [
        (neg|multiplayer_is_server),
        (eq, "$g_coop_cur_battle_mode", 1),
        (game_key_clicked, gk_action),
        (call_script, "script_coop_btl_client_try_use"),
      ]),

      (0, 0, 0, [], [ # v48: his baggage on the field
        (neg|multiplayer_is_server), (eq, "$g_coop_cur_battle_mode", 0),
        (game_key_clicked, gk_action),
        (call_script, "script_coop_client_bag_key"),
      ]),

      # 10c) Client shared 3D scene dialog refresh
      (0, 0, 0, [], [
        (neg|multiplayer_is_server),
        (eq, "$g_coop_cur_battle_mode", 1),
        (call_script, "script_coop_btl_client_social_frame"),
        (call_script, "script_coop_client_chest_hint"),
      ]),

      (0.05, 0, 0, [(neg|multiplayer_is_server), (eq, "$g_coop_link_scene_state", 2)], [
        (call_script, "script_coop_link_scene_frame"),
      ]),

      (0, 0, 0, [
        (neg|multiplayer_is_server), (eq, "$g_coop_link_scene_state", 3),
        (this_or_next|game_key_clicked, gk_move_forward), (this_or_next|game_key_clicked, gk_move_backward),
        (this_or_next|game_key_clicked, gk_move_left), (game_key_clicked, gk_move_right),
        (neg|is_presentation_active, "prsnt_coop_loading"), (neg|is_presentation_active, "prsnt_coop_dialog"),
      ], [(assign, "$g_coop_link_scene_state", 4), (call_script, "script_coop_link_client_log", 114, 0)]),

      # 10d) v44: sitting, eating, dancing, the wedding
      (0.5, 0, 0, [], [
        (multiplayer_is_server),
        (call_script, "script_coop_btl_social_tick"),
        (call_script, "script_coop_btl_chess_tick"), # v55
      ]),
      (0, 0, 0, [], [
        (neg|multiplayer_is_server),
        (eq, "$g_coop_cur_battle_mode", 1),
        (call_script, "script_coop_client_act_keys"),
        (call_script, "script_coop_client_con_keys"),
      ]),
      (0, 0, 0, [(gt, "$g_coop_pose_seen", 0)], [ # v48
        (call_script, "script_coop_pose_keep"),
      ]),
      (0.25, 0, 0, [], [ # v45
        (multiplayer_is_server),
        (call_script, "script_coop_btl_con_tick"),
      ]),

      # 11) Client Tab key: Native cf_check_enemies_nearby (the server asks again); otherwise double-Tab confirmation within 3.5s
      (ti_tab_pressed, 0, 0, [], [
        (neg|multiplayer_is_server),
        (assign, ":do_exit", 1),
        (try_begin),
          (eq, "$g_coop_cur_battle_mode", 0),
          (assign, ":enemy_near", 0),
          (multiplayer_get_my_player, ":me"),
          (try_begin),
            (ge, ":me", 0),
            (player_get_agent_id, ":my_ag", ":me"),
            (ge, ":my_ag", 0),
            (agent_is_alive, ":my_ag"),
            (agent_get_troop_id, ":my_troop", ":my_ag"), (troop_is_hero, ":my_troop"), # v48: who only leads a soldier now has fallen already
            (agent_get_team, ":my_tm", ":my_ag"),
            (agent_get_position, pos50, ":my_ag"),
            (try_for_agents, ":eag"),
              (eq, ":enemy_near", 0),
              (agent_is_alive, ":eag"),
              (agent_is_human, ":eag"),
              (agent_get_team, ":etm", ":eag"),
              (neq, ":etm", ":my_tm"),
              (agent_get_position, pos51, ":eag"),
              (get_distance_between_positions, ":edist", pos50, pos51),
              (le, ":edist", coop_enemy_near_cm),
              (assign, ":enemy_near", 1),
            (try_end),
          (try_end),
          (try_begin),
            (eq, ":enemy_near", 1),
            (assign, ":do_exit", 0),
            (assign, "$g_coop_tab_confirm_ms", 0),
            (call_script, "script_coop_client_show_text", 300),
            (display_message, "str_can_not_retreat", 0xFFFF5555),
            (call_script, "script_coop_client_show_tick"),
          (else_try),
            (store_application_time, ":now_ms"),
            (store_sub, ":diff", ":now_ms", "$g_coop_tab_confirm_ms"),
            (try_begin),
              (gt, "$g_coop_tab_confirm_ms", 0),
              (is_between, ":diff", 150, 3500),
              (assign, "$g_coop_tab_confirm_ms", 0),
            (else_try),
              (assign, "$g_coop_tab_confirm_ms", ":now_ms"),
              (assign, ":do_exit", 0),
              (call_script, "script_coop_client_show_text", 300),
              (display_message, "@Leave the battle? In the field there is no way out: you attack again or surrender. Press TAB again within 3 seconds to confirm!", 0xFFFFCC44),
              (call_script, "script_coop_client_show_tick"),
            (try_end),
          (try_end),
        (try_end),
        (eq, ":do_exit", 1),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_send_composite_message_to_server, coop_ev_btl_c2s_retreat, coop_msg_reg),
      ]),
    ],
  ),
]

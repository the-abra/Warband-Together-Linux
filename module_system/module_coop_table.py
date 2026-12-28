# -*- coding: utf-8 -*-
# Warband Co-op Campaign - v41, ortak masa.
#
# Tek pencere, dort is: iki oyuncu arasi takas, savas ganimetini secme, lorda asker verme, zindana esir koyma.
# Her tiklama sunucuya gider, teklif sunucuda durur (oyuncu slotlari 7100..), istemci yalniz gosterir. Onaydan sonra her sey
# yeniden sayilir ve tek adimda aktarilir. Teklif degisirse iki onay da duser.
from header_common import *
from header_operations import *
from header_presentations import *
from header_triggers import *
from header_items import *
from header_parties import *
from module_constants import *
from module_coop_constants import *
from module_coop_v46 import own_words

T = "trp_temp_array_a"          # nobody keeps anything here between two steps
_ROWS, _AWAY, _MAP = 20000, 22000, 28000   # view rows (6 each) / goods on the move (4 each) / overlay -> row, client only
_CNT = 19990                    # client: rows of the four lists
KIND, OTHER, OK, GOLD = 7100, 7101, 7102, 7103
GIVE, TAKE = 7110, 7210         # 24 rows of kind + 1, key, id, amount
_MAX = 24
TRADE, SPOILS, LORD, DUNGEON = 1, 2, 3, 4
GOODS, MEN, CAPTIVES, FIEF = 0, 1, 2, 3 # v55: id of a fief = the place
_FIRST = ek_food + 1
_END = [(store_add, ":end", "p_coop_player_00", coop_max_players)]


def _put(value, bits):
  return (multiplayer_message_put_int, coop_msg_reg, value, bits)


def _head():
  return [(multiplayer_message_init, coop_msg_reg), _put(0, coop_bits_wse2_pad)]


def _rows(player, base, body, end=()):
  """body for every row of an offer: :what (0..2), :key, :id, :amount, :at = first slot of the row"""
  return [
    (try_for_range, ":row", 0, _MAX),
      (store_mul, ":at", ":row", 4), (val_add, ":at", base),
      (player_get_slot, ":what", player, ":at"), (gt, ":what", 0), (val_sub, ":what", 1),
      (store_add, ":s", ":at", 1), (player_get_slot, ":key", player, ":s"),
      (val_add, ":s", 1), (player_get_slot, ":id", player, ":s"),
      (val_add, ":s", 1), (player_get_slot, ":amount", player, ":s"),
  ] + body + [(try_end)]


def _tell(player, text):
  return [(str_store_string, s61, "str_coop_tb_" + text), (call_script, "script_coop_server_notice", player)]


coop_table_scripts = [
  # ---------- server ----------
  ("coop_table_clear", [
    (store_script_param_1, ":player"),
    (try_for_range, ":slot", KIND, TAKE + 4 * _MAX), (player_set_slot, ":player", ":slot", 0), (try_end),
  ]),

  # Does the table still stand? OUTPUT: reg0 own party, reg1 own troop, reg2 party of the other side or 0, reg3 his troop or 0
  ("cf_coop_table_valid", [
    (store_script_param_1, ":player"),
    (call_script, "script_cf_coop_player_can_manage", ":player"),
    (player_get_party_id, ":party", ":player"), (player_get_troop_id, ":troop", ":player"),
    (player_get_slot, ":kind", ":player", KIND),
    (player_get_slot, ":other", ":player", OTHER),
    (assign, ":ok", 0), (assign, ":there", 0), (assign, ":who", 0),
    (try_begin),
      (eq, ":kind", TRADE),
      (val_sub, ":other", 1), (ge, ":other", 0), (player_is_active, ":other"),
      (call_script, "script_cf_coop_peer_trade_pair", ":player", ":other"),
      (player_slot_eq, ":other", KIND, TRADE),
      (store_add, ":mark", ":player", 1), (player_slot_eq, ":other", OTHER, ":mark"),
      (player_get_party_id, ":there", ":other"), (player_get_troop_id, ":who", ":other"),
      (assign, ":ok", 1),
    (else_try),
      (eq, ":kind", SPOILS),
      (party_slot_eq, ":party", slot_party_coop_post_btl_ready, 1),
      (neg|party_slot_ge, ":party", slot_party_coop_battle_outcome, coop_outcome_defeat),
      (assign, ":ok", 1),
    (else_try),
      (eq, ":kind", LORD),
      (gt, ":other", 0), (party_is_active, ":other"),
      (party_slot_eq, ":other", slot_party_type, spt_kingdom_hero_party),
      (party_slot_eq, ":other", slot_party_coop_battle, 0),
      (store_faction_of_party, ":a", ":party"), (store_faction_of_party, ":b", ":other"), (eq, ":a", ":b"),
      (store_distance_to_party_from_party, ":distance", ":party", ":other"), (le, ":distance", 3),
      (assign, ":there", ":other"), (assign, ":ok", 1),
    (else_try),
      (eq, ":kind", DUNGEON),
      (is_between, ":other", walled_centers_begin, walled_centers_end),
      (call_script, "script_coop_garrison_check", ":player", ":other"), (eq, reg0, coop_gar_ok),
      (assign, ":there", ":other"), (assign, ":ok", 1),
    (try_end),
    (eq, ":ok", 1),
    (assign, reg0, ":party"), (assign, reg1, ":troop"), (assign, reg2, ":there"), (assign, reg3, ":who"),
  ]),

  # How many of it does this side have? INPUT: party, troop or 0, kind of thing, key, id. OUTPUT: reg0
  ("coop_table_stock", [
    (store_script_param, ":party", 1), (store_script_param, ":troop", 2), (store_script_param, ":what", 3),
    (store_script_param, ":key", 4), (store_script_param, ":id", 5),
    (assign, ":have", 0),
    (try_begin),
      (eq, ":what", GOODS),
      (gt, ":troop", 0), (gt, ":id", 0),
      (troop_get_inventory_capacity, ":cap", ":troop"),
      (is_between, ":key", 0, ":cap"), (neq, ":key", ek_food), # v50: what he wears too
      (troop_get_inventory_slot, ":item", ":troop", ":key"), (eq, ":item", ":id"),
      (assign, ":have", 1),
    (else_try),
      (eq, ":what", MEN),
      (is_between, ":id", soldiers_begin, soldiers_end), (neg|troop_is_hero, ":id"),
      (party_count_members_of_type, ":have", ":party", ":id"),
    (else_try),
      (eq, ":what", CAPTIVES),
      (gt, ":id", 0),
      (party_count_prisoners_of_type, ":have", ":party", ":id"),
    (else_try),
      (eq, ":what", FIEF), (gt, ":troop", 0),
      (call_script, "script_cf_coop_fief_free", ":id", ":troop"),
      (assign, ":have", 1),
    (try_end),
    (assign, reg0, ":have"),
  ]),

  # The same for the battlefield: rows of the reward file that he has not taken yet. OUTPUT: reg0, reg1 = modifier
  ("coop_table_spoil", [
    (store_script_param, ":party", 1), (store_script_param, ":reward", 2), (store_script_param, ":what", 3),
    (store_script_param, ":key", 4), (store_script_param, ":id", 5),
    (assign, ":have", 0), (assign, ":modifier", 0),
    (assign, reg23, ":key"),
    (try_begin),
      (eq, ":what", GOODS),
      (is_between, ":key", 0, coop_reward_loot_rows),
      (store_add, ":receipt", slot_party_coop_reward_claim_begin, ":key"), (party_slot_eq, ":party", ":receipt", 0),
      (str_store_string, s51, "@lt_{reg23}_id"), (dict_get_int, ":item", ":reward", s51, -1), (eq, ":item", ":id"), (gt, ":id", 0),
      (str_store_string, s51, "@lt_{reg23}_md"), (dict_get_int, ":modifier", ":reward", s51, 0),
      (assign, ":have", 1),
    (else_try),
      (neq, ":what", GOODS),
      (is_between, ":key", 0, coop_reward_prisoner_rows),
      (store_add, ":receipt", slot_party_coop_reward_claim_begin + coop_reward_loot_rows, ":key"),
      (try_begin),
        (eq, ":what", MEN),
        (val_add, ":receipt", coop_reward_prisoner_rows),
        (str_store_string, s51, "@rs_{reg23}_t"), (str_store_string, s52, "@rs_{reg23}_c"),
      (else_try),
        (str_store_string, s51, "@pr_{reg23}_t"), (str_store_string, s52, "@pr_{reg23}_c"),
      (try_end),
      (dict_get_int, ":troop", ":reward", s51, -1), (eq, ":troop", ":id"), (gt, ":id", 0),
      (dict_get_int, ":have", ":reward", s52, 0),
      (party_get_slot, ":taken", ":party", ":receipt"), (val_sub, ":have", ":taken"), (val_max, ":have", 0),
    (try_end),
    (assign, reg0, ":have"), (assign, reg1, ":modifier"),
  ]),

  ("coop_table_reward_open", [
    (store_script_param_1, ":party"),
    (party_get_slot, reg22, ":party", slot_party_coop_owner_uid),
    (str_store_string, s50, "@coop_pb_{reg22}"),
    (dict_create, "$g_coop_tb_file"),
    (dict_load_file, "$g_coop_tb_file", s50, 0, 1),
    (assign, reg0, 0),
    (try_begin),
      (dict_get_int, ":value", "$g_coop_tb_file", "@bid", 0), (gt, ":value", 0),
      (party_slot_eq, ":party", slot_party_coop_reward_bid, ":value"),
      (dict_get_int, ":value", "$g_coop_tb_file", "@generation", 0),
      (party_slot_eq, ":party", slot_party_coop_reward_generation, ":value"),
      (assign, reg0, 1),
    (try_end),
  ]),

  # ---- what the players see
  ("coop_table_row", [
    (store_script_param, ":list", 1), (store_script_param, ":what", 2), (store_script_param, ":key", 3),
    (store_script_param, ":id", 4), (store_script_param, ":modifier", 5), (store_script_param, ":amount", 6),
    (try_begin),
      (lt, "$g_coop_tb_n", 240),
      (store_mul, ":at", "$g_coop_tb_n", 6), (val_add, ":at", _ROWS),
      (val_add, "$g_coop_tb_n", 1),
      (val_clamp, ":modifier", 0, 256), (val_clamp, ":amount", 0, 65536),
  ] + [i for k, v in enumerate((":list", ":what", ":key", ":id", ":modifier", ":amount")) for i in (
      (store_add, ":s", ":at", k), (troop_set_slot, T, ":s", v))] + [
    (try_end),
  ]),

  # Everything one side owns. INPUT: list, party, troop or 0, 1 = goods too, 1 = soldiers too, 1 = prisoners too
  ("coop_table_own", [
    (store_script_param, ":list", 1), (store_script_param, ":party", 2), (store_script_param, ":troop", 3),
    (store_script_param, ":goods", 4), (store_script_param, ":men", 5), (store_script_param, ":captives", 6),
    (try_begin),
      (eq, ":goods", 1), (gt, ":troop", 0),
      (troop_get_inventory_capacity, ":cap", ":troop"),
      (try_for_range, ":slot", 0, ":cap"),
        (neq, ":slot", ek_food),
        (troop_get_inventory_slot, ":item", ":troop", ":slot"), (gt, ":item", 0),
        (troop_get_inventory_slot_modifier, ":modifier", ":troop", ":slot"),
        (troop_inventory_slot_get_item_amount, ":amount", ":troop", ":slot"),
        (call_script, "script_coop_table_row", ":list", GOODS, ":slot", ":item", ":modifier", ":amount"),
      (try_end),
    (try_end),
    (try_begin),
      (eq, ":men", 1),
      (party_get_num_companion_stacks, ":n", ":party"),
      (try_for_range, ":i", 0, ":n"),
        (party_stack_get_troop_id, ":id", ":party", ":i"),
        (is_between, ":id", soldiers_begin, soldiers_end), (neg|troop_is_hero, ":id"),
        (assign, ":again", 0),
        (try_for_range, ":j", 0, ":i"), (party_stack_get_troop_id, ":before", ":party", ":j"), (eq, ":before", ":id"), (assign, ":again", 1), (try_end),
        (eq, ":again", 0),
        (party_count_members_of_type, ":amount", ":party", ":id"),
        (call_script, "script_coop_table_row", ":list", MEN, 0, ":id", 0, ":amount"),
      (try_end),
    (try_end),
    (try_begin),
      (eq, ":captives", 1),
      (party_get_num_prisoner_stacks, ":n", ":party"),
      (try_for_range, ":i", 0, ":n"),
        (party_prisoner_stack_get_troop_id, ":id", ":party", ":i"), (gt, ":id", 0),
        (assign, ":again", 0),
        (try_for_range, ":j", 0, ":i"), (party_prisoner_stack_get_troop_id, ":before", ":party", ":j"), (eq, ":before", ":id"), (assign, ":again", 1), (try_end),
        (eq, ":again", 0),
        (party_count_prisoners_of_type, ":amount", ":party", ":id"),
        (call_script, "script_coop_table_row", ":list", CAPTIVES, 0, ":id", 0, ":amount"),
      (try_end),
    (try_end),
  ]),

  # Rows of an offer. INPUT: list, player who holds them, first slot, troop that owns the goods or 0
  ("coop_table_offer", [
    (store_script_param, ":list", 1), (store_script_param, ":holder", 2), (store_script_param, ":base", 3),
    (store_script_param, ":troop", 4),
  ] + _rows(":holder", ":base", [
      (assign, ":modifier", 0), (assign, ":shown", ":amount"),
      (try_begin),
        (eq, ":what", GOODS), (gt, ":troop", 0),
        (troop_get_inventory_slot_modifier, ":modifier", ":troop", ":key"),
        (troop_inventory_slot_get_item_amount, ":shown", ":troop", ":key"),
      (else_try),
        (eq, ":what", GOODS), (assign, ":shown", 0),
      (try_end),
      (call_script, "script_coop_table_row", ":list", ":what", ":key", ":id", ":modifier", ":shown"),
  ]) + []),

  # Sends the rows that were collected. INPUT: player, lists that start again (bits)
  ("coop_table_flush", [
    (store_script_param, ":player", 1), (store_script_param, ":fresh", 2),
    (assign, ":from", 0), (assign, ":more", 1),
    (try_for_range, ":unused", 0, 13),
      (eq, ":more", 1),
      (store_sub, ":count", "$g_coop_tb_n", ":from"), (val_clamp, ":count", 0, 21),
  ] + _head() + [_put(4, 4), _put(":fresh", 4), _put(":count", 6),
      (store_add, ":to", ":from", ":count"),
      (try_for_range, ":row", ":from", ":to"),
        (store_mul, ":at", ":row", 6), (val_add, ":at", _ROWS),
  ] + [i for k, bits in enumerate((2, 2, 16, 16, 8, 16)) for i in (
        (store_add, ":s", ":at", k), (troop_get_slot, ":v", T, ":s"), _put(":v", bits))] + [
      (try_end),
      (multiplayer_send_composite_message_to_player, ":player", coop_ev_s2c_chat, coop_msg_reg),
      (assign, ":fresh", 0), (assign, ":from", ":to"),
      (ge, ":from", "$g_coop_tb_n"), (assign, ":more", 0),
    (try_end),
    (assign, "$g_coop_tb_n", 0),
  ]),

  # Names, money, room and both answers. kind 0 closes the window. INPUT: player
  ("coop_table_state", [
    (store_script_param_1, ":player"),
    (player_get_slot, ":kind", ":player", KIND), (player_get_slot, ":other", ":player", OTHER),
    (player_get_slot, ":ok", ":player", OK), (player_get_slot, ":gold", ":player", GOLD),
    (player_get_party_id, ":party", ":player"), (player_get_troop_id, ":troop", ":player"),
    (assign, ":his_ok", 0), (assign, ":his_gold", 0),
    (str_clear, s53),
    (try_begin),
      (eq, ":kind", TRADE), (val_sub, ":other", 1), (ge, ":other", 0), (player_is_active, ":other"),
      (player_get_slot, ":his_ok", ":other", OK), (player_get_slot, ":his_gold", ":other", GOLD),
      (player_get_party_id, ":there", ":other"), (ge, ":there", 0), (str_store_party_name, s53, ":there"),
    (else_try),
      (this_or_next|eq, ":kind", LORD), (eq, ":kind", DUNGEON),
      (gt, ":other", 0), (party_is_active, ":other"), (str_store_party_name, s53, ":other"),
    (try_end),
    (assign, ":purse", 0), (assign, ":bag", 0), (assign, ":men", 0), (assign, ":cells", 0),
    (try_begin),
      (gt, ":kind", 0), (gt, ":troop", 0), (ge, ":party", 0), (party_is_active, ":party"),
      (store_troop_gold, ":purse", ":troop"), (val_clamp, ":purse", 0, 16000000),
      (store_free_inventory_capacity, ":bag", ":troop"),
      (call_script, "script_coop_table_room", ":party", ":troop"), (assign, ":men", reg0), (assign, ":cells", reg1),
    (try_end),
    (val_clamp, ":bag", 0, 256), (val_clamp, ":men", 0, 1024), (val_clamp, ":cells", 0, 1024),
  ] + _head() + [_put(5, 4), _put(":kind", 4), _put(":ok", 1), _put(":his_ok", 1), _put(":gold", 20), _put(":his_gold", 20),
                 _put(":purse", 24), _put(":bag", 8), _put(":men", 10), _put(":cells", 10),
    (multiplayer_message_put_string, coop_msg_reg, s53),
    (multiplayer_send_composite_message_to_player, ":player", coop_ev_s2c_chat, coop_msg_reg),
  ]),

  # OUTPUT: reg0 = room for soldiers, reg1 = room for prisoners. INPUT: party, troop
  ("coop_table_room", [
    (store_script_param, ":party", 1), (store_script_param, ":troop", 2),
    (call_script, "script_coop_native_party_limit", ":troop"), (assign, ":men", reg0),
    (party_get_num_companions, ":now", ":party"), (val_sub, ":men", ":now"),
    (store_skill_level, ":cells", "skl_prisoner_management", ":troop"), (val_mul, ":cells", 5),
    (party_get_num_prisoners, ":now", ":party"), (val_sub, ":cells", ":now"),
    (assign, reg0, ":men"), (assign, reg1, ":cells"),
  ]),

  # INPUT: player, 1 = the long lists too
  ("coop_table_show", [
    (store_script_param, ":player", 1), (store_script_param, ":all", 2),
    (assign, "$g_coop_tb_n", 0),
    (try_begin),
      (call_script, "script_cf_coop_table_valid", ":player"),
      (assign, ":party", reg0), (assign, ":troop", reg1), (assign, ":there", reg2), (assign, ":who", reg3),
      (player_get_slot, ":kind", ":player", KIND), (player_get_slot, ":other", ":player", OTHER),
      (assign, ":fresh", 12),
      (try_begin),
        (eq, ":kind", TRADE),
        (val_sub, ":other", 1),
        (try_begin),
          (eq, ":all", 1), (assign, ":fresh", 15),
          (try_begin), # v55, first: the list has an end
            (call_script, "script_cf_coop_fief_pair", ":troop", ":who"),
            (call_script, "script_coop_fief_rows", 0, ":troop"), (call_script, "script_coop_fief_rows", 1, ":who"),
          (try_end),
          (call_script, "script_coop_table_own", 0, ":party", ":troop", 1, 1, 1),
          (call_script, "script_coop_table_own", 1, ":there", ":who", 1, 1, 1),
        (try_end),
        (call_script, "script_coop_table_offer", 2, ":player", GIVE, ":troop"),
        (call_script, "script_coop_table_offer", 3, ":other", GIVE, ":who"),
      (else_try),
        (eq, ":kind", SPOILS),
        (try_begin), (eq, ":all", 1), (assign, ":fresh", 15), (call_script, "script_coop_table_field", ":party"), (try_end),
        (call_script, "script_coop_table_offer", 3, ":player", TAKE, 0),
      (else_try),
        (eq, ":kind", LORD),
        (try_begin), (eq, ":all", 1), (assign, ":fresh", 15), (call_script, "script_coop_table_own", 0, ":party", 0, 0, 1, 1), (try_end),
        (call_script, "script_coop_table_offer", 2, ":player", GIVE, 0),
      (else_try),
        (try_begin),
          (eq, ":all", 1), (assign, ":fresh", 15),
          (call_script, "script_coop_table_own", 0, ":party", 0, 0, 0, 1),
          (call_script, "script_coop_table_own", 1, ":there", 0, 0, 0, 1),
        (try_end),
        (call_script, "script_coop_table_offer", 2, ":player", GIVE, 0),
        (call_script, "script_coop_table_offer", 3, ":player", TAKE, 0),
      (try_end),
      (call_script, "script_coop_table_state", ":player"),
      (call_script, "script_coop_table_flush", ":player", ":fresh"),
    (try_end),
  ]),

  # What still lies on the battlefield. INPUT: party
  ("coop_table_field", [
    (store_script_param_1, ":party"),
    (call_script, "script_coop_table_reward_open", ":party"),
    (try_begin),
      (eq, reg0, 1),
  ] + [i for what, text, limit, letter in ((GOODS, "@lt_n", coop_reward_loot_rows, "lt"), (MEN, "@rs_n", coop_reward_prisoner_rows, "rs"),
                                           (CAPTIVES, "@pr_n", coop_reward_prisoner_rows, "pr")) for i in [
      (dict_get_int, ":n", "$g_coop_tb_file", text, 0), (val_clamp, ":n", 0, limit + 1),
      (try_for_range, ":row", 0, ":n"),
        (assign, reg23, ":row"),
        (str_store_string, s51, "@%s_{reg23}_%s" % (letter, "id" if what == GOODS else "t")),
        (dict_get_int, ":id", "$g_coop_tb_file", s51, -1),
        (call_script, "script_coop_table_spoil", ":party", "$g_coop_tb_file", what, ":row", ":id"),
        (assign, ":have", reg0), (assign, ":modifier", reg1), (gt, ":have", 0),
        (try_begin),
          (eq, what, GOODS), (assign, reg23, ":row"),
          (str_store_string, s51, "@lt_{reg23}_am"), (dict_get_int, ":have", "$g_coop_tb_file", s51, 0),
        (try_end),
        (call_script, "script_coop_table_row", 1, what, ":row", ":id", ":modifier", ":have"),
      (try_end)]] + [
    (try_end),
    (dict_free, "$g_coop_tb_file"),
  ]),

  # ---- opening and closing. INPUT: player, kind, other player + 1 or party
  ("coop_table_open", [
    (store_script_param, ":player", 1), (store_script_param, ":kind", 2), (store_script_param, ":other", 3),
    (call_script, "script_coop_table_clear", ":player"),
    (player_set_slot, ":player", KIND, ":kind"), (player_set_slot, ":player", OTHER, ":other"),
  ]),

  ("coop_table_trade", [
    (store_script_param, ":a", 1), (store_script_param, ":b", 2),
    (store_add, ":mark", ":b", 1), (call_script, "script_coop_table_open", ":a", TRADE, ":mark"),
    (store_add, ":mark", ":a", 1), (call_script, "script_coop_table_open", ":b", TRADE, ":mark"),
    (try_for_range, ":k", 0, 2),
      (assign, ":p", ":a"), (try_begin), (eq, ":k", 1), (assign, ":p", ":b"), (try_end),
      (player_get_party_id, ":party", ":p"), (party_set_ai_behavior, ":party", ai_bhvr_hold),
      (call_script, "script_coop_table_show", ":p", 1),
    (try_end),
  ]),

  # A talk with a lord of his kingdom, "I want to give some troops to you". INPUT: player, party
  ("coop_give_open", [
    (store_script_param, ":player", 1), (store_script_param, ":with", 2),
    (call_script, "script_coop_table_open", ":player", LORD, ":with"),
    (try_begin),
      (call_script, "script_cf_coop_table_valid", ":player"),
      (call_script, "script_coop_give_roster", ":player", ":with"), # v46: the party window of the game instead of the table
    (else_try),
      (call_script, "script_coop_table_clear", ":player"),
    (try_end),
  ]),

  # Ends the table on both sides. INPUT: player, text or 0
  ("coop_table_end", [
    (store_script_param, ":player", 1), (store_script_param, ":text", 2),
    (player_get_slot, ":kind", ":player", KIND), (player_get_slot, ":other", ":player", OTHER),
    (call_script, "script_coop_table_clear", ":player"),
    (call_script, "script_coop_table_state", ":player"),
    (try_begin),
      (eq, ":kind", TRADE), (val_sub, ":other", 1), (ge, ":other", 0), (player_is_active, ":other"),
      (store_add, ":mark", ":player", 1), (player_slot_eq, ":other", OTHER, ":mark"), (player_slot_eq, ":other", KIND, TRADE),
      (call_script, "script_coop_table_clear", ":other"),
      (call_script, "script_coop_table_state", ":other"),
      (gt, ":text", 0),
      (str_store_string, s61, ":text"), (call_script, "script_coop_server_notice", ":other"),
    (try_end),
    (try_begin),
      (gt, ":text", 0), (str_store_string, s61, ":text"), (call_script, "script_coop_server_notice", ":player"),
    (try_end),
  ]),

  # Four times a second. INPUT: player
  ("coop_table_tick", [
    (store_script_param_1, ":player"),
    (try_begin),
      (player_slot_ge, ":player", KIND, 1),
      (assign, ":stands", 0),
      (try_begin), (call_script, "script_cf_coop_table_valid", ":player"), (assign, ":stands", 1), (try_end),
      (eq, ":stands", 0),
      (assign, ":text", 0),
      (try_begin), (player_slot_eq, ":player", KIND, TRADE), (assign, ":text", "str_coop_tb_broken"), (try_end),
      (call_script, "script_coop_table_end", ":player", ":text"),
    (try_end),
  ]),

  # ---- one click. INPUT: player whose rows change, first slot, what, key, id, change, how many there are
  ("coop_table_change", [
    (store_script_param, ":holder", 1), (store_script_param, ":base", 2), (store_script_param, ":thing", 3),
    (store_script_param, ":k", 4), (store_script_param, ":i", 5), (store_script_param, ":delta", 6), (store_script_param, ":stock", 7),
    (assign, ":found", -1), (assign, ":free", -1),
    (try_for_range, ":row", 0, _MAX),
      (store_mul, ":at", ":row", 4), (val_add, ":at", ":base"),
      (player_get_slot, ":what", ":holder", ":at"),
      (try_begin),
        (eq, ":what", 0), (try_begin), (eq, ":free", -1), (assign, ":free", ":at"), (try_end),
      (else_try),
        (val_sub, ":what", 1), (eq, ":what", ":thing"),
        (store_add, ":s", ":at", 1), (player_slot_eq, ":holder", ":s", ":k"),
        (val_add, ":s", 1), (player_slot_eq, ":holder", ":s", ":i"),
        (assign, ":found", ":at"),
      (try_end),
    (try_end),
    (assign, reg0, 0),
    (try_begin),
      (eq, ":found", -1), (gt, ":delta", 0), (gt, ":stock", 0), (ge, ":free", 0),
      (assign, ":found", ":free"),
      (store_add, ":value", ":thing", 1), (player_set_slot, ":holder", ":found", ":value"),
      (store_add, ":s", ":found", 1), (player_set_slot, ":holder", ":s", ":k"),
      (val_add, ":s", 1), (player_set_slot, ":holder", ":s", ":i"),
      (val_add, ":s", 1), (player_set_slot, ":holder", ":s", 0),
    (try_end),
    (try_begin),
      (ge, ":found", 0),
      (store_add, ":s", ":found", 3), (player_get_slot, ":amount", ":holder", ":s"),
      (val_add, ":amount", ":delta"), (val_min, ":amount", ":stock"), (val_max, ":amount", 0),
      (player_set_slot, ":holder", ":s", ":amount"),
      (try_begin), (eq, ":amount", 0), (player_set_slot, ":holder", ":found", 0), (try_end),
      (assign, reg0, 1),
    (try_end),
  ]),

  # 141. INPUT: player
  ("coop_table_recv", [
    (store_script_param_1, ":player"),
    (multiplayer_cur_message_get_int, ":op", 4),
    (multiplayer_cur_message_get_int, ":side", 1),
    (multiplayer_cur_message_get_int, ":what", 2),
    (multiplayer_cur_message_get_int, ":key", 16),
    (multiplayer_cur_message_get_int, ":id", 16),
    (multiplayer_cur_message_get_int, ":less", 1),
    (multiplayer_cur_message_get_int, ":amount", 20),
    (try_begin),
      (eq, ":op", 4), # look through the spoils
      (call_script, "script_coop_table_open", ":player", SPOILS, 0),
      (call_script, "script_coop_table_show", ":player", 1),
    (else_try),
      (eq, ":op", 5), # the dungeon of his own town
      (call_script, "script_coop_table_open", ":player", DUNGEON, ":key"),
      (call_script, "script_coop_table_show", ":player", 1),
    (else_try),
      (player_slot_ge, ":player", KIND, 1),
      (try_begin),
        (eq, ":op", 0),
        (assign, ":text", 0),
        (try_begin), (player_slot_eq, ":player", KIND, TRADE), (assign, ":text", "str_coop_tb_left"), (try_end),
        (call_script, "script_coop_table_end", ":player", ":text"),
      (else_try),
        (call_script, "script_cf_coop_table_valid", ":player"),
        (assign, ":party", reg0), (assign, ":troop", reg1), (assign, ":there", reg2), (assign, ":who", reg3),
        (player_get_slot, ":kind", ":player", KIND), (player_get_slot, ":other", ":player", OTHER), (val_sub, ":other", 1),
        (assign, ":changed", 0),
        (try_begin),
          (eq, ":op", 1),
          (try_begin), (eq, ":less", 1), (val_mul, ":amount", -1), (try_end),
          (assign, ":holder", ":player"), (assign, ":base", GIVE),
          (try_begin),
            (eq, ":side", 0),
            (neq, ":kind", SPOILS),
            (try_begin),
              (this_or_next|eq, ":kind", TRADE),
              (this_or_next|eq, ":what", CAPTIVES), (eq, ":kind", LORD),
              (call_script, "script_coop_table_stock", ":party", ":troop", ":what", ":key", ":id"), (assign, ":stock", reg0),
            (else_try),
              (assign, ":stock", 0),
            (try_end),
          (else_try),
            (eq, ":side", 1), (eq, ":kind", TRADE),
            (assign, ":holder", ":other"),
            (call_script, "script_coop_table_stock", ":there", ":who", ":what", ":key", ":id"), (assign, ":stock", reg0),
          (else_try),
            (eq, ":side", 1), (eq, ":kind", SPOILS),
            (assign, ":base", TAKE),
            (call_script, "script_coop_table_reward_open", ":party"),
            (assign, ":stock", 0),
            (try_begin),
              (eq, reg0, 1),
              (call_script, "script_coop_table_spoil", ":party", "$g_coop_tb_file", ":what", ":key", ":id"), (assign, ":stock", reg0),
            (try_end),
            (dict_free, "$g_coop_tb_file"),
          (else_try),
            (assign, ":base", TAKE), (assign, ":stock", 0),
            (eq, ":kind", DUNGEON), (eq, ":what", CAPTIVES),
            (call_script, "script_coop_table_stock", ":there", 0, ":what", ":key", ":id"), (assign, ":stock", reg0),
          (try_end),
          (this_or_next|neq, ":kind", LORD), (neq, ":what", GOODS),
          (try_begin), # v55
            (eq, ":what", FIEF), (gt, ":stock", 0),
            (assign, ":stock", 0), (eq, ":kind", TRADE),
            (call_script, "script_cf_coop_fief_pair", ":troop", ":who"),
            (assign, ":stock", 1),
          (try_end),
          (call_script, "script_coop_table_change", ":holder", ":base", ":what", ":key", ":id", ":amount", ":stock"),
          (assign, ":changed", reg0),
        (else_try),
          (eq, ":op", 2), (eq, ":kind", TRADE),
          (try_begin), (eq, ":less", 1), (val_mul, ":amount", -1), (try_end),
          (player_get_slot, ":gold", ":player", GOLD), (val_add, ":gold", ":amount"),
          (store_troop_gold, ":purse", ":troop"), (val_min, ":purse", 1000000), (val_min, ":gold", ":purse"), (val_max, ":gold", 0),
          (player_set_slot, ":player", GOLD, ":gold"),
          (assign, ":changed", 1),
        (else_try),
          (eq, ":op", 3),
          (player_set_slot, ":player", OK, 1),
          (try_begin),
            (eq, ":kind", TRADE),
            (try_begin),
              (player_slot_eq, ":other", OK, 1),
              (call_script, "script_coop_table_exchange", ":player", ":other"),
            (else_try),
              (call_script, "script_coop_table_state", ":player"), (call_script, "script_coop_table_state", ":other"),
            (try_end),
          (else_try),
            (eq, ":kind", SPOILS),
            (call_script, "script_coop_table_take_spoils", ":player", ":party", ":troop"),
          (else_try),
            (call_script, "script_coop_table_hand_over", ":player", ":party", ":troop", ":there"),
          (try_end),
        (try_end),
        (eq, ":changed", 1),
        (player_set_slot, ":player", OK, 0),
        (try_begin),
          (eq, ":kind", TRADE),
          (player_set_slot, ":other", OK, 0),
          (call_script, "script_coop_table_show", ":other", 0),
        (try_end),
        (call_script, "script_coop_table_show", ":player", 0),
      (try_end),
    (try_end),
  ]),

  # ---- the trade itself
  # Is everything he offers still his? OUTPUT: reg0 = 1, reg1 goods, reg2 soldiers, reg3 prisoners
  ("coop_table_count", [
    (store_script_param, ":player", 1), (store_script_param, ":party", 2), (store_script_param, ":troop", 3),
    (assign, ":fine", 1), (assign, ":goods", 0), (assign, ":men", 0), (assign, ":captives", 0), (assign, ":worn", 0), (assign, ":fiefs", 0),
  ] + _rows(":player", GIVE, [
      (call_script, "script_coop_table_stock", ":party", ":troop", ":what", ":key", ":id"),
      (try_begin), (lt, reg0, ":amount"), (assign, ":fine", 0), (try_end),
      (try_begin), (eq, ":what", GOODS), (val_add, ":goods", 1), (try_begin), (lt, ":key", ek_food), (val_add, ":worn", 1), (try_end),
      (else_try), (eq, ":what", MEN), (val_add, ":men", ":amount"),
      (else_try), (eq, ":what", FIEF), (val_add, ":fiefs", 1),
      (else_try), (val_add, ":captives", ":amount"), (try_end),
  ]) + [
    (player_get_slot, ":gold", ":player", GOLD), (store_troop_gold, ":purse", ":troop"),
    (try_begin), (lt, ":purse", ":gold"), (assign, ":fine", 0), (try_end),
    (assign, reg0, ":fine"), (assign, reg1, ":goods"), (assign, reg2, ":men"), (assign, reg3, ":captives"),
    (store_sub, reg4, ":goods", ":worn"), # places that become free in his bags
    (assign, reg5, ":fiefs"),
  ]),

  # Goods leave his bags. INPUT: player, troop, first slot of the buffer. OUTPUT: reg0 = rows
  ("coop_table_unpack", [
    (store_script_param, ":player", 1), (store_script_param, ":troop", 2), (store_script_param, ":to", 3),
    (assign, ":n", 0),
  ] + _rows(":player", GIVE, [
      (eq, ":what", GOODS), (gt, ":amount", 0),
      (store_mul, ":b", ":n", 3), (val_add, ":b", ":to"),
      (troop_set_slot, T, ":b", ":id"),
      (troop_get_inventory_slot_modifier, ":v", ":troop", ":key"), (val_add, ":b", 1), (troop_set_slot, T, ":b", ":v"),
      (troop_inventory_slot_get_item_amount, ":v", ":troop", ":key"), (val_add, ":b", 1), (troop_set_slot, T, ":b", ":v"),
      (troop_set_inventory_slot, ":troop", ":key", -1),
      (val_add, ":n", 1),
  ]) + [(assign, reg0, ":n")]),

  # INPUT: troop, first slot of the buffer, rows
  ("coop_table_pack", [
    (store_script_param, ":troop", 1), (store_script_param, ":from", 2), (store_script_param, ":n", 3),
    (troop_get_inventory_capacity, ":cap", ":troop"),
    (try_for_range, ":row", 0, ":n"),
      (store_mul, ":b", ":row", 3), (val_add, ":b", ":from"),
      (troop_get_slot, ":item", T, ":b"), (val_add, ":b", 1), (troop_get_slot, ":modifier", T, ":b"),
      (val_add, ":b", 1), (troop_get_slot, ":amount", T, ":b"),
      (assign, ":target", -1),
      (try_for_range, ":slot", _FIRST, ":cap"),
        (eq, ":target", -1), (troop_get_inventory_slot, ":old", ":troop", ":slot"), (lt, ":old", 0), (assign, ":target", ":slot"),
      (try_end),
      (ge, ":target", 0),
      (call_script, "script_coop_write_inventory_entry", ":troop", ":target", ":item", ":modifier", ":amount"),
    (try_end),
  ]),

  # Soldiers and prisoners of an offer change sides. INPUT: player, first slot, from, to
  ("coop_table_march", [
    (store_script_param, ":player", 1), (store_script_param, ":base", 2), (store_script_param, ":from", 3), (store_script_param, ":to", 4),
  ] + _rows(":player", ":base", [
      (try_begin),
        (eq, ":what", MEN),
        (call_script, "script_coop_garrison_move", ":from", ":to", ":id", ":amount"),
      (else_try),
        (eq, ":what", CAPTIVES),
        (party_remove_prisoners, ":from", ":id", ":amount"), (assign, ":gone", reg0),
        (gt, ":gone", 0),
        (party_add_prisoners, ":to", ":id", ":gone"),
        (troop_is_hero, ":id"),
        (troop_set_slot, ":id", slot_troop_prisoner_of_party, ":to"),
      (try_end),
  ]) + []),

  ("coop_table_exchange", [
    (store_script_param, ":a", 1), (store_script_param, ":b", 2),
    (player_get_party_id, ":pa", ":a"), (player_get_party_id, ":pb", ":b"),
    (player_get_troop_id, ":ta", ":a"), (player_get_troop_id, ":tb", ":b"),
    (assign, ":why", "str_coop_tb_changed"), (assign, ":done", 0),
    (try_begin),
      (call_script, "script_cf_coop_table_valid", ":a"),
      (call_script, "script_coop_table_count", ":a", ":pa", ":ta"), (eq, reg0, 1),
      (assign, ":ga", reg1), (assign, ":ma", reg2), (assign, ":ca", reg3), (assign, ":fa", reg4), (assign, ":fiefs", reg5),
      (call_script, "script_coop_table_count", ":b", ":pb", ":tb"), (eq, reg0, 1),
      (assign, ":gb", reg1), (assign, ":mb", reg2), (assign, ":cb", reg3), (assign, ":fb", reg4), (val_add, ":fiefs", reg5),
      (assign, ":vassals", 1), # v55: one of them may have left the king since then
      (try_begin), (gt, ":fiefs", 0), (assign, ":vassals", 0), (call_script, "script_cf_coop_fief_pair", ":ta", ":tb"), (assign, ":vassals", 1), (try_end),
      (eq, ":vassals", 1),
      (player_get_slot, ":gold_a", ":a", GOLD), (player_get_slot, ":gold_b", ":b", GOLD),
      (assign, ":why", "str_coop_tb_room"),
      (store_free_inventory_capacity, ":room", ":ta"), (val_add, ":room", ":fa"), (ge, ":room", ":gb"),
      (store_free_inventory_capacity, ":room", ":tb"), (val_add, ":room", ":fb"), (ge, ":room", ":ga"),
      (call_script, "script_coop_table_room", ":pa", ":ta"), (assign, ":men", reg0), (assign, ":cells", reg1),
      (val_add, ":men", ":ma"), (val_add, ":cells", ":ca"),
      (this_or_next|ge, ":men", ":mb"), (ge, ":ma", ":mb"), (this_or_next|ge, ":cells", ":cb"), (ge, ":ca", ":cb"),
      (call_script, "script_coop_table_room", ":pb", ":tb"), (assign, ":men", reg0), (assign, ":cells", reg1),
      (val_add, ":men", ":mb"), (val_add, ":cells", ":cb"),
      (this_or_next|ge, ":men", ":ma"), (ge, ":mb", ":ma"), (this_or_next|ge, ":cells", ":ca"), (ge, ":cb", ":ca"),
      (store_troop_gold, ":purse", ":ta"), (val_sub, ":purse", ":gold_a"), (val_add, ":purse", ":gold_b"),
      (is_between, ":purse", 0, coop_market_gold_limit + 1),
      (store_troop_gold, ":purse", ":tb"), (val_sub, ":purse", ":gold_b"), (val_add, ":purse", ":gold_a"),
      (is_between, ":purse", 0, coop_market_gold_limit + 1),
      (assign, ":why", "str_coop_tb_saving"),
      (party_get_slot, ":sa", ":pa", slot_party_coop_market_applied), (party_slot_eq, ":pa", slot_party_coop_market_confirmed, ":sa"),
      (party_get_slot, ":sb", ":pb", slot_party_coop_market_applied), (party_slot_eq, ":pb", slot_party_coop_market_confirmed, ":sb"),
      (val_add, ":sa", 1), (lt, ":sa", coop_market_id_limit), (val_add, ":sb", 1), (lt, ":sb", coop_market_id_limit),
      (call_script, "script_cf_coop_economy_checkpoint_ready"),
      # Nothing can fail from here on.
      (call_script, "script_coop_table_unpack", ":a", ":ta", _AWAY), (assign, ":na", reg0),
      (call_script, "script_coop_table_unpack", ":b", ":tb", _AWAY + 200), (assign, ":nb", reg0),
      (call_script, "script_coop_table_pack", ":tb", _AWAY, ":na"),
      (call_script, "script_coop_table_pack", ":ta", _AWAY + 200, ":nb"),
      (call_script, "script_coop_table_march", ":a", GIVE, ":pa", ":pb"),
      (call_script, "script_coop_table_march", ":b", GIVE, ":pb", ":pa"),
      (try_begin), (gt, ":fiefs", 0), (call_script, "script_coop_fief_march", ":a", ":ta", ":tb"), (call_script, "script_coop_fief_march", ":b", ":tb", ":ta"), (try_end),
      (try_begin), (gt, ":gold_a", 0), (troop_remove_gold, ":ta", ":gold_a"), (troop_add_gold, ":tb", ":gold_a"), (try_end),
      (try_begin), (gt, ":gold_b", 0), (troop_remove_gold, ":tb", ":gold_b"), (troop_add_gold, ":ta", ":gold_b"), (try_end),
      (party_set_slot, ":pa", slot_party_coop_market_applied, ":sa"), (party_set_slot, ":pb", slot_party_coop_market_applied, ":sb"),
      (call_script, "script_coop_market_confirm", ":pa"),
      (try_begin), (eq, reg0, coop_market_saved), (party_set_slot, ":pb", slot_party_coop_market_confirmed, ":sb"), (try_end),
      (assign, reg1, ":pa"), (assign, reg2, ":pb"), (assign, reg3, ":na"), (assign, reg4, ":nb"), (assign, reg5, ":ma"), (assign, reg6, ":mb"),
      (assign, reg7, ":ca"), (assign, reg8, ":cb"), (assign, reg9, ":gold_a"), (assign, reg10, ":gold_b"),
      (str_store_string, s60, "@[COOP] TAKAS: {reg1} <-> {reg2} esya {reg3}/{reg4} asker {reg5}/{reg6} esir {reg7}/{reg8} dinar {reg9}/{reg10}"),
      (call_script, "script_coop_server_log"),
      (assign, ":done", 1),
    (try_end),
    (try_for_range, ":k", 0, 2),
      (assign, ":p", ":a"), (assign, ":t", ":ta"), (try_begin), (eq, ":k", 1), (assign, ":p", ":b"), (assign, ":t", ":tb"), (try_end),
      (try_begin),
        (eq, ":done", 1),
        (call_script, "script_coop_server_send_inventory", ":p", ":t"), (call_script, "script_coop_server_send_party_sync", ":p"),
      (else_try),
        (player_set_slot, ":p", OK, 0),
        (str_store_string, s61, ":why"), (call_script, "script_coop_server_notice", ":p"),
        (call_script, "script_coop_table_show", ":p", 1),
      (try_end),
    (try_end),
    (try_begin), (eq, ":done", 1), (call_script, "script_coop_table_end", ":a", "str_coop_tb_done"), (try_end),
  ]),

  # What he picked from the battlefield. coop_claim_reward_rows asks here for every row. INPUT: kind of thing, row. OUTPUT: reg0
  ("cf_coop_claim_wanted", [
    (store_script_param, ":thing", 1), (store_script_param, ":row_no", 2),
    (assign, ":want", 0),
    (try_begin),
      (le, "$g_coop_tb_only", 0), (assign, ":want", 9999), # the old way: everything that fits
    (else_try),
      (store_sub, ":player", "$g_coop_tb_only", 1),
  ] + _rows(":player", TAKE, [(eq, ":what", ":thing"), (eq, ":key", ":row_no"), (assign, ":want", ":amount")]) + [
    (try_end),
    (gt, ":want", 0),
    (assign, reg0, ":want"),
  ]),

  ("coop_table_take_spoils", [
    (store_script_param, ":player", 1), (store_script_param, ":party", 2), (store_script_param, ":troop", 3),
    (assign, ":taken", 0),
    (party_get_slot, ":serial", ":party", slot_party_coop_market_applied),
    (try_begin),
      (party_slot_eq, ":party", slot_party_coop_market_confirmed, ":serial"),
      (val_add, ":serial", 1), (lt, ":serial", coop_market_id_limit),
      (call_script, "script_coop_table_reward_open", ":party"),
      (try_begin),
        (eq, reg0, 1),
        (store_add, "$g_coop_tb_only", ":player", 1),
        (call_script, "script_coop_claim_reward_rows", ":party", ":troop", "$g_coop_tb_file", 1), (val_add, ":taken", reg0),
        (call_script, "script_coop_claim_reward_rows", ":party", ":troop", "$g_coop_tb_file", 0), (val_add, ":taken", reg0),
        (assign, "$g_coop_tb_only", 0),
      (try_end),
      (dict_free, "$g_coop_tb_file"),
      (gt, ":taken", 0),
      (store_application_time, ":now"), (party_set_slot, ":party", slot_party_coop_post_btl_ms, ":now"),
      (party_set_slot, ":party", slot_party_coop_market_applied, ":serial"),
      (call_script, "script_coop_server_session_checkpoint"),
      (party_set_slot, ":party", slot_party_coop_market_confirmed, ":serial"),
      (call_script, "script_coop_server_send_inventory", ":player", ":troop"),
      (call_script, "script_coop_server_send_party_sync", ":player"),
    (else_try),
      (party_get_slot, ":serial", ":party", slot_party_coop_market_applied),
      (neg|party_slot_eq, ":party", slot_party_coop_market_confirmed, ":serial"),
      (call_script, "script_coop_market_confirm", ":party"),
  ] + _tell(":player", "saving") + [
    (else_try),
  ] + _tell(":player", "none") + [
    (try_end),
    (try_begin),
      (gt, ":taken", 0),
      (assign, reg1, ":taken"),
  ] + _tell(":player", "taken") + [
      (call_script, "script_coop_table_open", ":player", SPOILS, 0),
    (try_end),
    (player_set_slot, ":player", OK, 0),
    (call_script, "script_coop_table_show", ":player", 1),
  ]),

  # Soldiers for a lord, prisoners into the dungeon and out of it. INPUT: player, party, troop, other party
  ("coop_table_hand_over", [
    (store_script_param, ":player", 1), (store_script_param, ":party", 2), (store_script_param, ":troop", 3), (store_script_param, ":there", 4),
    (assign, ":men", 0), (assign, ":out", 0), (assign, ":fine", 1),
  ] + _rows(":player", GIVE, [
      (call_script, "script_coop_table_stock", ":party", 0, ":what", ":key", ":id"),
      (try_begin), (lt, reg0, ":amount"), (assign, ":fine", 0), (try_end), (val_add, ":men", ":amount"),
      (try_begin), (eq, ":what", CAPTIVES), (val_sub, ":out", ":amount"), (try_end),
  ]) + _rows(":player", TAKE, [
      (call_script, "script_coop_table_stock", ":there", 0, ":what", ":key", ":id"),
      (try_begin), (lt, reg0, ":amount"), (assign, ":fine", 0), (try_end), (val_add, ":men", ":amount"), (val_add, ":out", ":amount"),
  ]) + [
    (call_script, "script_coop_table_room", ":party", ":troop"),
    (try_begin),
      (eq, ":fine", 1), (gt, ":men", 0),
      (this_or_next|le, ":out", 0), (le, ":out", reg1),
      (call_script, "script_coop_table_march", ":player", GIVE, ":party", ":there"),
      (call_script, "script_coop_table_march", ":player", TAKE, ":there", ":party"),
      (call_script, "script_coop_server_send_party_sync", ":player"),
      (call_script, "script_coop_server_session_checkpoint"),
      (call_script, "script_coop_table_end", ":player", "str_coop_tb_handed"),
    (else_try),
      (player_set_slot, ":player", OK, 0),
  ] + _tell(":player", "room") + [
      (call_script, "script_coop_table_show", ":player", 1),
    (try_end),
  ]),

  # ---------- client ----------
  # INPUT: op, side, what, key, id, less, amount
  ("coop_client_table_send", [
    (store_script_param, ":op", 1), (store_script_param, ":side", 2), (store_script_param, ":what", 3), (store_script_param, ":key", 4),
    (store_script_param, ":id", 5), (store_script_param, ":less", 6), (store_script_param, ":amount", 7),
  ] + _head() + [_put(":op", 4), _put(":side", 1), _put(":what", 2), _put(":key", 16), _put(":id", 16), _put(":less", 1), _put(":amount", 20),
    (multiplayer_send_composite_message_to_server, coop_ev_c2s_table, coop_msg_reg),
  ]),

  ("coop_client_table_rows", [
    (multiplayer_cur_message_get_int, ":fresh", 4),
    (multiplayer_cur_message_get_int, ":count", 6),
    (try_for_range, ":list", 0, 4),
      (store_add, ":s", _CNT, ":list"),
      (assign, ":bit", 1), (try_for_range, ":unused", 0, ":list"), (val_mul, ":bit", 2), (try_end),
      (store_and, ":hit", ":fresh", ":bit"), (gt, ":hit", 0),
      (troop_set_slot, T, ":s", 0),
    (try_end),
    (try_for_range, ":unused", 0, ":count"),
      (multiplayer_cur_message_get_int, ":list", 2),
      (store_add, ":s", _CNT, ":list"), (troop_get_slot, ":n", T, ":s"),
      (store_add, ":next", ":n", 1), (troop_set_slot, T, ":s", ":next"),
      (store_mul, ":at", ":list", 1500), (val_add, ":at", _ROWS), (val_mul, ":n", 5), (val_add, ":at", ":n"),
  ] + [i for k, bits in enumerate((2, 16, 16, 8, 16)) for i in (
      (multiplayer_cur_message_get_int, ":v", bits), (store_add, ":s", ":at", k), (troop_set_slot, T, ":s", ":v"))] + [
    (try_end),
    (assign, "$g_coop_tb_dirty", 1),
  ]),

  ("coop_client_table_state", [
    (multiplayer_cur_message_get_int, ":kind", 4),
    (multiplayer_cur_message_get_int, "$g_coop_tb_ok", 1), (multiplayer_cur_message_get_int, "$g_coop_tb_his_ok", 1),
    (multiplayer_cur_message_get_int, "$g_coop_tb_gold", 20), (multiplayer_cur_message_get_int, "$g_coop_tb_his_gold", 20),
    (multiplayer_cur_message_get_int, "$g_coop_tb_purse", 24), (multiplayer_cur_message_get_int, "$g_coop_tb_bag", 8),
    (multiplayer_cur_message_get_int, "$g_coop_tb_men", 10), (multiplayer_cur_message_get_int, "$g_coop_tb_cells", 10),
    (multiplayer_cur_message_get_string, s53),
    ] + own_words(s53) + [
    (troop_set_name, "trp_temp_troop", s53),
    (try_begin),
      (gt, ":kind", 0), (neq, ":kind", "$g_coop_tb_kind"),
      (assign, "$g_coop_tb_tab", 0), (assign, "$g_coop_tb_left", 0), (assign, "$g_coop_tb_right", 0),
      (try_begin), (ge, ":kind", LORD), (assign, "$g_coop_tb_tab", CAPTIVES), (try_end),
      (try_begin), (eq, ":kind", LORD), (assign, "$g_coop_tb_tab", MEN), (try_end),
    (try_end),
    (assign, "$g_coop_tb_kind", ":kind"),
    (assign, "$g_coop_tb_dirty", 1),
  ]),

  # Opens the window or draws it again. Called four times a second.
  ("coop_client_table_tick", [
    (try_begin),
      (gt, "$g_coop_tb_kind", 0), (eq, "$g_coop_tb_dirty", 1),
      (neg|is_presentation_active, "prsnt_coop_table"),
      (neg|is_presentation_active, "prsnt_coop_loading"), (neg|is_presentation_active, "prsnt_coop_dialog"),
      (start_presentation, "prsnt_coop_table"),
    (try_end),
  ]),

  # The k-th row of a list on the open page of goods, soldiers or prisoners. INPUT: list, k. OUTPUT: reg0 = row or -1
  ("coop_client_table_find", [
    (store_script_param, ":list", 1), (store_script_param, ":k", 2),
    (store_add, ":s", _CNT, ":list"), (troop_get_slot, ":n", T, ":s"),
    (assign, ":found", -1),
    (try_for_range, ":row", 0, ":n"),
      (eq, ":found", -1),
      (store_mul, ":at", ":list", 1500), (val_add, ":at", _ROWS), (store_mul, ":r", ":row", 5), (val_add, ":at", ":r"),
      (this_or_next|ge, ":list", 2), (troop_slot_eq, T, ":at", "$g_coop_tb_tab"),
      (try_begin), (eq, ":k", 0), (assign, ":found", ":row"), (try_end),
      (val_sub, ":k", 1),
    (try_end),
    (assign, reg0, ":found"),
  ]),

  # Writes the line of a row. INPUT: list, row. OUTPUT: s1, reg0 = colour
  ("coop_client_table_line", [
    (store_script_param, ":list", 1), (store_script_param, ":row", 2),
    (store_mul, ":at", ":list", 1500), (val_add, ":at", _ROWS), (store_mul, ":r", ":row", 5), (val_add, ":at", ":r"),
    (troop_get_slot, ":what", T, ":at"),
    (store_add, ":s", ":at", 1), (troop_get_slot, ":key", T, ":s"),
    (val_add, ":s", 1), (troop_get_slot, ":id", T, ":s"),
    (val_add, ":s", 2), (troop_get_slot, reg1, T, ":s"),
    (assign, ":colour", 0xFFE8DCC0),
    (try_begin),
      (eq, ":what", GOODS), (str_store_item_name, s1, ":id"),
      (try_begin), (gt, reg1, 1), (str_store_string, s1, "@{s1} ({reg1})"), (try_end),
      (try_begin), (eq, "$g_coop_tb_kind", TRADE), (lt, ":key", ek_food), (str_store_string, s1, "str_coop_v50_worn"), (try_end),
    (else_try),
      (eq, ":what", FIEF), (str_store_party_name, s1, ":id"),
      (try_begin), (is_between, ":id", towns_begin, towns_end), (str_store_string, s1, "str_coop_v55_town"),
      (else_try), (is_between, ":id", castles_begin, castles_end), (str_store_string, s1, "str_coop_v55_castle"),
      (else_try), (str_store_string, s1, "str_coop_v55_village"), (try_end),
    (else_try),
      (str_store_troop_name, s1, ":id"), (str_store_string, s1, "@{s1} x{reg1}"),
    (try_end),
    (try_begin),
      (lt, ":list", 2),
      (store_add, ":offers", ":list", 2),
      (store_add, ":s", _CNT, ":offers"), (troop_get_slot, ":n", T, ":s"),
      (try_for_range, ":o", 0, ":n"),
        (store_mul, ":at", ":offers", 1500), (val_add, ":at", _ROWS), (store_mul, ":r", ":o", 5), (val_add, ":at", ":r"),
        (troop_slot_eq, T, ":at", ":what"),
        (store_add, ":s", ":at", 1), (troop_slot_eq, T, ":s", ":key"),
        (val_add, ":s", 1), (troop_slot_eq, T, ":s", ":id"),
        (assign, ":colour", 0xFFE7B054),
      (try_end),
    (try_end),
    (assign, reg0, ":colour"),
  ]),

  # A click on a row. INPUT: overlay
  ("coop_client_table_click", [
    (store_script_param_1, ":overlay"),
    (store_add, ":s", _MAP, ":overlay"), (troop_get_slot, ":code", T, ":s"),
    (try_begin),
      (gt, ":code", 0), (val_sub, ":code", 1),
      (store_div, ":list", ":code", 1000), (store_mod, ":row", ":code", 1000),
      (store_mul, ":at", ":list", 1500), (val_add, ":at", _ROWS), (store_mul, ":r", ":row", 5), (val_add, ":at", ":r"),
      (troop_get_slot, ":what", T, ":at"),
      (store_add, ":s", ":at", 1), (troop_get_slot, ":key", T, ":s"),
      (val_add, ":s", 1), (troop_get_slot, ":id", T, ":s"),
      (assign, ":amount", 1),
      (try_begin), (this_or_next|key_is_down, key_left_shift), (key_is_down, key_right_shift), (assign, ":amount", 9999),
      (else_try), (this_or_next|key_is_down, key_left_control), (key_is_down, key_right_control), (assign, ":amount", 5), (try_end),
      (store_mod, ":side", ":list", 2), (store_div, ":less", ":list", 2),
      (call_script, "script_coop_client_table_send", 1, ":side", ":what", ":key", ":id", ":less", ":amount"),
    (try_end),
  ]),
]

# ---------- window ----------
def _at(var, x, y):
  return [(position_set_x, pos1, x), (position_set_y, pos1, y), (overlay_set_position, var, pos1)]


def _size(var, x, y):
  return [(position_set_x, pos1, x), (position_set_y, pos1, y), (overlay_set_size, var, pos1)]


def _box(x, y, w, h, colour=0x1A1611, alpha=0xD8):
  return [(create_mesh_overlay, ":box", "mesh_white_plane"), (overlay_set_color, ":box", colour), (overlay_set_alpha, ":box", alpha)
          ] + _size(":box", w * 50, h * 50) + _at(":box", x, y)


def _text(text, x, y, size=900, colour=0xFFE8DCC0, flags=tf_with_outline):
  return [(create_text_overlay, ":t", text, flags), (overlay_set_color, ":t", colour)] + _size(":t", size, size) + _at(":t", x, y)


def _button(var, text, x, y):
  return [(create_game_button_overlay, var, text)] + _at(var, x, y)


def _small(var, text, x, y, colour=0xFFFFDA91, size=950):
  return [(create_button_overlay, var, text, tf_with_outline), (overlay_set_color, var, colour), (overlay_set_hilight_color, var, 0xFFFFFFFF)
          ] + _size(var, size, size) + _at(var, x, y)


LONG, SHORT = 17, 8


def _list(which, x, y, rows, first):
  """Lines of a list that can be clicked."""
  return [
    (try_for_range, ":k", 0, rows),
      (store_add, ":want", ":k", first),
      (call_script, "script_coop_client_table_find", which, ":want"), (assign, ":row", reg0),
      (ge, ":row", 0),
      (call_script, "script_coop_client_table_line", which, ":row"), (assign, ":colour", reg0),
      (create_button_overlay, ":line", s1, tf_with_outline),
      (overlay_set_color, ":line", ":colour"), (overlay_set_hilight_color, ":line", 0xFFFFFFFF),
  ] + _size(":line", 850, 850) + [
      (store_mul, ":ly", ":k", -26), (val_add, ":ly", y),
      (position_set_x, pos1, x), (position_set_y, pos1, ":ly"), (overlay_set_position, ":line", pos1),
      (store_add, ":s", _MAP, ":line"), (store_mul, ":code", which, 1000), (val_add, ":code", ":row"), (val_add, ":code", 1),
      (troop_set_slot, T, ":s", ":code"),
    (try_end),
  ]


_LEAVE = [(assign, "$g_coop_tb_kind", 0), (assign, "$g_coop_tb_dirty", 0), (close_item_details), (presentation_set_duration, 0)]
_REDRAW = [(close_item_details), (assign, "$g_coop_tb_dirty", 0), (start_presentation, "prsnt_coop_table")]

coop_table_presentations = [
  ("coop_table", prsntf_manual_end_only, 0, [
    (ti_on_presentation_load, [
      (set_fixed_point_multiplier, 1000),
      (presentation_set_duration, 999999),
      (assign, "$g_coop_tb_dirty", 0),
      (try_for_range, ":s", _MAP, _MAP + 600), (troop_set_slot, T, ":s", 0), (try_end),
  ] + [(assign, "$g_coop_tb_" + n, -1) for n in ("yes", "no", "all", "g0", "g1", "g2", "g3")]
    + _box(10, 20, 980, 710, 0x0E0B08, 0xE8) + _box(20, 90, 310, 560) + _box(670, 90, 310, 560) + _box(340, 380, 320, 270) + _box(340, 90, 320, 280) + [
      (str_store_troop_name, s53, "trp_temp_troop"),
      (try_begin), (eq, "$g_coop_tb_kind", TRADE), (str_store_string, s50, "str_coop_tb_title_trade"),
        (str_store_string, s51, "str_coop_tb_yours"), (str_store_string, s52, "str_coop_tb_his"),
        (str_store_string, s54, "str_coop_tb_you_give"), (str_store_string, s55, "str_coop_tb_you_get"),
      (else_try), (eq, "$g_coop_tb_kind", SPOILS), (str_store_string, s50, "str_coop_tb_title_spoils"),
        (str_store_string, s51, "str_coop_tb_room_title"), (str_store_string, s52, "str_coop_tb_field"),
        (str_clear, s54), (str_store_string, s55, "str_coop_tb_you_take"),
      (else_try), (eq, "$g_coop_tb_kind", LORD), (str_store_string, s50, "str_coop_tb_title_lord"),
        (str_store_string, s51, "str_coop_tb_yours"), (str_clear, s52),
        (str_store_string, s54, "str_coop_tb_you_give"), (str_clear, s55),
      (else_try), (str_store_string, s50, "str_coop_tb_title_dungeon"),
        (str_store_string, s51, "str_coop_tb_yours"), (str_store_string, s52, "str_coop_tb_dungeon"),
        (str_store_string, s54, "str_coop_tb_you_give"), (str_store_string, s55, "str_coop_tb_you_take"),
      (try_end),
  ] + _text(s50, 500, 690, 1300, 0xFFFFDA91, tf_with_outline | tf_center_justify)
    + _text(s51, 30, 625, 1000, 0xFFFFDA91) + _text(s52, 680, 625, 1000, 0xFFFFDA91)
    + _text(s54, 350, 625, 1000, 0xFFFFDA91) + _text(s55, 350, 345, 1000, 0xFFFFDA91) + [
      (assign, ":c0", 0xFFB8A98A), (assign, ":c1", 0xFFB8A98A), (assign, ":c2", 0xFFB8A98A),
      (try_begin), (eq, "$g_coop_tb_tab", GOODS), (assign, ":c0", 0xFFFFE680),
      (else_try), (eq, "$g_coop_tb_tab", MEN), (assign, ":c1", 0xFFFFE680), (else_try), (eq, "$g_coop_tb_tab", CAPTIVES), (assign, ":c2", 0xFFFFE680), (try_end),
      (assign, "$g_coop_tb_t0", -1), (assign, "$g_coop_tb_t1", -1), (assign, "$g_coop_tb_t3", -1),
      (assign, ":x0", 380), (assign, ":x1", 470), (assign, ":x2", 570),
      (try_begin), # v55: a trade has a fourth page
        (eq, "$g_coop_tb_kind", TRADE), (assign, ":x0", 250), (assign, ":x1", 370), (assign, ":x2", 490),
        (assign, ":c3", 0xFFB8A98A), (try_begin), (eq, "$g_coop_tb_tab", FIEF), (assign, ":c3", 0xFFFFE680), (try_end),
  ] + _small("$g_coop_tb_t3", "str_coop_v55_lands", 610, 662, ":c3") + [
      (try_end),
      (try_begin), (lt, "$g_coop_tb_kind", LORD),
  ] + _small("$g_coop_tb_t0", "str_coop_tb_goods", ":x0", 662, ":c0") + [
      (try_end),
      (try_begin), (neq, "$g_coop_tb_kind", DUNGEON),
  ] + _small("$g_coop_tb_t1", "str_coop_tb_soldiers", ":x1", 662, ":c1") + [
      (try_end),
  ] + _small("$g_coop_tb_t2", "str_coop_tb_captives", ":x2", 662, ":c2")
    + _list(0, 30, 595, LONG, "$g_coop_tb_left") + _list(1, 680, 595, LONG, "$g_coop_tb_right")
    + _list(2, 350, 595, SHORT, 0) + _list(3, 350, 317, SHORT, 0)
    + _small("$g_coop_tb_l0", "@<<", 30, 98) + _small("$g_coop_tb_l1", "@>>", 290, 98)
    + _small("$g_coop_tb_r0", "@<<", 680, 98) + _small("$g_coop_tb_r1", "@>>", 940, 98) + [
      (assign, reg1, "$g_coop_tb_bag"), (assign, reg2, "$g_coop_tb_men"), (assign, reg3, "$g_coop_tb_cells"), (assign, reg4, "$g_coop_tb_purse"),
      (try_begin), (eq, "$g_coop_tb_tab", FIEF),
  ] + _text("str_coop_v55_lands_why", 500, 68, 750, 0xFFFFDA91, tf_with_outline | tf_center_justify) + [
      (else_try),
  ] + _text("str_coop_tb_free", 500, 68, 800, 0xFFCFC4AC, tf_with_outline | tf_center_justify) + [
      (try_end),
      (try_begin),
        (eq, "$g_coop_tb_kind", TRADE),
        (assign, reg1, "$g_coop_tb_gold"), (assign, reg2, "$g_coop_tb_his_gold"),
  ] + _text("str_coop_tb_gold_mine", 350, 388, 900, 0xFFFFE680) + _text("str_coop_tb_gold_his", 350, 98, 900, 0xFFFFE680)
    + _small("$g_coop_tb_g0", "@-1000", 480, 388, 0xFFFFDA91, 800) + _small("$g_coop_tb_g1", "@-100", 530, 388, 0xFFFFDA91, 800)
    + _small("$g_coop_tb_g2", "@+100", 572, 388, 0xFFFFDA91, 800) + _small("$g_coop_tb_g3", "@+1000", 615, 388, 0xFFFFDA91, 800) + [
        (try_begin), (eq, "$g_coop_tb_his_ok", 1),
  ] + _text("str_coop_tb_he_agrees", 825, 660, 900, 0xFF9BE08A, tf_with_outline | tf_center_justify) + [
        (else_try), (eq, "$g_coop_tb_ok", 1),
  ] + _text("str_coop_tb_wait", 825, 660, 900, 0xFFFFE680, tf_with_outline | tf_center_justify) + [
        (try_end),
      (try_end),
  ] + _button("$g_coop_tb_yes", "str_coop_tb_agree", 400, 28) + _button("$g_coop_tb_no", "str_coop_tb_close", 600, 28) + [
    ]),
    (ti_on_presentation_event_state_change, [
      (store_trigger_param_1, ":object"),
      (try_begin),
        (eq, ":object", "$g_coop_tb_yes"),
        (eq, "$g_coop_tb_ok", 0),
        (call_script, "script_coop_client_table_send", 3, 0, 0, 0, 0, 0, 0),
      (else_try),
        (eq, ":object", "$g_coop_tb_no"),
        (call_script, "script_coop_client_table_send", 0, 0, 0, 0, 0, 0, 0),
  ] + _LEAVE + [i for name, less, amount in (("g0", 1, 1000), ("g1", 1, 100), ("g2", 0, 100), ("g3", 0, 1000)) for i in (
      (else_try), (eq, ":object", "$g_coop_tb_" + name),
        (call_script, "script_coop_client_table_send", 2, 0, 0, 0, 0, less, amount))] + [
      (else_try),
        (assign, ":tab", -1),
        (try_begin), (eq, ":object", "$g_coop_tb_t0"), (assign, ":tab", GOODS),
        (else_try), (eq, ":object", "$g_coop_tb_t1"), (assign, ":tab", MEN),
        (else_try), (eq, ":object", "$g_coop_tb_t2"), (assign, ":tab", CAPTIVES),
        (else_try), (eq, ":object", "$g_coop_tb_t3"), (assign, ":tab", FIEF), (try_end),
        (ge, ":tab", 0),
        (assign, "$g_coop_tb_tab", ":tab"), (assign, "$g_coop_tb_left", 0), (assign, "$g_coop_tb_right", 0),
  ] + _REDRAW + [i for name, var, step, which in (("l0", "left", -LONG, 0), ("l1", "left", LONG, 0), ("r0", "right", -LONG, 1), ("r1", "right", LONG, 1))
                 for i in [(else_try), (eq, ":object", "$g_coop_tb_" + name),
        (store_add, ":first", "$g_coop_tb_" + var, step), (val_max, ":first", 0),
        (call_script, "script_coop_client_table_find", which, ":first"), (ge, reg0, 0),
        (assign, "$g_coop_tb_" + var, ":first")] + _REDRAW] + [
      (else_try),
        (call_script, "script_coop_client_table_click", ":object"),
      (try_end),
    ]),
    (ti_on_presentation_mouse_enter_leave, [
      (store_trigger_param_1, ":object"), (store_trigger_param_2, ":left"),
      (try_begin),
        (eq, ":left", 0),
        (store_add, ":s", _MAP, ":object"), (troop_get_slot, ":code", T, ":s"), (gt, ":code", 0), (val_sub, ":code", 1),
        (store_div, ":list", ":code", 1000), (store_mod, ":row", ":code", 1000),
        (store_mul, ":at", ":list", 1500), (val_add, ":at", _ROWS), (store_mul, ":r", ":row", 5), (val_add, ":at", ":r"),
        (troop_slot_eq, T, ":at", GOODS),
        (store_add, ":s", ":at", 2), (troop_get_slot, ":item", T, ":s"),
        (val_add, ":s", 1), (troop_get_slot, ":modifier", T, ":s"),
        (position_set_x, pos1, 400), (position_set_y, pos1, 420),
        (try_begin), (eq, ":list", 0), (position_set_x, pos1, 350), (try_end),
        (show_item_details_with_modifier, ":item", ":modifier", pos1, 100),
      (else_try),
        (close_item_details),
      (try_end),
    ]),
    (ti_on_presentation_run, [
      (try_begin),
        (eq, "$g_coop_tb_kind", 0), # the server closed the table
  ] + _LEAVE + [
      (else_try),
        (key_clicked, key_escape),
        (call_script, "script_coop_client_table_send", 0, 0, 0, 0, 0, 0, 0),
  ] + _LEAVE + [
      (else_try),
        (eq, "$g_coop_tb_dirty", 1),
  ] + _REDRAW + [
      (try_end),
    ]),
  ]),
]

coop_table_strings = [
  ("coop_tb_title_trade", "Trade with {s53}"),
  ("coop_tb_title_spoils", "The battlefield"),
  ("coop_tb_title_lord", "Soldiers for {s53}"),
  ("coop_tb_title_dungeon", "The dungeon of {s53}"),
  ("coop_tb_yours", "Yours"),
  ("coop_tb_his", "{s53}"),
  ("coop_tb_field", "Left on the field"),
  ("coop_tb_dungeon", "In the dungeon"),
  ("coop_tb_room_title", "Pick what you want on the right"),
  ("coop_tb_you_give", "You give"),
  ("coop_tb_you_get", "You receive"),
  ("coop_tb_you_take", "You take"),
  ("coop_tb_goods", "Goods"),
  ("coop_tb_soldiers", "Soldiers"),
  ("coop_tb_captives", "Prisoners"),
  ("coop_tb_free", "Free places: bags {reg1}, soldiers {reg2}, prisoners {reg3}. Your purse: {reg4} denars. Shift: all, Ctrl: five."),
  ("coop_tb_gold_mine", "Your denars: {reg1}"),
  ("coop_tb_gold_his", "His denars: {reg2}"),
  ("coop_tb_agree", "Agree"),
  ("coop_tb_close", "Close"),
  ("coop_tb_he_agrees", "The other side agrees"),
  ("coop_tb_wait", "Waiting for the other side"),
  ("coop_tb_broken", "The trade was broken off. Nothing changed hands."),
  ("coop_tb_left", "The trade was closed. Nothing changed hands."),
  ("coop_tb_changed", "Something in the offer is no longer there. Look at it again."),
  ("coop_tb_room", "There is not enough room or money on one side. Nothing changed hands."),
  ("coop_tb_saving", "The campaign is saving. Try again in a moment."),
  ("coop_tb_done", "The trade is done."),
  ("coop_tb_none", "Nothing was taken. Look at your free places."),
  ("coop_tb_taken", "Taken: {reg1}."),
  ("coop_tb_handed", "It is done."),
]

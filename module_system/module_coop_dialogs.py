# -*- coding: utf-8 -*-
# Warband Co-op Campaign — Native diyalog koprusu (protokol v14)
#
# Multiplayer gorevlerinde (ortak 3B sahne) Warband'in diyalog sistemi yoktur. Bu dosya
# derleme sirasinda module_dialogs.py'deki BUTUN Native konusmalari kampanya sunucusunda
# calisan betiklere cevirir:
#   * Her diyalog satiri i icin:  script_coop_dc_i (sartlar), script_coop_dk_i (sonuclar),
#     str_coop_dt_i (metin; {playername} ve {sir/madam} gibi cinsiyet kaliplari donusturulur).
#   * Her durum (state) icin:     script_coop_dn_S (NPC satirini sec), script_coop_do_S (oyuncu secenekleri).
#   * trp_player  -> "$g_coop_dlg_pt" (konusan oyuncunun kendi askeri)
#     p_main_party -> "$g_coop_dlg_pp" (konusan oyuncunun partisi)
#     Diyaloglarin cagirdigi ve oyuncuya dokunan Native betikler "coop_dx_<ad>" kopyalari olarak
#     ayni donusumle eklenir (ozgun betikler degismez, dunya mantigi aynen kalir).
#   * Sahne/harita/ekran islemleri (finish_mission, encounter_attack, change_screen_* ...)
#     multiplayer'da calismaz: bu islemleri iceren oyuncu secenekleri sunulmaz, digerleri
#     oyuncuya kisa bir bilgi mesajina cevrilir.
#
# Python 2.7 (Module System) ve Python 3 ile uyumlu yazildi.

import re

from header_common import *
from header_operations import *
from header_dialogs import *
from module_constants import *
from module_coop_constants import *

try:
  _basestr = basestring
except NameError:
  _basestr = str
try:
  _ints = (int, long)   # Python 2 / Windows: neg|islem gibi buyuk sayilar "long" olur
except NameError:
  _ints = (int,)

_OPMASK = 0x0fffffff
_FLAGS  = 0xf0000000

# ---------------------------------------------------------------------------
# Sabitler
# ---------------------------------------------------------------------------
COOP_DLG_MAX_OPTS = 20

# Oyuncuya ozel Native globalleri: her oyuncu icin askerinin slotlarinda ayri tutulur.
COOP_DLG_PLAYER_GLOBALS = [
  "$players_kingdom", "$player_honor", "$player_right_to_rule", "$player_has_homage",
  "$g_player_minister", "$g_player_court", "$g_player_banner_granted", "$g_player_bride",
  "$players_oath_renounced_against_kingdom", "$players_oath_renounced_begin_time",
  "$players_oath_renounced_given_center", "$players_oath_renounced_terms_state",
  "$player_marshal_ai_state", "$player_marshal_ai_object", "$g_player_surrenders",
  "$merchant_quest_last_offerer", "$merchant_offered_quest", "$g_total_quests_completed",
  "$g_minister_notification_quest", "$number_of_report_to_army_quest_notes",
]
# Konusma baglami: her adimdan once konusan oyuncununkiyle degistirilir, sonra sunucununki geri yuklenir.
COOP_DLG_CTX_GLOBALS = ["$talk_context", "$current_town", "$g_encountered_party", "$g_encountered_party_type", "$g_encountered_party_faction", "$g_encountered_party_relation"]

# Diyalog disinda yazilsa bile oyuncu basina saklanmasi gereken konusma degiskenleri
_SCRATCH_PREFIXES = ("$g_talk_", "$temp", "$g_comment", "$lord_comment", "$g_time_since_last_talk",
                     "$g_romantic_comment", "$skip_lord_assumes", "$bypass_female_vassal", "$g_done_wedding")

# Islem kodlari
_EXCLUDE_OPS = set([jump_to_scene, set_jump_mission, change_screen_mission,
                    start_encounter, leave_encounter, set_party_battle_mode, finish_party_battle_mode,
                    party_join_as_prisoner, change_screen_loot, change_screen_exchange_members,
                    modify_visitors_at_site, set_visitor, reset_visitors,
                    set_jump_entry, start_mission_conversation, add_companion_party, change_screen_map,
                    change_screen_return])
_NOOP_OPS = set([talk_info_show, talk_info_set_relation_bar, talk_info_set_line, play_sound, agent_play_sound,
                 mission_disable_talk, mission_enable_talk, set_conversation_speaker_troop,
                 set_conversation_speaker_agent, jump_to_menu, tutorial_box, tutorial_message,
                 set_achievement_stat, unlock_achievement, rest_for_hours, set_background_mesh,
                 start_presentation, dialog_box, set_mercenary_source_party,
                 finish_mission])
_MSG_OPS = {
  change_screen_trade: "@You can trade with me from the town menu. Leave the scene and go to the marketplace.",
  change_screen_trade_prisoners: "@Sell your prisoners to a ransom broker in a tavern or to Ramun.",
  change_screen_notes: "@Open Notes from the campaign map (Q).",
}
# v41. Windows of the player's own screen: the talk ends and his client opens them.
_WINDOW_OPS = {change_screen_equip_other: coop_talk_win_gear, change_screen_view_character: coop_talk_win_sheet,
               change_screen_give_members: coop_talk_win_give}
_ENTERPRISE = (slot_center_player_enterprise, slot_center_player_enterprise_production_order,
               slot_center_player_enterprise_days_until_complete)
_QUEST_EVENT_OPS = {start_quest: 1, succeed_quest: 2, fail_quest: 3, complete_quest: 4, cancel_quest: 5,
                    conclude_quest: 6}

_NOOP = (eq, 0, 0)

class _Exclude(Exception):
  pass

def _is_op(x):
  return isinstance(x, (tuple, list)) and len(x) > 0 and isinstance(x[0], _ints) and not isinstance(x[0], bool)

def _opcode(op):
  if isinstance(op, (tuple, list)):
    return op[0] & _OPMASK
  return op & _OPMASK

def _flags(op):
  if isinstance(op, (tuple, list)):
    return op[0] & _FLAGS
  return op & _FLAGS

# ---------------------------------------------------------------------------
# Islem donusumu (dialog satirlari ve kopyalanan betikler icin ortak)
# ---------------------------------------------------------------------------
# Left out, the last argument is the player or his party. On the server that is nobody.
_IMPLICIT = {
  store_troop_gold: (2, "trp_player"), store_character_level: (2, "trp_player"), store_skill_level: (3, "trp_player"),
  store_item_kind_count: (3, "trp_player"), store_free_inventory_capacity: (2, "trp_player"),
  add_xp_to_troop: (2, "trp_player"), add_gold_as_xp: (2, "trp_player"),
  store_party_size: (2, "p_main_party"), store_party_size_wo_prisoners: (2, "p_main_party"),
  store_troop_count_companions: (3, "p_main_party"), store_troop_count_prisoners: (3, "p_main_party"),
  remove_member_from_party: (2, "p_main_party"), store_num_regular_prisoners: (2, "p_main_party"),
}

# Native opens a trade window here. The scene has none, so the goods are offered as answers. State: (kind, again, back)
_TALK_TRADE = {
  "ransom_broker_sell_prisoners_2": (coop_talk_trade_prisoners, "ransom_broker_sell_prisoners", "ransom_broker_pretalk"),
  "galeas_sell_prisoners_2": (coop_talk_trade_prisoners, "galeas_sell_prisoners", "galeas_talk"),
  "ramun_sell_prisoners_2": (coop_talk_trade_prisoners, "ramun_sell_prisoners", "ramun_pre_talk"),
  "book_trade_completed": (coop_talk_trade_books, "bookseller_buy", "book_trade_completed"),
}

def _whole(op):
  if _opcode(op) == remove_troops_from_prisoners: # it can only empty the main party: a lord paid for a captive and never got him
    return (party_remove_prisoners, "p_main_party", op[1], op[2])
  need = _IMPLICIT.get(_opcode(op))
  return tuple(op) + (need[1],) if need and len(op) == need[0] else op

def _dup_name(n):
  if n.startswith("cf_"):
    return "cf_coop_dx_" + n[3:]
  return "coop_dx_" + n

def _map_arg(a, dup_names):
  if isinstance(a, _basestr):
    if a == "trp_player":
      return "$g_coop_dlg_pt"
    if a == "p_main_party":
      return "$g_coop_dlg_pp"
    # Both Native player factions are the kingdom of the speaking player. fac_player_faction is shared by everybody.
    if a in ("fac_player_supporters_faction", "fac_player_faction"):
      return "$g_coop_cur_player_fac"
  return a

# Slot numaralari nesne turune gore tekrar kullanilir. Yalnizca ilgili
# opcode'un slot parametresini degistir, sart zincirlerini bolme.
_PERSONAL = (slot_troop_player_relation, slot_troop_last_talk_time, slot_troop_met,
             slot_troop_player_debt, slot_troop_met_previously, slot_troop_turned_down_twice)
def _personal_field(code, op):
  if code in (troop_get_slot, troop_set_slot, troop_slot_eq, troop_slot_ge, troop_slot_gt):
    idx = 3 if code == troop_get_slot else 2
    if len(op) > idx and op[idx] in _PERSONAL:
      return idx, slot_troop_coop_personal_begin + coop_max_players * _PERSONAL.index(op[idx])
  if code in (party_get_slot, party_set_slot, party_slot_eq, party_slot_ge, party_slot_gt):
    idx = 3 if code == party_get_slot else 2
    if len(op) > idx and op[idx] == slot_center_player_relation:
      return idx, slot_party_coop_personal_relation
  return None

# Outlaws that threaten a fight and close the talk without encounter_attack (state, next state).
_THREATS = frozenset([
  ("deserter_talk", "close_window"), ("deserter_paid_talk_2b", "close_window"),
  ("deserter_barter_3b", "close_window"), ("bandit_attack", "close_window"), ("bandit_barter", "close_window"),
])
_QUEST_CHECKS = {check_quest_succeeded: "succeeded", check_quest_failed: "failed",
                 check_quest_concluded: "concluded", check_quest_finished: "finished"}
_QUEST_WRITES = (quest_set_slot, add_quest_note_from_sreg, add_quest_note_from_dialog,
                 set_quest_progression, setup_quest_text, setup_quest_giver)
_QUEST_FINISH = ("end_quest", "finish_quest", "cancel_quest", "abort_quest",
                 "fail_quest", "succeed_quest", "conclude_quest")

def _business(code, op):
  """Native keeps one enterprise in a town. Here every player has his own (slot_center_coop_ent_begin + player)."""
  if code not in (party_get_slot, party_set_slot, party_slot_eq, party_slot_ge, party_slot_gt):
    return None
  idx = 3 if code == party_get_slot else 2
  if len(op) <= idx or not isinstance(op[idx], _ints) or op[idx] not in _ENTERPRISE:
    return None
  slot = op[idx]
  what = {slot_center_player_enterprise: 0, slot_center_player_enterprise_production_order: 2}.get(slot, 1) # v48: 2
  if code == party_set_slot:
    return [(call_script, "script_coop_business_set", op[1], what, op[3])]
  if code == party_get_slot:
    return [(call_script, "script_coop_business_get", op[2], what), (assign, op[1], "$g_coop_business")]
  test = {party_slot_eq: eq, party_slot_ge: ge, party_slot_gt: gt}[code]
  return [(call_script, "script_coop_business_get", op[1], what), (_flags(op) | test, "$g_coop_business", op[3])]


def _transform_block(block, dup_names, strict, msg_sreg):
  out = []
  fields = {}
  for op in block:
    if isinstance(op, _ints) and not isinstance(op, bool):
      op = (op,)
    if not isinstance(op, (tuple, list)):
      out.append(op)
      continue
    op = _whole(op)
    code = _opcode(op)
    fl = _flags(op)
    business = _business(code, op)
    if business is not None:
      out += business
      continue
    args = [_map_arg(a, dup_names) for a in op[1:]]
    # Native uses fac_player_supporters_faction as the lower limit of kingdom ranges.
    # As a range it denotes every kingdom, regardless of the actor's reserved faction ID.
    if code in (try_for_range, try_for_range_backwards, is_between) and len(op) == 4 and op[2] == kingdoms_begin and op[3] == kingdoms_end:
      args[1] = npc_kingdoms_begin
    field = _personal_field(code, op)
    if field:
      idx, base = field
      args[idx - 1] = fields.setdefault(base, ":coop_personal_%d" % base)
    if code == store_partner_quest:
      out += [(assign, args[0], -1),
              (try_for_range, ":coop_q", all_quests_begin, all_quests_end),
                (lt, args[0], 0),
                (call_script, "script_cf_coop_quest_visible_active", ":coop_q"),
                (call_script, "script_cf_coop_quest_slot_eq", ":coop_q", slot_quest_giver_troop, "$g_coop_dlg_troop"),
                (assign, args[0], ":coop_q"),
              (try_end,)]
      continue
    if code == quest_get_slot:
      out += [(call_script, "script_coop_quest_locate", args[1], args[2]),
              (quest_get_slot, args[0], args[1], "$g_coop_q_slot")]
      continue
    if code in (quest_slot_eq, quest_slot_ge):
      target = "script_cf_coop_quest_slot_eq" if code == quest_slot_eq else "script_cf_coop_quest_slot_ge"
      out.append(tuple([fl | call_script, target] + args))
      continue
    if code in _QUEST_CHECKS:
      out.append((fl | call_script, "script_cf_coop_quest_" + _QUEST_CHECKS[code], args[0]))
      continue
    if code == set_conversation_speaker_troop and args:
      out.append((assign, ":coop_speaker", args[0]))
      out.append((troop_set_slot, "$g_coop_dlg_pt", slot_troop_coop_speaker, ":coop_speaker"))
      continue
    if code == encounter_attack:
      out.append((assign, "$g_coop_dlg_want_attack", 1))
      continue
    if code == set_jump_mission and len(args) >= 1 and args[0] == "mt_wedding":
      out.append((call_script, "script_coop_server_complete_wedding", "$g_coop_dlg_pt", "$g_coop_dlg_troop"))
      continue
    if code == check_quest_active and len(args) >= 1:
      out.append((fl | call_script, "script_cf_coop_quest_visible_active", args[0]))
      continue
    if code == change_screen_loot and args[0] == "trp_household_possessions": # v41: module_coop_court.py
      out.append((call_script, "script_coop_larder_said"))
      continue
    if code == change_screen_loot and args[0] == "$g_talk_troop": # v48: the warehouse of an enterprise
      out.append((call_script, "script_coop_works_asked"))
      continue
    if code == finish_mission and strict: # v48
      out.append((call_script, "script_coop_talk_over"))
      continue
    if code in _EXCLUDE_OPS:
      if strict:
        raise _Exclude()
      out.append(_NOOP)
      continue
    if code in _NOOP_OPS:
      out.append(_NOOP)
      continue
    if code == store_num_regular_prisoners:
      # The engine reads its own main party whatever party is named (mbStatement::execute). That party is empty here,
      # so nobody could ever tell a broker or Ramun that he has prisoners.
      out += [(call_script, "script_coop_regular_prisoners", args[1]), (assign, args[0], "$g_coop_dlg_men")]
      continue
    if code in (store_num_parties_destroyed, store_num_parties_destroyed_by_player):
      # The engine knows no player here. Beaten parties are counted when a battle is settled (module_coop_life.py).
      slot = {"pt_looters": slot_party_coop_beaten_looters, "pt_troublesome_bandits": slot_party_coop_beaten_trouble}[args[1]]
      if code == store_num_parties_destroyed_by_player:
        out.append((party_get_slot, args[0], "$g_coop_dlg_pp", slot))
      else:
        out += [tuple([op[0]] + args), (party_get_slot, ":coop_beaten", "p_main_party", slot), (val_add, args[0], ":coop_beaten")]
      continue
    if code == jump_to_menu and args[0] == "mnu_captivity_rescue_lord_taken_prisoner": # v41: he stays in the cell
      out.append((call_script, "script_coop_mnu_pend", "$g_coop_dlg_pp", args[0], "$g_encountered_party"))
      continue
    if code in _WINDOW_OPS:
      out.append((assign, "$g_coop_talk_window", _WINDOW_OPS[code]))
      continue
    if code == start_map_conversation:
      out.append((call_script, "script_coop_note_talk", args[0]))
      continue
    if code == party_join:
      out.append((call_script, "script_coop_talk_party_joins", 0))
      continue
    if code in _MSG_OPS:
      out.append((str_store_string, msg_sreg, _MSG_OPS[code]))
      out.append((call_script, "script_coop_dlg_msg"))
      continue
    if code == call_script:
      tgt = args[0]
      if tgt == "script_set_up_duel_with_troop": # v41: module_coop_v41.py starts it as soon as he is free
        out.append((call_script, "script_coop_duel_agreed", args[1]))
        continue
      if tgt == "script_enter_dungeon": # v41: module_coop_v41.py, the prison opens in the menu of the town
        out.append((call_script, "script_coop_dungeon_allowed", args[1]))
        continue
      if tgt == "script_activate_tavern_attackers": # v41: the fugitive in the village
        out.append((call_script, "script_coop_manhunt_called"))
        continue
      if tgt in ("script_setup_talk_info", "script_setup_talk_info_companions"): # v48: the bar beside the speaker
        out.append((call_script, "script_coop_talk_bar", int(tgt.endswith("companions"))))
        continue
      if tgt == "script_deactivate_tavern_attackers":
        out.append((party_set_slot, "$g_coop_dlg_pp", slot_party_coop_brawl, 0))
        continue
      if tgt == "script_activate_town_guard":
        out.append((call_script, "script_coop_break_called"))
        continue
      # Native dugun cagrisi fazladan trp_player geciriyor. Betik sadece farki okur.
      if tgt == "script_change_player_right_to_rule" and len(args) == 3 and args[1] == "$g_coop_dlg_pt":
        args = [tgt, args[2]]
      if tgt == "script_courtship_event_bride_marry_groom":
        out.append((call_script, "script_cf_coop_can_marry", args[1], args[2]))
      if tgt == "script_start_quest":
        out.append((neg|call_script, "script_cf_coop_quest_visible_active", args[1]))
      elif tgt in ("script_" + name for name in _QUEST_FINISH):
        out.append((call_script, "script_cf_coop_quest_visible_active", args[1]))
      if isinstance(tgt, _basestr) and tgt.startswith("script_") and tgt[7:] in dup_names:
        args[0] = "script_" + _dup_name(tgt[7:])
      out.append(tuple([op[0]] + args))
      continue
    if code == store_conversation_troop:
      out.append((assign, args[0], "$g_coop_dlg_troop"))
      continue
    if code == store_conversation_agent or code == get_player_agent_no:
      out.append((assign, args[0], -1))
      continue
    if code == store_repeat_object:
      out.append((assign, args[0], "$g_coop_dlg_rep"))
      continue
    if code == store_encountered_party:
      out.append((assign, args[0], "$g_coop_dlg_party"))
      continue
    if code == encountered_party_is_attacker:
      # Recorded when the encounter was locked (coop_encounter_attacker).
      out.append((fl | party_slot_eq, "$g_coop_dlg_party", slot_party_coop_attacker, "$g_coop_dlg_pp"))
      continue
    if code in (party_can_join, party_can_join_as_prisoner):
      # Everybody of the party in front of him has to find room.
      out += [(call_script, "script_coop_talk_party_room", int(code == party_can_join_as_prisoner)),
              (fl | eq, "$g_coop_talk_room", 1)]
      continue
    if code in (display_message, display_log_message):
      s = args[0]
      if isinstance(s, _basestr):
        out.append((str_store_string, msg_sreg, s))
      else:
        out.append((str_store_string_reg, msg_sreg, s))
      out.append((call_script, "script_coop_dlg_msg"))
      continue
    if code == party_ignore_player:
      out.append((call_script, "script_coop_ignore_player", args[0], "$g_coop_dlg_pp", args[1]))
      continue
    if code == party_get_free_companions_capacity and args[1] == "$g_coop_dlg_pp":
      out += [(call_script, "script_coop_free_room", args[1]), (assign, args[0], "$g_coop_free_room")]
      continue
    if code == add_xp_as_reward:
      out.append((call_script, "script_coop_give_xp", "$g_coop_dlg_pt", args[0]))
      continue
    if code == main_party_has_troop:
      out.append((party_count_members_of_type, ":coop_tmp", "$g_coop_dlg_pp", args[0]))
      out.append((fl | gt, ":coop_tmp", 0))
      continue
    if code == player_has_item:
      out.append((store_item_kind_count, ":coop_tmp", args[0], "$g_coop_dlg_pt"))
      out.append((fl | gt, ":coop_tmp", 0))
      continue
    if code == troop_join:
      out.append((party_add_members, "$g_coop_dlg_pp", args[0], 1))
      continue
    if code == troop_join_as_prisoner:
      out.append((party_add_prisoners, "$g_coop_dlg_pp", args[0], 1))
      continue
    if code in (hero_can_join, troops_can_join):
      need = 1
      if code == troops_can_join and len(args) > 0:
        need = args[0]
      out += [(call_script, "script_coop_free_room", "$g_coop_dlg_pp"), (assign, ":coop_tmp", "$g_coop_free_room")]
      out.append((fl | ge, ":coop_tmp", need))
      continue
    if code in (hero_can_join_as_prisoner, troops_can_join_as_prisoner):
      out.append((fl | eq, 0, 0))
      continue
    if code == quest_set_slot:
      if args[1] == slot_quest_coop_owner:
        out.append(_NOOP)  # script_cf_coop_quest_op sahibi kendisi yazar
        continue
      out += [(call_script, "script_coop_quest_locate", args[0], args[1]),
              (quest_set_slot, args[0], "$g_coop_q_slot", args[2])]
      continue
    if code == setup_quest_text:
      out += [(call_script, "script_coop_quest_setup", args[0]), tuple([op[0]] + args)]
      continue
    if code == add_quest_note_from_sreg:
      store = str_store_string if isinstance(args[2], _basestr) and not args[2].startswith((":", "$")) else str_store_string_reg
      out += [(store, msg_sreg, args[2]), (call_script, "script_coop_quest_note", args[0], args[1])]
      continue
    if code in _QUEST_EVENT_OPS:
      out.append((call_script, "script_cf_coop_quest_op", args[0], _QUEST_EVENT_OPS[code]))
      continue
    if code in _QUEST_WRITES:
      out.append(_NOOP)  # Sunucuda Q ekrani yok, istemciye coop_server_quest_sync gonderir
      continue
    out.append(tuple([op[0]] + args))
  prefix = [(store_sub, name, "$g_coop_dlg_pt", "trp_coop_player_00") for base, name in sorted(fields.items())]
  prefix += [(val_add, name, base) for base, name in sorted(fields.items())]
  return prefix + out

# ---------------------------------------------------------------------------
# Metin donusumu
# ---------------------------------------------------------------------------
_ALT_RE = re.compile(r"\{([^{}?:]*)/([^{}?:]*)\}")

def _text_regs(texts):
  used_s = set()
  used_r = set()
  for t in texts:
    for m in re.findall(r"\{(s|reg)(\d+)", t):
      if m[0] == "s":
        used_s.add(int(m[1]))
      else:
        used_r.add(int(m[1]))
  return used_s, used_r

def _clean_text(t, name_sreg, gender_reg):
  t = t.replace("{!}", "")
  t = t.replace("{playername}", "{s%d}" % name_sreg)
  t = t.replace("{PLAYERNAME}", "{s%d}" % name_sreg)
  t = _ALT_RE.sub(lambda m: "{reg%d?%s:%s}" % (gender_reg, m.group(2), m.group(1)), t)
  t = t.strip()
  if t == "":
    t = "..."
  return t

# ---------------------------------------------------------------------------
# Yardimcilar
# ---------------------------------------------------------------------------
def _calls(block):
  r = set()
  for op in block:
    if _is_op(op) and _opcode(op) == call_script and isinstance(op[1], _basestr) and op[1].startswith("script_"):
      r.add(op[1][7:])
  return r

def _refs_player(block):
  for op in block:
    if _is_op(op):
      for a in _whole(op)[1:]:
        if isinstance(a, _basestr) and (a == "trp_player" or a == "p_main_party"):
          return True
      c = _opcode(op)
      if (_personal_field(c, op) or _business(c, op) is not None or c in _QUEST_EVENT_OPS or c in _QUEST_CHECKS or
          c in _QUEST_WRITES or c in (check_quest_active, store_partner_quest, quest_get_slot, quest_slot_eq, quest_slot_ge)):
        return True
      if c in (add_xp_as_reward, main_party_has_troop, player_has_item, troop_join, troop_join_as_prisoner,
               hero_can_join, troops_can_join, display_message, display_log_message,
               store_conversation_troop, store_repeat_object, store_encountered_party,
               party_can_join, party_can_join_as_prisoner, party_join, start_map_conversation,
               store_num_parties_destroyed, store_num_parties_destroyed_by_player):
        return True
  return False

def _globals_written(block, out):
  lhs = set(lhs_operations) | set(global_lhs_operations)
  for op in block:
    if _is_op(op) and len(op) > 1 and _opcode(op) in lhs:
      a = op[1]
      if isinstance(a, _basestr) and a.startswith("$"):
        out.add(a)

def _globals_ref(block, out):
  for op in block:
    if _is_op(op):
      for a in op[1:]:
        if isinstance(a, _basestr) and a.startswith("$"):
          out.add(a)

def _tree(keys, var, leaf):
  keys = sorted(keys)
  if not keys:
    return []
  if len(keys) <= 6:
    ops = [(try_begin,)]
    first = True
    for k in keys:
      if not first:
        ops.append((else_try,))
      first = False
      ops.append((eq, var, k))
      ops.extend(leaf(k))
    ops.append((try_end,))
    return ops
  mid = len(keys) // 2
  return ([(try_begin,), (lt, var, keys[mid])] + _tree(keys[:mid], var, leaf) +
          [(else_try,)] + _tree(keys[mid:], var, leaf) + [(try_end,)])

# ---------------------------------------------------------------------------
# Analiz
# ---------------------------------------------------------------------------
_cache = {}

def _analyze():
  if "a" in _cache:
    return _cache["a"]
  from module_dialogs import dialogs
  texts = [d[3] for d in dialogs]
  used_s, used_r = _text_regs(texts)
  name_sreg = None
  out_sreg = None
  msg_sreg = None
  for s in range(67, 39, -1):
    if s in used_s:
      continue
    if name_sreg is None:
      name_sreg = s
    elif out_sreg is None:
      out_sreg = s
    elif msg_sreg is None:
      msg_sreg = s
      break
  gender_reg = None
  for r in range(63, 39, -1):
    if r not in used_r:
      gender_reg = r
      break
  states = {}
  def sid(name):
    if name not in states:
      states[name] = len(states)
    return states[name]
  sid("start")
  sid("close_window")
  for d in dialogs:
    sid(d[1])
    sid(d[4])
  a = {
    "dialogs": dialogs,
    "states": states,
    "name_sreg": name_sreg, "out_sreg": out_sreg, "msg_sreg": msg_sreg, "gender_reg": gender_reg,
  }
  _cache["a"] = a
  return a

def coop_dialog_strings():
  a = _analyze()
  res = []
  for i, d in enumerate(a["dialogs"]):
    res.append(("coop_dt_%d" % i, _clean_text(d[3], a["name_sreg"], a["gender_reg"])))
  return res

# WSE2 1.1.5.8 ignores neg| on call_script, so a negated quest check would pass only
# when it should fail. Evaluate flagged calls first and test an explicit local.
def _explicit_call_script(entry):
  body = []
  count = 0
  for op in entry[-1]:
    # It ignores this_or_next on the line before a plain call_script in the same way.
    if _is_op(op) and _opcode(op) == call_script and (op[0] != call_script or (
        body and _is_op(body[-1]) and body[-1][0] & this_or_next)):
      result = ":coop_call_%d" % count
      count += 1
      at = len(body)
      while at > 0 and _is_op(body[at - 1]) and (body[at - 1][0] & this_or_next):
        at -= 1  # keep an or-chain contiguous
      body[at:at] = [(assign, result, 0), (try_begin), (call_script,) + tuple(op[1:]),
                     (assign, result, 1), (try_end)]
      body.append(((op[0] & this_or_next) | eq, result, 0 if op[0] & neg else 1))
    else:
      body.append(op)
  return tuple(entry[:-1]) + (body,)


def coop_dialog_scripts(all_scripts):
  a = _analyze()
  dialogs = a["dialogs"]
  states = a["states"]
  NS = a["name_sreg"]; OS = a["out_sreg"]; MS = a["msg_sreg"]; GR = a["gender_reg"]
  close_id = states["close_window"]
  start_id = states["start"]

  script_map = {}
  for s in all_scripts:
    script_map[s[0]] = s[1]

  roots = set()
  for d in dialogs:
    roots |= _calls(d[2]) | _calls(d[5])
  closure = set()
  stack = list(roots)
  while stack:
    n = stack.pop()
    if n in closure or n not in script_map or n.startswith("coop_"):
      continue
    closure.add(n)
    stack.extend(_calls(script_map[n]))
  dup = set([n for n in closure if _refs_player(script_map[n])])
  changed = True
  while changed:
    changed = False
    for n in closure:
      if n not in dup and (_calls(script_map[n]) & dup):
        dup.add(n)
        changed = True

  written_dlg = set()
  ref_dlg = set()
  for d in dialogs:
    _globals_written(d[2], written_dlg); _globals_written(d[5], written_dlg)
    _globals_ref(d[2], ref_dlg); _globals_ref(d[5], ref_dlg)
  written_other = set()
  for s in all_scripts:
    if not s[0].startswith("coop_"):
      _globals_written(s[1], written_other)
  try:
    from module_simple_triggers import simple_triggers
    for t in simple_triggers:
      _globals_written(t[1], written_other)
  except Exception:
    pass
  try:
    from module_triggers import triggers
    for t in triggers:
      _globals_written(t[3], written_other); _globals_written(t[4], written_other)
  except Exception:
    pass
  try:
    from module_game_menus import game_menus
    for m in game_menus:
      _globals_written(m[4], written_other)
      for o in m[5]:
        _globals_written(o[1], written_other); _globals_written(o[3], written_other)
  except Exception:
    pass
  scratch = set([g for g in written_dlg if g not in written_other])
  for g in ref_dlg:
    if g.startswith(_SCRATCH_PREFIXES):
      scratch.add(g)
  for g in COOP_DLG_PLAYER_GLOBALS + COOP_DLG_CTX_GLOBALS + list(coop_ctx_native_globals):
    scratch.discard(g)
  scratch = sorted(scratch)
  if len(scratch) > coop_dlg_scratch_max:
    raise Exception("COOP: diyalog kazima globali cok fazla: %d" % len(scratch))
  _cache["scratch"] = scratch  # module_coop_menus: hangi degiskenin sahibi diyalog koprusu

  out = []

  for n in sorted(dup):
    body = _transform_block(script_map[n], dup, False, MS)
    # Kontrol, Native para/XP, gunluk veya iliski degisikliklerinden once.
    if n in _QUEST_FINISH or n == "start_quest":
      guard = [(store_script_param, ":coop_target", 1)]
      if n == "start_quest":
        guard.append((neg|call_script, "script_cf_coop_quest_visible_active", ":coop_target"))
      else:
        guard.append((call_script, "script_cf_coop_quest_visible_active", ":coop_target"))
      body = guard + body
    if n == "recruit_troop_as_companion":
      # Native tek oyunculu betigi once meslegi degistirir. Katilim
      # basarisizsa sahiplik ve meslek degismemeli.
      join = (party_add_members, "$g_coop_dlg_pp", ":troop_no", 1)
      body.remove(join)
      body[1:1] = [
        (try_begin,), (is_between, ":troop_no", companions_begin, companions_end),
          (troop_get_slot, ":owner", ":troop_no", slot_troop_coop_owner_uid),
        (else_try,), (assign, ":owner", 0), (try_end,),
        (eq, ":owner", 0),
        join, (eq, reg0, 1),
        (try_begin,), (is_between, ":troop_no", companions_begin, companions_end),
          (party_get_slot, ":uid", "$g_coop_dlg_pp", slot_party_coop_owner_uid),
          (troop_set_slot, ":troop_no", slot_troop_coop_owner_uid, ":uid"),
        (try_end,),
      ]
    if n == "courtship_event_bride_marry_groom":
      body = [(store_script_param, ":coop_bride", 1), (store_script_param, ":coop_groom", 2),
              (call_script, "script_cf_coop_can_marry", ":coop_bride", ":coop_groom")] + body
    if n == "village_recruit_volunteers_recruit":
      # The elder's option can be stale. Never apply a depleted offer or a zero/negative purchase.
      body = [(try_begin,), (party_slot_ge, "$current_town", slot_center_volunteer_troop_amount, 1),
              (party_get_free_companions_capacity, ":coop_free", "$g_coop_dlg_pp"),
              (gt, ":coop_free", 0), (store_troop_gold, ":coop_gold", "$g_coop_dlg_pt"),
              (ge, ":coop_gold", 10)] + body + [(try_end,)]
    if n == "player_join_faction":
      # COOP v54: if a player king joins another faction (including NPC kings via dialog), flag realm handoff
      # so vassal players/lords/fiefs move cleanly after ctx_save_and_diff, and clear inactive leader/notes.
      body = [
        (store_script_param, ":coop_join_fac", 1),
        (try_begin,),
          (is_between, "$g_coop_cur_player_fac", coop_kingdoms_begin, coop_kingdoms_end),
          (faction_slot_eq, "$g_coop_cur_player_fac", slot_faction_state, sfs_active),
          (faction_slot_eq, "$g_coop_cur_player_fac", slot_faction_leader, "$g_coop_dlg_pt"),
          (is_between, ":coop_join_fac", kingdoms_begin, kingdoms_end),
          (neq, ":coop_join_fac", "$g_coop_cur_player_fac"),
          (assign, "$g_coop_realm_handoff_old", "$g_coop_cur_player_fac"),
          (assign, "$g_coop_realm_handoff_new", ":coop_join_fac"),
        (try_end,),
      ] + body + [
        (try_begin,),
          (is_between, "$g_coop_cur_player_fac", coop_kingdoms_begin, coop_kingdoms_end),
          (neq, ":coop_join_fac", "$g_coop_cur_player_fac"),
          (faction_set_slot, "$g_coop_cur_player_fac", slot_faction_leader, -1),
          (faction_set_note_available, "$g_coop_cur_player_fac", 0),
        (try_end,),
      ]
    out.append((_dup_name(n), body))

  for opcode, suffix in ((quest_slot_eq, "eq"), (quest_slot_ge, "ge")):
    out.append(("cf_coop_quest_slot_" + suffix, [
      (store_script_param, ":q", 1), (store_script_param, ":slot", 2), (store_script_param, ":value", 3),
      (call_script, "script_coop_quest_locate", ":q", ":slot"),
      (opcode, ":q", "$g_coop_q_slot", ":value"),
    ]))
  for opcode, suffix in sorted(_QUEST_CHECKS.items()):
    out.append(("cf_coop_quest_" + suffix, [
      (store_script_param, ":q", 1),
    ] + {
      "succeeded": [(call_script, "script_coop_quest_state", ":q", "$g_coop_dlg_pt"),
                    (eq, "$g_coop_q_state", coop_quest_succeeded)],
      "failed": [(call_script, "script_coop_quest_state", ":q", "$g_coop_dlg_pt"),
                 (eq, "$g_coop_q_state", coop_quest_failed)],
      "concluded": [(call_script, "script_coop_quest_state", ":q", "$g_coop_dlg_pt"),
                    (ge, "$g_coop_q_state", coop_quest_succeeded)],
      "finished": [(call_script, "script_coop_quest_locate", ":q", slot_quest_coop_rec_done),
                   (quest_slot_eq, ":q", "$g_coop_q_slot", 1)],
    }[suffix]))

  supported = []
  dc = {}
  dk = {}
  excluded = 0
  for i, d in enumerate(dialogs):
    try:
      cond = _transform_block(d[2], dup, True, MS)
      cons = _transform_block(d[5], dup, True, MS)
      if d[4] in _TALK_TRADE and any(_is_op(o) and _opcode(o) in (change_screen_trade, change_screen_trade_prisoners) for o in d[5]):
        cons = [_NOOP]
    except _Exclude:
      supported.append(False)
      excluded += 1
      continue
    supported.append(True)
    if cond:
      out.append(("coop_dc_%d" % i, cond))
      dc[i] = True
    if d[4] == "companion_recruit_signup_confirm" and d[0] & plyr:
      # Sunucuda odeme ve katilim tek adim. Eski secim para dusuremez.
      if cons:
        cons = [_NOOP]
    if d[1] == "companion_recruit_signup_confirm":
      cons = [_NOOP]  # ID sabit. Katilim denetimi NPC yaniti secilirken yapilir.
    # Native activates the agents at the greeting. Only the final reply commits a brawl.
    if d[1] == "drunk_fight_start":
      cons = [(try_begin,),
        (eq, "$g_talk_troop", "trp_belligerent_drunk"),
        (troop_slot_eq, "trp_belligerent_drunk", slot_troop_cur_center, "$g_encountered_party"),
        (troop_set_slot, "trp_belligerent_drunk", slot_troop_cur_center, 0),
        (store_add, ":mark", "$g_encountered_party", 1),
        (party_set_slot, "$g_coop_dlg_pp", slot_party_coop_brawl, ":mark"),
        (call_script, "script_coop_talk_over"),
        (str_store_string, MS, "str_coop_v41_manhunt"),
        (call_script, "script_coop_dlg_msg"),
      (try_end,)]
    if d[1] == "drunk_player_high_renown" and d[4] == "close_window":
      # Only the scene server has the actual agent. Do not run mission operations on the map.
      cons = [(try_begin,),
        (eq, "$g_talk_troop", "trp_belligerent_drunk"),
        (troop_slot_eq, "trp_belligerent_drunk", slot_troop_cur_center, "$g_encountered_party"),
        (assign, "$drunks_dont_pick_fights", 1),
        (troop_set_slot, "trp_belligerent_drunk", slot_troop_cur_center, 0),
        (party_set_slot, "$g_coop_dlg_pp", slot_party_coop_brawl, 0),
        (assign, "$g_coop_talk_window", coop_talk_win_dismiss_drunk),
      (try_end,)]
    if d[4] == "close_window" and any(tuple(op) == (assign, "$encountered_party_hostile", 1) for op in d[5] if isinstance(op, (tuple, list))):
      cons += [(try_begin,), (eq, "$talk_context", tc_party_encounter),
               (assign, "$g_coop_dlg_want_attack", 1), (try_end,)]
    if cons:
      out.append(("coop_dk_%d" % i, cons))
      dk[i] = True

  num_troops = 0
  num_factions = 0
  try:
    from module_troops import troops
    num_troops = len(troops)
  except Exception:
    num_troops = 1500
  try:
    from module_factions import factions
    num_factions = len(factions)
  except Exception:
    num_factions = 40

  def speaker_checks(d):
    sp = d[0]
    ops = []
    tp = sp & 0xfff
    if sp & party_tpl:
      ops += [(gt, "$g_coop_dlg_party", 0),
              (party_get_template_id, ":coop_pt", "$g_coop_dlg_party"),
              (eq, ":coop_pt", tp)]
    elif tp != anyone:
      ops += [(eq, "$g_coop_dlg_troop", tp)]
    if d[1] == "start" and d[4] in ("mercenary_tavern_talk", "mercenary_after_recruited"):
      ops += [
        (party_get_slot, ":coop_hire_troop", "$g_encountered_party", slot_center_mercenary_troop_type),
        (gt, ":coop_hire_troop", 0),
        (eq, "$g_coop_dlg_troop", ":coop_hire_troop"),
      ]
    return ops

  def repeat_loop(sp):
    r = sp & 0xf000
    if (sp & 0xfff) != anyone and not (sp & party_tpl):
      return None
    if r == repeat_for_factions:
      return (try_for_range, ":coop_r", 0, num_factions)
    if r == repeat_for_parties:
      return (try_for_parties, ":coop_r")
    if r == repeat_for_troops:
      return (try_for_range, ":coop_r", 0, num_troops)
    if r == repeat_for_100:
      return (try_for_range, ":coop_r", 0, 100)
    if r == repeat_for_1000:
      return (try_for_range, ":coop_r", 0, 1000)
    return None

  threats = [i for i, d in enumerate(dialogs) if (d[1], d[4]) in _THREATS and supported[i]]
  assert set((dialogs[i][1], dialogs[i][4]) for i in threats) == _THREATS
  npc_by_state = {}
  opt_by_state = {}
  for i, d in enumerate(dialogs):
    if not supported[i]:
      continue
    st = states[d[1]]
    if d[0] & plyr:
      opt_by_state.setdefault(st, []).append(i)
    else:
      npc_by_state.setdefault(st, []).append(i)

  for st in sorted(npc_by_state):
    body = [(assign, ":found", -1), (assign, ":nx", -1)]
    for i in npc_by_state[st]:
      d = dialogs[i]
      nx = states[d[4]]
      inner = speaker_checks(d)
      if i in dc:
        inner.append((call_script, "script_coop_dc_%d" % i))
      inner += [(assign, ":found", i), (assign, ":nx", nx)]
      if d[1] == "companion_recruit_signup_confirm":
        inner.append((call_script, "script_cf_coop_recruit_present_companion"))
      elif i in dk:
        inner.append((call_script, "script_coop_dk_%d" % i))
      if i in threats:
        inner += [(try_begin,), (eq, "$talk_context", tc_party_encounter),
                  (assign, "$g_coop_dlg_want_attack", 1), (try_end,)]
      # Native jumps over these at once ("Warning: This line should never be displayed.").
      filler = d[0] & auto_proceed and d[3].replace("{!}", "").strip().startswith((".", "Warning"))
      if not filler:
        inner += [(call_script, "script_coop_dlg_prep")]
        # Keep Native's state changes and choice order. Send the story reference instead
        # of three already formatted paragraphs (often longer than the text buffer).
        if d[1] in ("companion_recruit_backstory_a", "companion_recruit_backstory_b", "companion_recruit_backstory_c"):
          inner += [(assign, reg60, "$g_encountered_party"),
                    (try_begin,), (neg|is_between, reg60, centers_begin, centers_end),
                      (assign, reg60, "$current_town"), (try_end,),
                    (val_max, reg60, 0),
                    (str_store_string, OS, "@WTstory%s:{reg60}" % d[1][-1])]
        else:
          inner += [(str_store_string, OS, "str_coop_dt_%d" % i)]
        inner += [(call_script, "script_coop_dlg_push_line")]
      loop = repeat_loop(d[0])
      if loop is not None:
        body += [(try_begin,), (eq, ":found", -1),
                 loop, (eq, ":found", -1), (assign, "$g_coop_dlg_rep", ":coop_r"),
                 (try_begin,)] + inner + [(try_end,), (try_end,), (try_end,)]
      else:
        body += [(try_begin,), (eq, ":found", -1)] + inner + [(try_end,)]
    body += [(assign, reg0, ":found"), (assign, reg1, ":nx")]
    out.append(("coop_dn_%d" % st, body))

  for st in sorted(opt_by_state):
    body = []
    for i in opt_by_state[st]:
      d = dialogs[i]
      nx = states[d[4]]
      inner = [(eq, "$g_coop_dlg_more", 0)] + speaker_checks(d)
      if i in dc:
        inner.append((call_script, "script_coop_dc_%d" % i))
      inner += [(call_script, "script_coop_dlg_prep"),
                (str_store_string, OS, "str_coop_dt_%d" % i),
                (call_script, "script_coop_dlg_add_opt", i, nx)]
      loop = repeat_loop(d[0])
      if loop is not None:
        body += [(assign, "$g_coop_dlg_rep", -1), (try_begin,), loop, (assign, "$g_coop_dlg_rep", ":coop_r"),
                 (try_begin,)] + inner + [(try_end,), (try_end,), (try_end,), (assign, "$g_coop_dlg_rep", -1)]
      else:
        body += [(assign, "$g_coop_dlg_rep", -1), (try_begin,)] + inner + [(try_end,)]
    out.append(("coop_do_%d" % st, body))

  out.append(("coop_dlg_dn_disp", [
    (store_script_param, ":st", 1),
    (assign, reg0, -1), (assign, reg1, -1),
  ] + _tree(list(npc_by_state.keys()), ":st", lambda k: [(call_script, "script_coop_dn_%d" % k)])))
  out.append(("coop_dlg_do_disp", [
    (store_script_param, ":st", 1),
    (try_begin,), (eq, ":st", states["merchant_talk"]), (call_script, "script_coop_caravan_offer", states["close_window"]), (try_end,), # v59
  ] + _tree(list(opt_by_state.keys()), ":st", lambda k: [(call_script, "script_coop_do_%d" % k)])
    + [row for name in sorted(_TALK_TRADE) for row in (
      (try_begin,),
        (eq, ":st", states[name]),
        (call_script, "script_coop_talk_trade_options", _TALK_TRADE[name][0], states[_TALK_TRADE[name][1]], states[_TALK_TRADE[name][2]]),
      (try_end,))]))
  out.append(("coop_dlg_dk_disp", [
    (store_script_param, ":e", 1),
  ] + _tree(list(dk.keys()), ":e", lambda k: [(call_script, "script_coop_dk_%d" % k)]) + [
    (try_begin,),
      (ge, ":e", coop_talk_trade_base),
      (store_sub, ":pick", ":e", coop_talk_trade_base),
      (call_script, "script_coop_talk_trade_pick", ":pick"),
    (try_end,),
    (try_begin,),
      (eq, "$talk_context", tc_party_encounter),
      (eq, ":e", next(i for i, d in enumerate(dialogs) if d[1] == "party_encounter_lord_hostile_attacker_2" and d[3] == "We will fight you to the end!")),
      (assign, "$g_coop_dlg_want_attack", 1),
    (try_end,),
  ] + [row for i in threats if dialogs[i][0] & plyr for row in (
    (try_begin,),
      (eq, ":e", i),
      (eq, "$talk_context", tc_party_encounter),
      (assign, "$g_coop_dlg_want_attack", 1),
    (try_end,))] + [
  ]))
  out.append(("cf_coop_dlg_state_has_npc", [
    (store_script_param, ":st", 1),
    (assign, ":ok", 0),
  ] + _tree(list(npc_by_state.keys()), ":st", lambda k: [(assign, ":ok", 1)]) + [
    (eq, ":ok", 1),
  ]))

  player_globals = [(k, g) for k, g in enumerate(COOP_DLG_PLAYER_GLOBALS) if g not in coop_ctx_native_globals]
  saved_globals = COOP_DLG_CTX_GLOBALS + [g for _, g in player_globals] + [
    "$g_coop_dlg_pt", "$g_coop_dlg_pp", "$g_coop_dlg_troop", "$g_coop_dlg_party",
    "$g_coop_dlg_rep", "$g_coop_dlg_want_attack",
  ]
  ctx_enter = [
    (store_script_param, ":pt", 1),
    (store_script_param, ":fresh", 2),
    (try_begin,),
      (gt, ":pt", 0),
      (eq, "$g_coop_ctx_lock_owner", ":pt"),
      (eq, "$g_coop_dlg_ctx_owner", 0),
  ] + [(troop_set_slot, ":pt", slot_troop_coop_dlg_srv_begin + k, g) for k, g in enumerate(saved_globals)] + [
    (assign, "$g_coop_dlg_ctx_owner", ":pt"),
    (assign, "$g_coop_dlg_pt", ":pt"),
    (troop_get_slot, "$g_coop_dlg_pp", ":pt", slot_troop_coop_dlg_pparty),
    (troop_get_slot, "$g_coop_dlg_troop", ":pt", slot_troop_coop_dlg_troop),
    (troop_get_slot, "$g_coop_dlg_party", ":pt", slot_troop_coop_dlg_tparty),
    (troop_set_slot, ":pt", slot_troop_coop_speaker, "$g_coop_dlg_troop"),
    (assign, "$g_coop_dlg_rep", -1),
    (assign, "$g_coop_dlg_want_attack", 0),
    (troop_get_slot, "$talk_context", ":pt", slot_troop_coop_dlg_ctx),
    (troop_get_slot, "$current_town", ":pt", slot_troop_coop_dlg_center),
    (assign, "$g_encountered_party", "$g_coop_dlg_party"),
  ]
  assert len(COOP_DLG_PLAYER_GLOBALS) <= slot_troop_coop_dlg_srv_begin - slot_troop_coop_dlg_pg_begin
  assert len(saved_globals) <= slot_troop_coop_dlg_scratch_begin - slot_troop_coop_dlg_srv_begin
  assert len(scratch) <= slot_troop_coop_book_progress_begin - slot_troop_coop_dlg_scratch_begin
  for k, g in player_globals:
    ctx_enter.append((troop_get_slot, g, ":pt", slot_troop_coop_dlg_pg_begin + k))
  ctx_enter += [(troop_set_slot, ":pt", slot_troop_coop_dlg_scratch_saved_begin + k, g) for k, g in enumerate(scratch)]
  ctx_enter += [(try_begin,), (eq, ":fresh", 0)]
  ctx_enter += [(troop_get_slot, g, ":pt", slot_troop_coop_dlg_scratch_begin + k) for k, g in enumerate(scratch)]
  ctx_enter += [(else_try,), (party_set_slot, "$g_coop_dlg_pp", slot_party_coop_sale_troop, 0)] + [(assign, g, 0) for g in scratch] + [(try_end,)]
  # These Native counters indicate a learned poem. Keep their old scratch indices
  # for save compatibility, but restore the durable per-character mask on every dialogue.
  poems = ["$%s_poem_recitations" % kind for kind in ("allegoric", "mystic", "tragic", "heroic", "comic")]
  ctx_enter += [(troop_get_slot, ":poems", ":pt", slot_troop_coop_poems_mask)]
  for i, g in enumerate(poems):
    # A legacy save may still contain the most recent dialogue's learning.
    ctx_enter += [(try_begin,), (troop_slot_ge, ":pt", slot_troop_coop_dlg_scratch_begin + scratch.index(g), 1),
                  (val_or, ":poems", 1 << i), (try_end,),
                  (store_and, g, ":poems", 1 << i), (val_min, g, 1)]
  ctx_enter += [(troop_set_slot, ":pt", slot_troop_coop_poems_mask, ":poems")]
  ctx_enter.append((call_script, "script_coop_mnu_glob_in", "$g_coop_dlg_pp"))
  ctx_enter += [(troop_get_slot, ":vol_center", ":pt", slot_troop_coop_dlg_center),
                (call_script, "script_coop_mnu_volunteers", "$g_coop_dlg_pp", 0, ":vol_center")]
  ctx_enter += [
    (call_script, "script_coop_works_talk", ":pt"), # v48
    (assign, ":met", -1),
    (try_begin),
      (this_or_next|eq, "$talk_context", tc_party_encounter),
      (eq, "$talk_context", tc_town_talk),
      (assign, ":met", "$g_coop_dlg_party"),
    (else_try), # v43: hall, tavern, garden and gate. Native met the place itself. Left empty, the ladies took him for their jailer.
      (this_or_next|eq, "$talk_context", tc_court_talk), (this_or_next|eq, "$talk_context", tc_tavern_talk),
      (this_or_next|eq, "$talk_context", tc_garden), (this_or_next|eq, "$talk_context", tc_castle_gate),
      (eq, "$talk_context", tc_castle_commander),
      (is_between, "$current_town", centers_begin, centers_end),
      (assign, ":met", "$current_town"),
    (try_end,),
    (try_begin),
      (gt, ":met", 0), (party_is_active, ":met"),
      (party_get_slot, "$g_encountered_party_type", ":met", slot_party_type),
      (store_faction_of_party, "$g_encountered_party_faction", ":met"),
      (store_faction_of_party, ":fac", "$g_coop_dlg_pp"),
      (store_relation, "$g_encountered_party_relation", ":fac", "$g_encountered_party_faction"),
    (try_end,),
    (try_end,),
  ]
  out.append(("coop_dlg_ctx_enter", ctx_enter))

  ctx_leave = ([
    (store_script_param, ":pt", 1),
    (try_begin,),
      (gt, ":pt", 0),
      (eq, "$g_coop_ctx_lock_owner", ":pt"),
      (eq, "$g_coop_dlg_ctx_owner", ":pt"),
    (troop_get_slot, ":poems", ":pt", slot_troop_coop_poems_mask),
  ] + [instruction for i, g in enumerate(poems) for instruction in (
      (try_begin,), (gt, g, 0), (val_or, ":poems", 1 << i), (try_end,)
  )] + [(troop_set_slot, ":pt", slot_troop_coop_poems_mask, ":poems"),
  ] + [(troop_set_slot, ":pt", slot_troop_coop_dlg_scratch_begin + k, g) for k, g in enumerate(scratch)]
    + [(troop_set_slot, ":pt", slot_troop_coop_dlg_pg_begin + k, g) for k, g in player_globals] + [
      (call_script, "script_coop_mnu_glob_save", "$g_coop_dlg_pp"),
      (call_script, "script_coop_dlg_ctx_restore", ":pt"),
    (try_end,),
  ])
  out.append(("coop_dlg_ctx_leave", ctx_leave))

  out.append(("coop_dlg_prep", [
    (str_store_troop_name, NS, "$g_coop_dlg_pt"),
    (troop_get_type, ":g", "$g_coop_dlg_pt"),
    (val_clamp, ":g", 0, 2),
    (assign, reg(GR), ":g"),
    # Native texts that are not lines of a talk ask the engine for {playername} and {he/she}. On the server that is trp_player.
    (troop_set_name, "trp_player", NS),
    (troop_set_type, "trp_player", ":g"),
  ]))
  out.append(("coop_dlg_push_line", [
    (try_begin),
      (lua_set_top, 0),
      (lua_push_str, OS),
      (lua_call, "@coop_dlg_add_line", 1),
      (lua_set_top, 0),
    (try_end),
  ]))
  # The window shows twenty lines, the last one leads to the rest of a long list (Native scrolls).
  out.append(("coop_dlg_add_opt", [
    (store_script_param, ":e", 1),
    (store_script_param, ":nx", 2),
    (troop_get_slot, ":n", "$g_coop_dlg_pt", slot_troop_coop_dlg_nopts),
    (troop_get_slot, ":skip", "$g_coop_dlg_pt", slot_troop_coop_dlg_page), (val_mul, ":skip", COOP_DLG_MAX_OPTS - 1),
    (val_add, "$g_coop_dlg_seen", 1),
    (gt, "$g_coop_dlg_seen", ":skip"),
    (try_begin), (ge, ":n", COOP_DLG_MAX_OPTS - 1), (lt, ":nx", coop_dlg_more_state), (assign, "$g_coop_dlg_more", 1), (try_end),
    (eq, "$g_coop_dlg_more", 0),
    (store_add, ":s", slot_troop_coop_dlg_opt_e_begin, ":n"),
    (troop_set_slot, "$g_coop_dlg_pt", ":s", ":e"),
    (store_add, ":s", slot_troop_coop_dlg_opt_r_begin, ":n"),
    (troop_set_slot, "$g_coop_dlg_pt", ":s", "$g_coop_dlg_rep"),
    (store_add, ":s", slot_troop_coop_dlg_opt_n_begin, ":n"),
    (troop_set_slot, "$g_coop_dlg_pt", ":s", ":nx"),
    (val_add, ":n", 1),
    (troop_set_slot, "$g_coop_dlg_pt", slot_troop_coop_dlg_nopts, ":n"),
    (try_begin),
      (lua_set_top, 0),
      (lua_push_str, OS),
      (lua_call, "@coop_dlg_add_opt", 1),
      (lua_set_top, 0),
    (try_end),
  ]))
  out.append(("coop_dlg_msg", [
    (try_begin),
      (gt, "$g_coop_dlg_pt", 0),
      (lua_set_top, 0),
      (lua_push_str, MS),
      (lua_call, "@coop_dlg_add_note", 1),
      (lua_set_top, 0),
    (try_end),
  ]))
  # Paket 3A: teklif artik her oyuncunun kendi kaydinda. Betik sirasi icin adlar kalir.
  out.append(("coop_quest_mark_offer", [(eq, 0, 0)]))
  out.append(("cf_coop_offer_current", [(eq, 0, 0)]))
  out.append(("coop_dlg_quest_event", [
    (store_script_param, ":q", 1),
    (store_script_param, ":ev", 2),
    (try_begin),
      (gt, "$g_coop_dlg_pt", 0),
      (str_store_quest_name, s61, ":q"),
      (try_begin), (eq, ":ev", 1), (str_store_string, MS, "@New quest: {s61}"),
      (else_try), (eq, ":ev", 2), (str_store_string, MS, "@Quest succeeded: {s61}"),
      (else_try), (eq, ":ev", 3), (str_store_string, MS, "@Quest failed: {s61}"),
      (else_try), (eq, ":ev", 4), (str_store_string, MS, "@Quest completed: {s61}"),
      (else_try), (str_store_string, MS, "@Quest cancelled: {s61}"),
      (try_end),
      (call_script, "script_coop_dlg_msg"),
      (assign, reg1, ":ev"),
      (str_store_troop_name, s62, "$g_coop_dlg_pt"),
      (str_store_string, s60, "@[COOP] GOREV: {s62} -> {s61} (olay={reg1})"),
      (call_script, "script_coop_server_log"),
    (try_end),
  ]))

  # INPUT: player troop, state, page of its options
  out.append(("coop_dlg_options", [
    (store_script_param, ":pt", 1), (store_script_param, ":st", 2), (store_script_param, ":page", 3),
    (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0), (troop_set_slot, ":pt", slot_troop_coop_dlg_page, ":page"),
    (assign, "$g_coop_dlg_seen", 0), (assign, "$g_coop_dlg_more", 0),
    (call_script, "script_coop_dlg_do_disp", ":st"),
    (troop_set_slot, ":pt", slot_troop_coop_dlg_page_last, 1),
    (try_begin), (eq, "$g_coop_dlg_more", 1), (troop_set_slot, ":pt", slot_troop_coop_dlg_page_last, 0), (try_end),
    (try_begin),
      (this_or_next|gt, ":page", 0), (eq, "$g_coop_dlg_more", 1),
      (assign, "$g_coop_dlg_more", 0), (assign, "$g_coop_dlg_seen", 10000), (assign, "$g_coop_dlg_rep", -1),
      (str_store_string, OS, "str_coop_dlg_more"), (store_add, ":nx", ":st", coop_dlg_more_state),
      (call_script, "script_coop_dlg_add_opt", -1, ":nx"),
    (try_end),
  ]))
  out.append(("coop_dlg_run", [
    (store_script_param, ":state", 1),
    (store_script_param, ":slot", 2),
    (store_script_param, ":uid", 3),
    (assign, ":pt", "$g_coop_dlg_pt"),
    (assign, ":done", 0),
    (assign, ":close", 0),
    (assign, ":lines", 0),
    (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
    (assign, ":page", 0),
    (try_begin), # the rest of a long list: the same question, nobody speaks again
      (ge, ":state", coop_dlg_more_state),
      (assign, ":done", 1), (store_sub, ":nx", ":state", coop_dlg_more_state),
      (troop_get_slot, ":page", ":pt", slot_troop_coop_dlg_page), (val_add, ":page", 1),
      (try_begin), (troop_slot_eq, ":pt", slot_troop_coop_dlg_page_last, 1), (assign, ":page", 0), (try_end),
      (call_script, "script_coop_dlg_options", ":pt", ":nx", ":page"),
      (troop_get_slot, ":n", ":pt", slot_troop_coop_dlg_nopts), (try_begin), (le, ":n", 0), (assign, ":close", 1), (try_end),
    (try_end),
    (try_for_range, ":unused", 0, 12), # v62c: Native has a chain of seven lines
      (eq, ":done", 0),
      (call_script, "script_coop_dlg_dn_disp", ":state"),
      (assign, ":e", reg0),
      (assign, ":nx", reg1),
      (try_begin),
        (lt, ":e", 0),
        (assign, ":done", 1),
        (assign, ":close", 1),
      (else_try),
        (val_add, ":lines", 1),
        (try_begin),
          (eq, ":nx", close_id),
          (assign, ":done", 1),
          (assign, ":close", 1),
        (else_try),
          (call_script, "script_coop_dlg_options", ":pt", ":nx", 0),
          (troop_get_slot, ":n", ":pt", slot_troop_coop_dlg_nopts),
          (try_begin),
            (gt, ":n", 0),
            (assign, ":done", 1),
          (else_try),
            (call_script, "script_cf_coop_dlg_state_has_npc", ":nx"),
            (assign, ":state", ":nx"),
          (else_try),
            (assign, ":done", 1),
            (assign, ":close", 1),
          (try_end),
        (try_end),
      (try_end),
    (try_end),
    (try_begin),
      (eq, ":done", 0),
      (assign, ":close", 1),
    (try_end),
    (try_begin),
      (eq, ":close", 1),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
    (try_end),
    (troop_set_slot, ":pt", slot_troop_coop_dlg_lines, ":lines"),
    (troop_get_slot, ":n", ":pt", slot_troop_coop_dlg_nopts),
    (troop_get_slot, ":tt", ":pt", slot_troop_coop_speaker),
    (try_begin,),
      (neg|is_between, ":tt", 1, num_troops),
      (assign, ":tt", "$g_coop_dlg_troop"),
    (try_end,),
    (try_begin,),
      (eq, ":close", 0),
      (call_script, "script_coop_dlg_regs_save", ":pt"),
    (try_end,),
    (store_mul, ":b", ":close", 256),
    (try_begin), # v48: Native finish_mission, he leaves the place after these words
      (ge, ":slot", 0), (eq, ":close", 1), (eq, "$g_coop_talk_window", coop_talk_win_leave), (assign, ":b", 512),
    (try_end),
    (val_add, ":b", ":n"),
    (try_begin),
      (eq, ":lines", 0),
      (str_store_string, OS, "@..."),
      (call_script, "script_coop_dlg_push_line"),
    (try_end),
    (try_begin),
      (ge, ":slot", 0),
      (troop_get_slot, ":c", ":pt", slot_troop_coop_dlg_bar), # travels above the troop
      (val_mul, ":c", coop_talk_bar_step), (val_add, ":c", ":tt"),
      (lua_set_top, 0),
      (lua_push_int, ":slot"),
      (lua_push_int, ":uid"),
      (lua_push_int, ":b"),
      (lua_push_int, ":c"),
      (lua_call, "@coop_ipc_campaign_send_dlg", 4),
      (lua_set_top, 0),
    (else_try),
      (gt, ":lines", 0),
      (call_script, "script_coop_server_map_dlg_flush", ":uid", ":tt", ":n", ":close"),
    (try_end),
  ]))

  out.append(("cf_coop_recruit_present_companion", [
    (assign, ":npc", "$g_coop_dlg_troop"),
    (is_between, ":npc", companions_begin, companions_end),
    (call_script, "script_cf_coop_scene_speaker", ":npc", "$current_town", coop_scene_tavern),
    (party_count_members_of_type, ":present", "$g_coop_dlg_pp", ":npc"),
    (eq, ":present", 0),
    (call_script, "script_coop_free_room", "$g_coop_dlg_pp"),
    (assign, ":room", "$g_coop_free_room"),
    (gt, ":room", 0),
    (troop_get_slot, ":cost", ":npc", slot_troop_payment_request),
    (val_max, ":cost", 0),
    (store_troop_gold, ":gold", "$g_coop_dlg_pt"),
    (ge, ":gold", ":cost"),
    (call_script, "script_coop_dx_recruit_troop_as_companion", ":npc"),
    (party_count_members_of_type, ":joined", "$g_coop_dlg_pp", ":npc"),
    (gt, ":joined", 0),
    (troop_remove_gold, "$g_coop_dlg_pt", ":cost"),
    (troop_set_slot, ":npc", slot_troop_payment_request, 0),
  ]))
  out.append(("cf_coop_scene_speaker", [
    (store_script_param, ":tt", 1),
    (store_script_param, ":center", 2),
    (store_script_param, ":kind", 3),
    (assign, ":ok", 0),
    (try_begin,),
      (eq, ":kind", coop_scene_business), # v48: the master craftsman of this town
      (store_sub, ":master", ":center", towns_begin), (val_add, ":master", "trp_town_1_master_craftsman"),
      (try_begin,), (eq, ":tt", ":master"), (assign, ":ok", 1), (try_end,),
    (else_try,),
      (is_between, ":tt", companions_begin, companions_end),
      (try_begin,),
        (eq, ":kind", coop_scene_tavern),
        (troop_slot_eq, ":tt", slot_troop_cur_center, ":center"),
        (troop_slot_eq, ":tt", slot_troop_coop_owner_uid, 0),
        (neg|troop_slot_eq, ":tt", slot_troop_occupation, slto_player_companion),
        (assign, ":ok", 1),
      (else_try,),
        (eq, ":kind", coop_scene_dungeon),
        (troop_slot_eq, ":tt", slot_troop_prisoner_of_party, ":center"),
        (assign, ":ok", 1),
      (else_try,),
        (eq, ":kind", coop_scene_castle), # v41: the minister of a player
        (try_for_range, ":realm", coop_kingdoms_begin, coop_kingdoms_end),
          (faction_slot_eq, ":realm", slot_faction_coop_court_center, ":center"),
          (faction_slot_eq, ":realm", slot_faction_coop_minister_troop, ":tt"),
          (assign, ":ok", 1),
        (try_end,),
      (try_end,),
    (else_try,),
      (this_or_next|is_between, ":tt", village_elders_begin, village_elders_end),
      (is_between, ":tt", mayors_begin, mayors_end),
      (try_begin,),
        (party_slot_eq, ":center", slot_town_elder, ":tt"),
        (this_or_next|eq, ":kind", coop_scene_town),
        (eq, ":kind", coop_scene_village),
        (assign, ":ok", 1),
      (try_end,),
    (else_try,),
      (is_between, ":tt", tavernkeepers_begin, tavernkeepers_end),
      (try_begin,),
        (eq, ":kind", coop_scene_tavern),
        (party_slot_eq, ":center", slot_town_tavernkeeper, ":tt"),
        (assign, ":ok", 1),
      (try_end,),
    (else_try,),
      (is_between, ":tt", ransom_brokers_begin, tavern_minstrels_end),
      (try_begin,),
        (eq, ":kind", coop_scene_tavern),
        (this_or_next|party_slot_eq, ":center", slot_center_ransom_broker, ":tt"),
        (this_or_next|party_slot_eq, ":center", slot_center_tavern_traveler, ":tt"),
        (this_or_next|party_slot_eq, ":center", slot_center_tavern_bookseller, ":tt"),
        (party_slot_eq, ":center", slot_center_tavern_minstrel, ":tt"),
        (assign, ":ok", 1),
      (try_end,),
    (else_try,),
      (eq, ":tt", "trp_belligerent_drunk"),
      (try_begin,),
        (eq, ":kind", coop_scene_tavern),
        (troop_slot_eq, ":tt", slot_troop_cur_center, ":center"),
        (assign, ":ok", 1),
      (try_end,),
    (else_try,),
      (eq, ":tt", "trp_farmer_from_bandit_village"),
      (try_begin,),
        (eq, ":kind", coop_scene_tavern),
        (neg|check_quest_active, "qst_eliminate_bandits_infesting_village"),
        (neg|check_quest_active, "qst_deal_with_bandits_at_lords_village"),
        (try_for_range, ":v", villages_begin, villages_end),
          (party_slot_eq, ":v", slot_village_bound_center, ":center"),
          (party_slot_ge, ":v", slot_village_infested_by_bandits, 1),
          (assign, ":ok", 1),
        (try_end,),
      (try_end,),
    (else_try,),
      (is_between, ":tt", kings_begin, kingdom_ladies_end),
      (try_begin,),
        (eq, ":kind", coop_scene_castle),
        (troop_slot_eq, ":tt", slot_troop_cur_center, ":center"),
        (assign, ":ok", 1),
      (else_try,),
        (eq, ":kind", coop_scene_castle),
        (troop_get_slot, ":lp", ":tt", slot_troop_leaded_party),
        (gt, ":lp", 0),
        (party_is_active, ":lp"),
        (party_get_attached_to, ":attached", ":lp"),
        (eq, ":attached", ":center"),
        (assign, ":ok", 1),
      (else_try,),
        (eq, ":kind", coop_scene_castle),
        (call_script, "script_coop_lord_waits", ":tt", ":center"),
        (eq, reg0, 1),
        (assign, ":ok", 1),
      (else_try,),
        (eq, ":kind", coop_scene_dungeon),
        (troop_slot_eq, ":tt", slot_troop_prisoner_of_party, ":center"),
        (assign, ":ok", 1),
      (try_end,),
    (else_try,),
      (assign, ":ok", 1),
    (try_end,),
    (eq, ":ok", 1),
  ]))

  # Son tarihte ceza Native tarafindan, kayitli oyuncunun partisine uygulanir.
  out.append(("coop_quest_expire", [
    (store_script_param, ":quest", 1),
    (multiplayer_is_campaign,),
    (multiplayer_is_server,),
    (check_quest_active, ":quest"),
    (neg|check_quest_concluded, ":quest"),
    (quest_slot_eq, ":quest", slot_quest_expiration_days, 1),
    (quest_get_slot, ":pt", ":quest", slot_quest_coop_owner),
    (store_add, ":end", "trp_coop_player_00", coop_max_players),
    (is_between, ":pt", "trp_coop_player_00", ":end"),
    (call_script, "script_coop_ctx_load", ":pt"),
    (eq, reg0, 1),
    (store_sub, ":index", ":pt", "trp_coop_player_00"),
    (store_add, ":party", "p_coop_player_00", ":index"),
    (troop_set_slot, ":pt", slot_troop_coop_dlg_pparty, ":party"),
    (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
    (call_script, "script_coop_dlg_ctx_enter", ":pt", 1),
    (call_script, "script_coop_dlg_lua_clear"),
    (try_begin,),
      (call_script, "script_coop_dx_abort_quest", ":quest", 2),
    (try_end,),
    (call_script, "script_coop_dlg_ctx_leave", ":pt"),
    (call_script, "script_coop_ctx_save_and_diff", ":pt", -1),
  ]))
  out.append(("coop_dlg_find_player", [
    (store_script_param, ":uid", 1),
    (store_script_param, ":slot", 2),
    (assign, reg0, -1),
    (assign, reg1, -1),
    (assign, reg2, 0),
    (try_begin),
      (gt, ":uid", 0),
      (is_between, ":slot", 0, coop_battle_max_slots),
      (store_add, ":meta", "p_coop_player_00", ":slot"),
      (party_slot_eq, ":meta", slot_battle_meta_active, 1),
      (party_slot_eq, ":meta", slot_battle_meta_mode, 1),
      (party_get_slot, ":bid", ":meta", slot_battle_meta_id),
      (gt, ":bid", 0),
      (store_add, ":expected_slot", ":slot", 1),
      (party_get_slot, ":num_parties", ":meta", slot_battle_meta_num_p),
      (val_clamp, ":num_parties", 0, coop_battle_max_parties + 1),
      (store_add, ":end", "p_coop_player_00", coop_max_players),
      (try_for_range, ":i", 0, ":num_parties"),
        (lt, reg0, 0),
        (store_add, ":member_slot", slot_battle_meta_parties_begin, ":i"),
        (party_get_slot, ":p", ":meta", ":member_slot"),
        (is_between, ":p", "p_coop_player_00", ":end"),
        (party_is_active, ":p"),
        (party_slot_eq, ":p", slot_party_coop_owner_uid, ":uid"),
        (party_slot_eq, ":p", slot_party_coop_player, 0),
        (party_slot_eq, ":p", slot_party_coop_battle, ":expected_slot"),
        (party_slot_eq, ":p", slot_party_coop_battle_id, ":bid"),
        (assign, reg0, ":p"),
        (store_sub, ":index", ":p", "p_coop_player_00"),
        (store_add, reg1, "trp_coop_player_00", ":index"),
        (assign, reg2, ":bid"),
      (try_end),
    (try_end),
  ]))
  out.append(("coop_dlg_server_start", [
    (store_script_param, ":slot", 1),
    (store_script_param, ":uid", 2),
    (store_script_param, ":tt", 3),
    (store_script_param, ":packed", 4),
    (store_div, ":walker", ":tt", 65536), (val_mod, ":tt", 65536), # v48: which townsman it is
    (store_div, ":center", ":packed", 8),
    (store_mod, ":skind", ":packed", 8),
    (call_script, "script_coop_dlg_find_player", ":uid", ":slot"),
    (assign, ":party", reg0),
    (assign, ":pt", reg1),
    (assign, ":bid", reg2),
    (assign, ":foreign", 0),
    (try_begin), (ge, ":party", 0), (call_script, "script_coop_foreign_minister", ":pt", ":tt", ":center"), (assign, ":foreign", reg0), (try_end), # v46
    (try_begin),
      (ge, ":party", 0),
      (eq, ":foreign", 0),
      (is_between, ":tt", 1, num_troops),
      (neq, ":tt", ":pt"),
      (is_between, ":center", centers_begin, centers_end),
      (store_add, ":meta", "p_coop_player_00", ":slot"),
      (party_slot_eq, ":meta", slot_battle_meta_center, ":center"),
      (party_slot_eq, ":meta", slot_battle_meta_skind, ":skind"),
      (call_script, "script_cf_coop_scene_speaker", ":tt", ":center", ":skind"),
      (store_distance_to_party_from_party, ":dist", ":party", ":center"),
      (le, ":dist", 3),
      (call_script, "script_coop_ctx_load", ":pt"),
      (eq, reg0, 1),
      (troop_set_slot, ":pt", slot_troop_coop_offer_plus_one, 0),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 1),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_battle_id, ":bid"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_troop, ":tt"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_center, ":center"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_pparty, ":party"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_bar, 0),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_walker, ":walker"),
      (assign, ":ctx", tc_town_talk),
      (try_begin), (is_between, ":tt", walkers_begin, walkers_end), # v43: their lines are for the street, in a tavern as well
      (else_try), (eq, ":skind", coop_scene_tavern), (assign, ":ctx", tc_tavern_talk),
      (else_try), (eq, ":skind", coop_scene_castle), (assign, ":ctx", tc_court_talk),
      (try_end),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_ctx, ":ctx"),
      (assign, ":tparty", ":center"),
      (try_begin),
        (troop_get_slot, ":lp", ":tt", slot_troop_leaded_party),
        (gt, ":lp", 0),
        (party_is_active, ":lp"),
        (assign, ":tparty", ":lp"),
      (try_end),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_tparty, ":tparty"),
      (call_script, "script_coop_dlg_ctx_enter", ":pt", 1),
      (call_script, "script_coop_dlg_regs_fresh"),
      (call_script, "script_coop_dlg_lua_clear"),
      (assign, "$g_coop_talk_window", 0),
      (call_script, "script_coop_dlg_run", start_id, ":slot", ":uid"),
      (call_script, "script_coop_dlg_ctx_leave", ":pt"),
      (call_script, "script_coop_ctx_save_and_diff", ":pt", -1),
      (str_store_troop_name, s1, ":pt"),
      (str_store_troop_name, s2, ":tt"),
      (str_store_party_name, s3, ":center"),
      (str_store_string, s60, "@[COOP] DIYALOG: {s1} -> {s2} ({s3})"),
      (call_script, "script_coop_server_log"),
    (else_try),
      (is_between, ":slot", 0, coop_battle_max_slots),
      (gt, ":uid", 0),
      (eq, "$g_coop_ctx_lock_owner", 0),
      (call_script, "script_coop_dlg_lua_clear"),
      (str_store_string, OS, "@(Cannot talk right now.)"),
      (try_begin), (eq, ":foreign", 1), (str_store_string, OS, "str_coop_v46_his_minister"), (try_end),
      (call_script, "script_coop_dlg_push_line"),
      (try_begin),
        (lua_set_top, 0),
        (lua_push_int, ":slot"),
        (lua_push_int, ":uid"),
        (lua_push_int, 256),
        (lua_push_int, ":tt"),
        (lua_call, "@coop_ipc_campaign_send_dlg", 4),
        (lua_set_top, 0),
      (try_end),
    (try_end),
  ]))
  out.append(("coop_dlg_server_choose", [
    (store_script_param, ":slot", 1),
    (store_script_param, ":uid", 2),
    (store_script_param, ":idx", 3),
    (call_script, "script_coop_dlg_find_player", ":uid", ":slot"),
    (assign, ":party", reg0),
    (assign, ":pt", reg1),
    (assign, ":bid", reg2),
    (try_begin),
      (ge, ":party", 0),
      (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 1),
      (troop_slot_eq, ":pt", slot_troop_coop_dlg_battle_id, ":bid"),
      (troop_get_slot, ":speaker", ":pt", slot_troop_coop_dlg_troop),
      (troop_get_slot, ":center", ":pt", slot_troop_coop_dlg_center),
      (store_add, ":meta", "p_coop_player_00", ":slot"),
      (party_get_slot, ":kind", ":meta", slot_battle_meta_skind),
      (troop_get_slot, ":n", ":pt", slot_troop_coop_dlg_nopts),
      (try_begin),
        (is_between, ":idx", 0, ":n"),
        (party_slot_eq, ":meta", slot_battle_meta_center, ":center"),
        (call_script, "script_cf_coop_scene_speaker", ":speaker", ":center", ":kind"),
        (call_script, "script_cf_coop_offer_current", ":pt"),
        (store_add, ":s", slot_troop_coop_dlg_opt_e_begin, ":idx"),
        (troop_get_slot, ":e", ":pt", ":s"),
        (store_add, ":s", slot_troop_coop_dlg_opt_r_begin, ":idx"),
        (troop_get_slot, ":rep", ":pt", ":s"),
        (store_add, ":s", slot_troop_coop_dlg_opt_n_begin, ":idx"),
        (troop_get_slot, ":nx", ":pt", ":s"),
        (call_script, "script_coop_ctx_load", ":pt"),
        (try_begin),
          (eq, reg0, 1),
          (call_script, "script_coop_dlg_ctx_enter", ":pt", 0),
          (call_script, "script_coop_dlg_regs_resume", ":pt"),
          (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
          (assign, "$g_coop_dlg_rep", ":rep"),
          (assign, "$g_coop_talk_window", 0),
          (call_script, "script_coop_dlg_lua_clear"),
          (try_begin),
            (ge, ":e", 0),
            (call_script, "script_coop_dlg_dk_disp", ":e"),
          (try_end),
          (assign, ":bye", 256),
          (try_begin), (eq, "$g_coop_talk_window", coop_talk_win_works), (assign, ":nx", close_id), (try_end), # v48
          (try_begin), # v53: the window for his men needs the campaign, it opens when he is back there (coop_give_tick)
            (eq, "$g_coop_talk_window", coop_talk_win_give), (assign, ":nx", close_id),
            (troop_get_slot, ":lord_party", ":speaker", slot_troop_leaded_party), (gt, ":lord_party", 0), (party_is_active, ":lord_party"),
            (val_add, ":lord_party", 1), (party_set_slot, ":party", slot_party_coop_give_to, ":lord_party"),
            (party_set_slot, ":party", slot_party_coop_give_ticks, 0),
          (try_end),
          (try_begin), (gt, "$g_coop_talk_window", 0), (assign, ":bye", 512), (try_end),
          (try_begin), (eq, "$g_coop_talk_window", coop_talk_win_dismiss_drunk), (assign, ":bye", coop_dlg_dismiss_drunk), (try_end),
          (troop_get_slot, ":tt0", ":pt", slot_troop_coop_dlg_troop),
          (try_begin),
            (is_between, ":tt0", companions_begin, companions_end),
            (party_count_members_of_type, ":cc", ":party", ":tt0"),
            (gt, ":cc", 0),
            (troop_set_slot, ":tt0", slot_troop_coop_owner_uid, ":uid"),
          (try_end),
          (try_begin),
            (eq, ":nx", close_id),
            (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
            (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
            (troop_get_slot, ":tt", ":pt", slot_troop_coop_dlg_troop),
            (try_begin),
              (lua_set_top, 0),
              (lua_push_int, ":slot"),
              (lua_push_int, ":uid"),
              (lua_push_int, ":bye"),
              (lua_push_int, ":tt"),
              (lua_call, "@coop_ipc_campaign_send_dlg", 4),
              (lua_set_top, 0),
            (try_end),
          (else_try),
            (call_script, "script_coop_dlg_run", ":nx", ":slot", ":uid"),
          (try_end),
          (call_script, "script_coop_dlg_ctx_leave", ":pt"),
          (call_script, "script_coop_ctx_save_and_diff", ":pt", -1),
        (try_end),
      (else_try),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
        (call_script, "script_coop_dlg_lua_clear"),
        (lua_set_top, 0),
        (lua_push_int, ":slot"), (lua_push_int, ":uid"),
        (lua_push_int, 256), (lua_push_int, ":speaker"),
        (lua_call, "@coop_ipc_campaign_send_dlg", 4),
        (lua_set_top, 0),
      (try_end),
    (try_end),
  ]))
  # Harita lord diyalogu: tc_party_encounter baglamiyla dogrudan Native module_dialogs.py akisini baslatir (slot = -1)
  out.append(("coop_dlg_map_start", [
    (store_script_param, ":player_no", 1),
    (store_script_param, ":target", 2),
    (assign, reg0, 0),
    (assign, ":want_attack", 0),
    (try_begin),
      (multiplayer_is_server),
      (multiplayer_is_campaign),
      (call_script, "script_cf_coop_player_owns_party", ":player_no"),
      (player_get_unique_id, ":uid", ":player_no"),
      (player_get_party_id, ":party", ":player_no"),
      (player_get_troop_id, ":pt", ":player_no"),
      (gt, ":uid", 0),
      (ge, ":party", 0),
      (gt, ":pt", 0),
      (gt, ":target", 0),
      (party_is_active, ":target"),
      (assign, ":tt", -1),
      (assign, ":center", 0),
      (assign, ":context", tc_party_encounter),
      (try_begin), (party_slot_eq, ":target", slot_party_coop_beaten_party, 1), (assign, ":context", tc_hero_defeated), (try_end),
      (assign, ":free", 0), (assign, ":state", start_id),
      (try_begin),
        (gt, "$g_coop_talk_troop", 0), # module_coop_life.py: somebody who does not lead a party in front of him
        (call_script, "script_cf_coop_talk_still", ":party", "$g_coop_talk_troop", "$g_coop_talk_center"),
        (party_slot_eq, ":party", slot_party_coop_interact_with, 0),
        (assign, ":tt", "$g_coop_talk_troop"), (assign, ":context", "$g_coop_talk_ctx"),
        (assign, ":state", "$g_coop_talk_state"), (assign, ":center", "$g_coop_talk_center"),
        (assign, ":free", 1),
      (else_try),
        (le, "$g_coop_talk_troop", 0),
        (is_between, ":target", centers_begin, centers_end),
        (call_script, "script_cf_coop_economy_visit", ":player_no", ":target"),
        (party_slot_eq, ":party", slot_party_coop_interact_with, 0),
        (party_slot_eq, ":target", slot_party_coop_battle, 0),
        (party_slot_eq, ":target", slot_center_is_besieged_by, -1),
        (try_begin),
          (party_slot_eq, ":target", slot_party_type, spt_town),
          (assign, ":center", ":target"),
        (else_try),
          (party_slot_eq, ":target", slot_party_type, spt_village),
          (party_slot_eq, ":target", slot_village_state, svs_normal),
          (party_slot_eq, ":target", slot_village_infested_by_bandits, 0),
          (assign, ":center", ":target"),
        (try_end),
        (eq, ":center", ":target"),
        (party_get_slot, ":tt", ":target", slot_town_elder),
        (assign, ":context", tc_town_talk),
      (else_try),
        (le, "$g_coop_talk_troop", 0),
        (neg|is_between, ":target", centers_begin, centers_end),
        (party_slot_eq, ":party", slot_party_coop_interact_with, ":target"),
        (party_slot_eq, ":target", slot_party_coop_interact_with, ":party"),
        (party_get_num_companion_stacks, ":stacks", ":target"),
        (gt, ":stacks", 0),
        (party_stack_get_troop_id, ":tt", ":target", 0),
      (try_end),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_free, ":free"),
      (is_between, ":tt", 1, num_troops),
      (neq, ":tt", ":pt"),
      (call_script, "script_coop_ctx_load", ":pt"),
      (eq, reg0, 1),
      (troop_set_slot, ":pt", slot_troop_coop_offer_plus_one, 0),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 1),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_battle_id, 0),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_troop, ":tt"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_center, ":center"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_pparty, ":party"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_tparty, ":target"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_ctx, ":context"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_bar, 0),
      (try_begin),
        (this_or_next|eq, ":free", 1),
        (gt, ":center", 0),
        (store_application_time, ":now"),
        (party_set_slot, ":party", slot_party_coop_interact_ms, ":now"),
        # COOP v54: refresh lock coords to current map position so companion/free talks never teleport back to an old center
        (call_script, "script_coop_server_lock_party_pos", ":party"),
      (try_end),
      (assign, "$g_coop_talk_window", 0),
      (call_script, "script_coop_dlg_ctx_enter", ":pt", 1),
      (call_script, "script_coop_dlg_regs_fresh"),
      (call_script, "script_coop_dlg_lua_clear"),
      (assign, "$g_leave_encounter", 0),
      (call_script, "script_coop_dlg_run", ":state", -1, ":uid"),
      (assign, ":want_attack", "$g_coop_dlg_want_attack"),
      (assign, ":leave", "$g_leave_encounter"),
      (troop_set_slot, ":pt", slot_troop_coop_dlg_leave, ":leave"),
      (troop_get_slot, ":lines", ":pt", slot_troop_coop_dlg_lines),
      (call_script, "script_coop_dlg_ctx_leave", ":pt"),
      (call_script, "script_coop_ctx_save_and_diff", ":pt", ":player_no"),
      (call_script, "script_coop_friends_settle", ":party"),
      (try_begin), (eq, ":free", 1), (assign, ":center", 1), (try_end), # no encounter hangs on this talk
      (try_begin),
        (eq, ":want_attack", 1),
        (eq, ":center", 0),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_map_dlg_close, coop_msg_reg),
        (call_script, "script_coop_server_battle_start", ":player_no", ":target"),
        (try_begin),
          (party_slot_eq, ":party", slot_party_coop_battle, 0),
          (call_script, "script_coop_server_map_interact_end", ":party", 0),
        (try_end),
        (assign, reg0, 1),
      (else_try),
        (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 1),
        (assign, reg0, 1),
      (else_try),
        # No Native line (e.g. the player attacked bandits) or a hostile talk that
        # did not settle the encounter: keep the lock and show the encounter menu.
        (assign, ":handled", 1),
        (try_begin),
          (eq, ":center", 0),
          (call_script, "script_coop_encounter_wants_menu", ":party", ":target", ":lines", ":leave"),
          (eq, reg0, 1),
          (assign, ":handled", 0),
        (else_try),
          (call_script, "script_coop_server_map_interact_end", ":party", 0),
        (try_end),
        (assign, reg0, ":handled"),
      (try_end),
    (try_end),
  ]))

  out.append(("coop_dlg_map_choose", [
    (store_script_param, ":player_no", 1),
    (store_script_param, ":idx", 2),
    (try_begin),
      (multiplayer_is_server),
      (multiplayer_is_campaign),
      (call_script, "script_cf_coop_player_owns_party", ":player_no"),
      (player_get_unique_id, ":uid", ":player_no"),
      (player_get_party_id, ":party", ":player_no"),
      (player_get_troop_id, ":pt", ":player_no"),
      (ge, ":party", 0),
      (gt, ":pt", 0),
      (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 1),
      (troop_slot_eq, ":pt", slot_troop_coop_dlg_battle_id, 0),
      (troop_get_slot, ":target", ":pt", slot_troop_coop_dlg_tparty),
      (troop_get_slot, ":center", ":pt", slot_troop_coop_dlg_center),
      (troop_get_slot, ":n", ":pt", slot_troop_coop_dlg_nopts),
      (try_begin),
        (is_between, ":idx", 0, ":n"),
        (party_is_active, ":target"),
        (assign, ":speaker", -1),
        (try_begin),
          (troop_slot_eq, ":pt", slot_troop_coop_dlg_free, 1),
          (troop_get_slot, ":who", ":pt", slot_troop_coop_dlg_troop),
          (call_script, "script_cf_coop_talk_still", ":party", ":who", ":center"),
          (party_slot_eq, ":party", slot_party_coop_interact_with, 0),
          (assign, ":speaker", ":who"),
          (assign, ":center", 1), # no encounter hangs on this talk
        (else_try),
          (troop_slot_eq, ":pt", slot_troop_coop_dlg_free, 0),
          (gt, ":center", 0),
          (eq, ":target", ":center"),
          (call_script, "script_cf_coop_economy_visit", ":player_no", ":center"),
          (party_slot_eq, ":party", slot_party_coop_interact_with, 0),
          (party_slot_eq, ":center", slot_party_coop_battle, 0),
          (party_slot_eq, ":center", slot_center_is_besieged_by, -1),
          (try_begin),
            (party_slot_eq, ":center", slot_party_type, spt_town),
            (party_get_slot, ":speaker", ":center", slot_town_elder),
          (else_try),
            (party_slot_eq, ":center", slot_party_type, spt_village),
            (party_slot_eq, ":center", slot_village_state, svs_normal),
            (party_slot_eq, ":center", slot_village_infested_by_bandits, 0),
            (party_get_slot, ":speaker", ":center", slot_town_elder),
          (try_end),
        (else_try),
          (troop_slot_eq, ":pt", slot_troop_coop_dlg_free, 0),
          (eq, ":center", 0),
          (party_slot_eq, ":party", slot_party_coop_interact_with, ":target"),
          (party_slot_eq, ":target", slot_party_coop_interact_with, ":party"),
          (party_get_num_companion_stacks, ":stacks", ":target"),
          (gt, ":stacks", 0),
          (party_stack_get_troop_id, ":speaker", ":target", 0),
        (try_end),
        (gt, ":speaker", 0),
        (troop_slot_eq, ":pt", slot_troop_coop_dlg_troop, ":speaker"),
        (try_begin),
          (gt, ":center", 0),
          (store_application_time, ":now"),
          (party_set_slot, ":party", slot_party_coop_interact_ms, ":now"),
        (try_end),
        (call_script, "script_cf_coop_offer_current", ":pt"),
        (store_add, ":s", slot_troop_coop_dlg_opt_e_begin, ":idx"),
        (troop_get_slot, ":e", ":pt", ":s"),
        (store_add, ":s", slot_troop_coop_dlg_opt_r_begin, ":idx"),
        (troop_get_slot, ":rep", ":pt", ":s"),
        (store_add, ":s", slot_troop_coop_dlg_opt_n_begin, ":idx"),
        (troop_get_slot, ":nx", ":pt", ":s"),
        (call_script, "script_coop_ctx_load", ":pt"),
        (try_begin),
          (eq, reg0, 1),
          (call_script, "script_coop_dlg_ctx_enter", ":pt", 0),
          (call_script, "script_coop_dlg_regs_resume", ":pt"),
          (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
          (assign, "$g_coop_dlg_rep", ":rep"),
          # Another player's talk may have left this global set.
          (troop_get_slot, "$g_leave_encounter", ":pt", slot_troop_coop_dlg_leave),
          (assign, "$g_coop_talk_window", 0),
          (call_script, "script_coop_dlg_lua_clear"),
          (try_begin),
            (ge, ":e", 0),
            (call_script, "script_coop_dlg_dk_disp", ":e"),
          (try_end),
          (try_begin),
            (eq, ":nx", close_id),
            (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
            (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
            (troop_set_slot, ":pt", slot_troop_coop_dlg_lines, 0),
          (else_try),
            (call_script, "script_coop_dlg_run", ":nx", -1, ":uid"),
          (try_end),
          (troop_get_slot, ":last_words", ":pt", slot_troop_coop_dlg_lines),
          (assign, ":want_attack", "$g_coop_dlg_want_attack"),
          (assign, ":leave", "$g_leave_encounter"),
          (assign, ":window", "$g_coop_talk_window"),
          (troop_set_slot, ":pt", slot_troop_coop_dlg_leave, ":leave"),
          (call_script, "script_coop_dlg_ctx_leave", ":pt"),
          (call_script, "script_coop_ctx_save_and_diff", ":pt", ":player_no"),
          (call_script, "script_coop_friends_settle", ":party"),
          (try_begin),
            (gt, ":window", 0), # his client opens it, he can speak with him again later
            (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
            (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
            (assign, ":leave", 1),
          (try_end),
          # Altin / iliski / nam / parti degisikliklerini aninda istemciye yansit
          (call_script, "script_coop_server_send_party_sync", ":player_no"),
          (call_script, "script_coop_server_send_char_sync", ":player_no"),
          (call_script, "script_coop_server_send_inventory", ":player_no", ":pt"),
          (try_begin),
            (gt, ":window", 0),
            (call_script, "script_coop_talk_window", ":player_no", ":window", ":speaker", ":target"),
          (try_end),
          (try_begin),
            (eq, ":want_attack", 1),
            (eq, ":center", 0),
            (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
            (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
            (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_map_dlg_close, coop_msg_reg),
            (gt, ":target", 0),
            (party_is_active, ":target"),
            (call_script, "script_coop_server_battle_start", ":player_no", ":target"),
            (try_begin),
              (party_slot_eq, ":party", slot_party_coop_battle, 0),
              (call_script, "script_coop_server_map_interact_end", ":party", 0),
            (try_end),
          (else_try),
            (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 0),
            (eq, ":center", 0),
            (call_script, "script_coop_encounter_wants_menu", ":party", ":target", 1, ":leave"),
            (eq, reg0, 1),
            (call_script, "script_coop_server_encounter_menu", ":player_no", ":target"),
          (else_try),
            (troop_slot_eq, ":pt", slot_troop_coop_dlg_active, 0),
            (call_script, "script_coop_server_map_interact_end", ":party", 0),
            # v62c: his answer ("bring me the cattle") went out with the mark of the end. The window closes with the click, as in Native.
            (this_or_next|gt, ":window", 0), (le, ":last_words", 0),
            (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
            (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_map_dlg_close, coop_msg_reg),
          (try_end),
        (else_try),
          (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
          (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
          (call_script, "script_coop_server_map_interact_end", ":party", 0),
          (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
          (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_map_dlg_close, coop_msg_reg),
        (try_end),
      (else_try),
        # ESC does not end the meeting with an enemy (Native: back to the encounter menu)
        (troop_slot_eq, ":pt", slot_troop_coop_dlg_free, 0),
        (eq, ":center", 0),
        (party_is_active, ":target"),
        (party_slot_eq, ":party", slot_party_coop_interact_with, ":target"),
        (troop_get_slot, ":leave", ":pt", slot_troop_coop_dlg_leave),
        (call_script, "script_coop_encounter_wants_menu", ":party", ":target", 1, ":leave"),
        (eq, reg0, 1),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
        (call_script, "script_coop_server_encounter_menu", ":player_no", ":target"),
      (else_try),
        # 255 / iptal: kilidi ac ve diyalogu temiz kapat
        (troop_set_slot, ":pt", slot_troop_coop_dlg_active, 0),
        (troop_set_slot, ":pt", slot_troop_coop_dlg_nopts, 0),
        (call_script, "script_coop_server_map_interact_end", ":party", 0),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_map_dlg_close, coop_msg_reg),
      (try_end),
    (try_end),
  ]))

  # Lua yiginini kucuk tut. Sadece gecerli konusma boyunca saklanir.
  for mode in ("fresh", "resume", "save"):
    body = [(store_script_param, ":actor", 1)]
    for base in range(0, 68, 8):
      regs = list(range(base, min(base + 8, 68)))
      if mode == "fresh":
        body += [(str_clear, r) for r in regs]
      else:
        body += [(lua_set_top, 0), (lua_push_int, ":actor"), (lua_push_int, base)]
        if mode == "save":
          body += [(lua_push_str, r) for r in regs]
          body.append((lua_call, "@coop_dlg_save_strings", 2 + len(regs)))
        else:
          body.append((lua_call, "@coop_dlg_load_strings", 2))
          body += [(lua_to_str, r, i + 1) for i, r in enumerate(regs)]
        body.append((lua_set_top, 0))
    if mode == "save":
      body += [(troop_set_slot, ":actor", 1400 + i, reg(i)) for i in range(66)]
    elif mode == "resume":
      body += [(troop_get_slot, reg(i), ":actor", 1400 + i) for i in range(66)]
    else:
      body = body[1:] + [(assign, reg(i), 0) for i in range(66)]
    out.append(("coop_dlg_regs_" + mode, body))

  out.append(("coop_dlg_lua_clear", [
    (try_begin),
      (lua_set_top, 0),
      (lua_call, "@coop_dlg_clear", 0),
      (lua_set_top, 0),
    (try_end),
  ]))

  out.append(("coop_dlg_ctx_restore", [
    (store_script_param, ":pt", 1),
    (try_begin,),
      (gt, ":pt", 0),
      (eq, "$g_coop_ctx_lock_owner", ":pt"),
      (eq, "$g_coop_dlg_ctx_owner", ":pt"),
      (troop_get_slot, ":vol_center", ":pt", slot_troop_coop_dlg_center),
      (call_script, "script_coop_mnu_volunteers", "$g_coop_dlg_pp", 1, ":vol_center"),
      (call_script, "script_coop_mnu_glob_out", "$g_coop_dlg_pp"),
  ] + [(troop_get_slot, g, ":pt", slot_troop_coop_dlg_srv_begin + k) for k, g in enumerate(saved_globals)]
    + [(troop_get_slot, g, ":pt", slot_troop_coop_dlg_scratch_saved_begin + k) for k, g in enumerate(scratch)] + [
      (assign, "$g_coop_dlg_ctx_owner", 0),
    (try_end,),
  ]))

  try:
    print("[COOP] Diyalog koprusu: %d satir (%d dislandi), %d durum, %d kopya betik, %d kazima globali, s%d/s%d/s%d reg%d" % (
      len(dialogs), excluded, len(states), len(dup), len(scratch), NS, OS, MS, GR))
  except Exception:
    pass
  return [_explicit_call_script(entry) for entry in out]

# -*- coding: utf-8 -*-
# Paket 3A (ilk yari): oyuncu basina gorev kaydi ve Q ekrani.
#
# Gorevi ilk alan oyuncununki motorda durur, boylece Native tetikler bugunku gibi calisir.
# Ayni gorevi sonra alanlarinki gorev nesnesinin kendi slotlarinda durur ve kayda girer.
# Diyalogdaki Native gorev islemleri module_coop_dialogs._transform_block ile buraya gelir.
import re

from header_common import *
from header_operations import *
from module_constants import *
from module_quests import quests
from module_coop_constants import *
from module_coop_v46 import own_words

_TEXT = s62  # diyalog koprusunun serbest mesaj yazmaci (msg_sreg)

# Baslik sablonundaki yazmaclar: {gorev no: ([s no, ...], reg no veya None)}
_titles = {}
for _index, _quest in enumerate(quests):
  _strings = []
  for _n in re.findall(r"\{s(\d+)", _quest[1]):
    if int(_n) not in _strings:
      _strings.append(int(_n))
  _numbers = re.findall(r"\{reg(\d+)", _quest[1])
  assert len(_strings) <= coop_quest_title_args and len(set(_numbers)) <= 1, _quest[0]
  if _strings or _numbers:
    _titles[_index] = (_strings, int(_numbers[0]) if _numbers else None)


def _branches(leaf):
  ops = [(try_begin,), (eq, 0, 1)]
  for index in sorted(_titles):
    body = leaf(*_titles[index])
    if body:
      ops += [(else_try,), (eq, ":q", index)] + body
  return ops + [(try_end,)]


def _capture(strings, number):
  ops = []
  for k, n in enumerate(strings):
    ops += [(str_store_string_reg, _TEXT, n), (call_script, "script_coop_quest_text_put", ":q", k)]
  if number is not None:
    ops += [(call_script, "script_coop_quest_locate", ":q", slot_quest_coop_rec_value),
            (quest_set_slot, ":q", "$g_coop_q_slot", reg(number))]
  return ops


def _title_arg(strings, number):
  ops = []
  for k, n in enumerate(strings):
    ops += [(try_begin,), (eq, ":field", k), (str_store_string_reg, n, _TEXT), (try_end,)]
  if number is not None:
    ops += [(try_begin,), (eq, ":field", -1), (assign, reg(number), ":value"), (try_end,)]
  return ops


# Motordaki gorev bu oyuncunun mu? Sonuc: ":mine"
def _mine(quest, troop):
  return [
    (assign, ":mine", 0),
    (try_begin,),
      (check_quest_active, quest),
      (quest_slot_eq, quest, slot_quest_coop_owner, troop),
      (assign, ":mine", 1),
    (try_end,),
  ]


# ":base" = oyuncunun kayit basi
def _record(troop):
  return [
    (store_sub, ":base", troop, "trp_coop_player_00"),
    (val_mul, ":base", coop_quest_rec_size),
    (val_add, ":base", slot_quest_coop_rec_begin),
  ]


_text_begin = [
  (store_sub, ":at", ":pt", "trp_coop_player_00"),
  (val_mul, ":at", coop_quest_text_size),
  (val_add, ":at", slot_quest_coop_text_begin),
  (try_begin,), (lt, ":field", coop_quest_title_args),
    (store_mul, ":offset", ":field", 32), (assign, ":max", 32),
  (else_try,), (eq, ":field", coop_quest_text_body), (assign, ":offset", 96), (assign, ":max", 160),
  (else_try,), (assign, ":offset", 256), (assign, ":max", 64),
  (try_end,),
  (val_add, ":at", ":offset"),
]

coop_package3a_scripts = [
  # Native gorev slotunun bu oyuncu icin gercek yeri. Yazmac bozmaz. Cikti: $g_coop_q_slot
  ("coop_quest_locate", [
    (store_script_param, ":q", 1),
    (store_script_param, ":slot", 2),
    (assign, "$g_coop_q_slot", ":slot"),
    (try_begin,),
    ] + _mine(":q", "$g_coop_dlg_pt") + [
      (this_or_next|eq, ":mine", 0),
      (ge, ":slot", slot_quest_coop_rec_state),
      (store_add, ":end", "trp_coop_player_00", coop_max_players),
      (is_between, "$g_coop_dlg_pt", "trp_coop_player_00", ":end"),
    ] + _record("$g_coop_dlg_pt") + [
      (store_add, "$g_coop_q_slot", ":base", ":slot"),
    (try_end,),
  ]),

  # Oyuncudaki durum. Yazmac bozmaz. Cikti: $g_coop_q_state (coop_quest_*)
  ("coop_quest_state", [
    (store_script_param, ":q", 1),
    (store_script_param, ":pt", 2),
    ] + _mine(":q", ":pt") + [
    (try_begin,),
      (eq, ":mine", 1),
      (assign, "$g_coop_q_state", coop_quest_active),
      (try_begin,), (check_quest_succeeded, ":q"), (assign, "$g_coop_q_state", coop_quest_succeeded),
      (else_try,), (check_quest_failed, ":q"), (assign, "$g_coop_q_state", coop_quest_failed),
      (else_try,), (check_quest_concluded, ":q"), (assign, "$g_coop_q_state", coop_quest_concluded),
      (try_end,),
    (else_try,),
      (assign, "$g_coop_q_state", coop_quest_none),
      (store_add, ":end", "trp_coop_player_00", coop_max_players),
      (is_between, ":pt", "trp_coop_player_00", ":end"),
    ] + _record(":pt") + [
      (val_add, ":base", slot_quest_coop_rec_state),
      (quest_get_slot, "$g_coop_q_state", ":q", ":base"),
    (try_end,),
  ]),

  # Native gorev islemi, konusan oyuncu adina. ev: 1 al, 2 basar, 3 basarisiz, 4 bitir, 5 iptal, 6 sonuclandir
  ("cf_coop_quest_op", [
    (store_script_param, ":q", 1),
    (store_script_param, ":ev", 2),
    (call_script, "script_coop_quest_state", ":q", "$g_coop_dlg_pt"),
    (assign, ":state", "$g_coop_q_state"),
    (assign, ":ok", 0),
    (store_add, ":end", "trp_coop_player_00", coop_max_players),
    (try_begin,),
      (is_between, "$g_coop_dlg_pt", "trp_coop_player_00", ":end"),
      (try_begin,),
        (eq, ":ev", 1), (eq, ":state", coop_quest_none), (assign, ":ok", 1),
      (else_try,),
        (neq, ":ev", 1), (neq, ":state", coop_quest_none), (assign, ":ok", 1),
      (try_end,),
    (try_end,),
    (eq, ":ok", 1),
    ] + _record("$g_coop_dlg_pt") + [
    (store_add, ":rec_state", ":base", slot_quest_coop_rec_state),
    (store_add, ":rec_done", ":base", slot_quest_coop_rec_done),
    ] + _mine(":q", "$g_coop_dlg_pt") + [
    (try_begin,),
      (eq, ":ev", 1),
      (quest_set_slot, ":q", ":rec_done", 0),
      (store_current_hours, ":hours"),
      (store_add, ":s", ":base", slot_quest_coop_rec_hours),
      (quest_set_slot, ":q", ":s", ":hours"),
      (try_begin,),
        (check_quest_active, ":q"),
        (quest_set_slot, ":q", ":rec_state", coop_quest_active),
      (else_try,),
        (try_for_range, ":i", 1, slot_quest_coop_rec_state),
          (store_add, ":s", ":base", ":i"),
          (quest_get_slot, ":value", ":q", ":s"),
          (quest_set_slot, ":q", ":i", ":value"),
        (try_end,),
        (quest_set_slot, ":q", ":rec_state", coop_quest_none),
        (quest_get_slot, ":giver", ":q", slot_quest_giver_troop),
        (start_quest, ":q", ":giver"),
        (quest_set_slot, ":q", slot_quest_coop_owner, "$g_coop_dlg_pt"),
      (try_end,),
    (else_try,),
      (eq, ":mine", 1),
      (try_begin,), (eq, ":ev", 2), (succeed_quest, ":q"),
      (else_try,), (eq, ":ev", 3), (fail_quest, ":q"),
      (else_try,), (eq, ":ev", 6), (conclude_quest, ":q"),
      (else_try,),
        # Native bitirdikten sonra da slot okur, son degerler oyuncuda kalir.
        (try_for_range, ":i", 1, slot_quest_coop_rec_state),
          (store_add, ":s", ":base", ":i"),
          (quest_get_slot, ":value", ":q", ":i"),
          (quest_set_slot, ":q", ":s", ":value"),
        (try_end,),
        (try_begin,), (eq, ":ev", 4), (quest_set_slot, ":q", ":rec_done", 1), (complete_quest, ":q"),
        (else_try,), (cancel_quest, ":q"),
        (try_end,),
        (quest_set_slot, ":q", slot_quest_coop_last_owner, "$g_coop_dlg_pt"),
        (quest_set_slot, ":q", slot_quest_coop_owner, 0),
      (try_end,),
    (else_try,),
      (try_begin,), (eq, ":ev", 2), (quest_set_slot, ":q", ":rec_state", coop_quest_succeeded),
      (else_try,), (eq, ":ev", 3), (quest_set_slot, ":q", ":rec_state", coop_quest_failed),
      (else_try,), (eq, ":ev", 6), (quest_set_slot, ":q", ":rec_state", coop_quest_concluded),
      (else_try,),
        (quest_set_slot, ":q", ":rec_state", coop_quest_none),
        (try_begin,), (eq, ":ev", 4), (quest_set_slot, ":q", ":rec_done", 1), (try_end,),
      (try_end,),
    (try_end,),
    (try_begin,),
      (neq, ":ev", 6),
      (call_script, "script_coop_dlg_quest_event", ":q", ":ev"),
    (try_end,),
  ]),

  # s62 -> oyuncunun kaydi. Metin 3'er baytlik parcalarla slotlarda durur.
  ("coop_quest_text_put", [
    (store_script_param, ":q", 1),
    (store_script_param, ":field", 2),
    (assign, ":pt", "$g_coop_dlg_pt"),
    (try_begin,),
      (store_add, ":end", "trp_coop_player_00", coop_max_players),
      (is_between, ":pt", "trp_coop_player_00", ":end"),
    ] + _text_begin + [
      (assign, ":n", 0),
      (lua_set_top, 0),
      (lua_push_str, _TEXT),
      (lua_push_int, ":max"),
      (lua_call, "@coop_quest_text_pack", 2),
      (lua_to_int, ":n", 1),
      (lua_set_top, 0),
      (val_clamp, ":n", 0, 161),
      (val_min, ":n", ":max"),
      (try_for_range, ":i", 0, ":n"),
        (lua_push_int, ":i"),
        (lua_call, "@coop_quest_text_chunk", 1),
        (lua_to_int, ":value", 1),
        (lua_set_top, 0),
        (store_add, ":s", ":at", ":i"),
        (quest_set_slot, ":q", ":s", ":value"),
      (try_end,),
      (try_begin,),
        (lt, ":n", ":max"),
        (store_add, ":s", ":at", ":n"),
        (quest_set_slot, ":q", ":s", 0),
      (try_end,),
    ] + _record(":pt") + [
      (val_add, ":base", slot_quest_coop_rec_revision),
      (quest_get_slot, ":value", ":q", ":base"),
      (val_add, ":value", 1),
      (quest_set_slot, ":q", ":base", ":value"),
    (try_end,),
  ]),

  # Oyuncunun kaydi -> s62. reg0 = 1 metin var
  ("coop_quest_text_get", [
    (store_script_param, ":q", 1),
    (store_script_param, ":pt", 2),
    (store_script_param, ":field", 3),
    ] + _text_begin + [
    (assign, ":done", 0),
    (assign, ":any", 0),
    (try_begin,),  # lua_call basarisiz olursa betik yarida kalmasin
      (lua_set_top, 0),
      (lua_call, "@coop_quest_text_begin", 0),
      (lua_set_top, 0),
    (try_end,),
    (try_for_range, ":i", 0, ":max"),
      (eq, ":done", 0),
      (store_add, ":s", ":at", ":i"),
      (quest_get_slot, ":value", ":q", ":s"),
      (try_begin,),
        (le, ":value", 0),
        (assign, ":done", 1),
      (else_try,),
        (assign, ":any", 1),
        (lua_push_int, ":value"),
        (lua_call, "@coop_quest_text_add", 1),
        (lua_set_top, 0),
      (try_end,),
    (try_end,),
    (str_clear, _TEXT),
    (try_begin,),
      (eq, ":any", 1),
      (lua_call, "@coop_quest_text_end", 0),
      (lua_to_str, _TEXT, 1),
      (lua_set_top, 0),
    (try_end,),
    (assign, reg0, ":any"),
  ]),

  # add_quest_note_from_sreg: yalniz gorev metni (2) ve konum notu (3) saklanir, digerleri istemcide uretilir.
  ("coop_quest_note", [
    (store_script_param, ":q", 1),
    (store_script_param, ":note", 2),
    (try_begin,), (eq, ":note", 2), (call_script, "script_coop_quest_text_put", ":q", coop_quest_text_body),
    (else_try,), (eq, ":note", 3), (call_script, "script_coop_quest_text_put", ":q", coop_quest_text_extra),
    (try_end,),
  ]),

  # setup_quest_text: basliktaki ad ve sayilari o anki yazmaclardan saklar.
  ("coop_quest_setup", [
    (store_script_param, ":q", 1),
    ] + _branches(_capture)),

  ("coop_server_quest_send_text", [
    (store_script_param, ":player_no", 1),
    (store_script_param, ":q", 2),
    (store_script_param, ":pt", 3),
    (store_script_param, ":field", 4),
    (call_script, "script_coop_quest_text_get", ":q", ":pt", ":field"),
    (try_begin,),
      (eq, reg0, 1),
      (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
      (multiplayer_message_put_int, coop_msg_reg, coop_quest_msg_text, 4),
      (multiplayer_message_put_int, coop_msg_reg, ":q", 8),
      (multiplayer_message_put_int, coop_msg_reg, ":field", 4),
      (multiplayer_message_put_string, coop_msg_reg, _TEXT),
      (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_quest, coop_msg_reg),
    (try_end,),
  ]),

  # Oyuncunun gorevlerini istemcidekiyle karsilastirir, yalniz degisenleri gonderir.
  ("coop_server_quest_sync", [
    (store_script_param, ":player_no", 1),
    (player_get_troop_id, ":pt", ":player_no"),
    (store_add, ":end", "trp_coop_player_00", coop_max_players),
    (try_begin,),
      (is_between, ":pt", "trp_coop_player_00", ":end"),
      (player_slot_ge, ":player_no", slot_player_coop_state, coop_state_hello_ok),
      (player_slot_eq, ":player_no", slot_player_coop_map_due_ms, 0), # v64: behind the map, whoever asks
      # An immediate quest change must not pull the initial list into the map burst.
      (store_application_time, ":now_ms"),
      (player_get_slot, ":first_due", ":player_no", slot_player_coop_world_state_ms),
      (this_or_next|player_slot_eq, ":player_no", slot_player_coop_quest_ready, 1),
      (ge, ":now_ms", ":first_due"),
      (player_get_slot, ":more", ":player_no", slot_player_coop_quest_more_ms),
      (this_or_next|eq, ":more", 0), (ge, ":now_ms", ":more"),
      (player_set_slot, ":player_no", slot_player_coop_quest_more_ms, 0),
      (try_begin,),
        (neg|player_slot_eq, ":player_no", slot_player_coop_quest_ready, 1),
        (player_set_slot, ":player_no", slot_player_coop_quest_ready, 1),
        (try_for_range, ":q", all_quests_begin, all_quests_end),
          (store_add, ":sig_slot", slot_player_coop_quest_sig_begin, ":q"),
          (player_set_slot, ":player_no", ":sig_slot", 0),
          # who had this player number before must not leave a text or a date behind
          (store_add, ":rev_slot", slot_player_coop_quest_revision, ":q"),
          (player_set_slot, ":player_no", ":rev_slot", 0),
          (store_add, ":hour_slot", slot_player_coop_quest_hours, ":q"),
          (player_set_slot, ":player_no", ":hour_slot", 0),
        (try_end,),
        (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
        (multiplayer_message_put_int, coop_msg_reg, coop_quest_msg_clear, 4),
        (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_quest, coop_msg_reg),
      (try_end,),
    ] + _record(":pt") + [
      (store_add, ":record_state", ":base", slot_quest_coop_rec_state),
      (assign, ":room", coop_quest_batch_size),
      (assign, ":limit", all_quests_end),
      (assign, ":start", all_quests_begin),
      (try_begin,),
        (neq, ":more", 0),
        (player_get_slot, ":start", ":player_no", slot_player_coop_quest_cursor),
      (try_end,),
      # Re-read the live list on each pass. A quest can finish while other records wait.
      # Start at the first unsent record, then wrap around for any intervening changes.
      (try_for_range, ":offset", 0, ":limit"),
        (store_add, ":q", ":start", ":offset"),
        (try_begin,), (ge, ":q", all_quests_end), (val_sub, ":q", all_quests_end), (try_end,),
        (store_add, ":sig_slot", slot_player_coop_quest_sig_begin, ":q"),
        # Neither a Native quest, a personal record, nor a previous entry to remove.
        (this_or_next|check_quest_active, ":q"),
        (this_or_next|neg|quest_slot_eq, ":q", ":record_state", coop_quest_none),
        (neg|player_slot_eq, ":player_no", ":sig_slot", 0),
        (call_script, "script_coop_quest_state", ":q", ":pt"),
        (assign, ":state", "$g_coop_q_state"),
        (assign, ":sig", 0), (assign, ":revision", 0), (assign, ":hours", 0),
        (assign, ":from", 0),
        (try_begin,),
          (neq, ":state", coop_quest_none),
        ] + _mine(":q", ":pt") + [
          (try_begin,), (eq, ":mine", 0), (assign, ":from", ":base"), (try_end,),
          (store_add, ":s", ":from", slot_quest_expiration_days),
          (quest_get_slot, ":days", ":q", ":s"),
          (val_clamp, ":days", 0, 1000),
          (store_add, ":s", ":base", slot_quest_coop_rec_hours),
          (quest_get_slot, ":hours", ":q", ":s"),
          (val_max, ":hours", 0),
          (store_add, ":s", ":base", slot_quest_coop_rec_revision),
          (quest_get_slot, ":revision", ":q", ":s"),
          (assign, ":sig", ":days"),
          (val_mul, ":sig", 8), (val_add, ":sig", ":state"),
        (try_end,),
        # Do not fold the text revision or start date into a short repeating counter.
        (store_add, ":rev_slot", slot_player_coop_quest_revision, ":q"),
        (store_add, ":hour_slot", slot_player_coop_quest_hours, ":q"),
        (this_or_next|neg|player_slot_eq, ":player_no", ":rev_slot", ":revision"),
        (this_or_next|neg|player_slot_eq, ":player_no", ":hour_slot", ":hours"),
        (neg|player_slot_eq, ":player_no", ":sig_slot", ":sig"),
        # Never split title, state and notes. Only stamp records actually sent.
        (try_begin,),
          (neq, ":state", coop_quest_none), (le, ":room", 0),
          (store_add, ":next", ":now_ms", coop_quest_batch_ms),
          (player_set_slot, ":player_no", slot_player_coop_quest_more_ms, ":next"),
          (player_set_slot, ":player_no", slot_player_coop_quest_cursor, ":q"),
          (assign, ":limit", 0),
        (try_end,),
        (gt, ":limit", 0),
        (player_set_slot, ":player_no", ":sig_slot", ":sig"),
        (player_set_slot, ":player_no", ":rev_slot", ":revision"),
        (player_set_slot, ":player_no", ":hour_slot", ":hours"),
        (try_begin,),
          (eq, ":state", coop_quest_none),
          (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
          (multiplayer_message_put_int, coop_msg_reg, coop_quest_msg_drop, 4),
          (multiplayer_message_put_int, coop_msg_reg, ":q", 8),
          (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_quest, coop_msg_reg),
        (else_try,),
          (val_sub, ":room", 1),
          (store_add, ":s", ":from", slot_quest_giver_troop),
          (quest_get_slot, ":giver", ":q", ":s"),
          (val_add, ":giver", 1),
          (val_clamp, ":giver", 0, 65536),
          (store_add, ":s", ":base", slot_quest_coop_rec_value),
          (quest_get_slot, ":value", ":q", ":s"),
          (val_clamp, ":value", 0, 1000000),
          (val_clamp, ":hours", 0, 10000000),
          (try_for_range, ":field", 0, coop_quest_title_args),
            (call_script, "script_coop_server_quest_send_text", ":player_no", ":q", ":pt", ":field"),
          (try_end,),
          (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
          (multiplayer_message_put_int, coop_msg_reg, coop_quest_msg_state, 4),
          (multiplayer_message_put_int, coop_msg_reg, ":q", 8),
          (multiplayer_message_put_int, coop_msg_reg, ":state", 4),
          (multiplayer_message_put_int, coop_msg_reg, ":days", 16),
          (multiplayer_message_put_int, coop_msg_reg, ":giver", 24),
          (multiplayer_message_put_int, coop_msg_reg, ":hours", 24),
          (multiplayer_message_put_int, coop_msg_reg, ":value", 24),
          (multiplayer_send_composite_message_to_player, ":player_no", coop_ev_s2c_quest, coop_msg_reg),
          (call_script, "script_coop_server_quest_send_text", ":player_no", ":q", ":pt", coop_quest_text_body),
          (call_script, "script_coop_server_quest_send_text", ":player_no", ":q", ":pt", coop_quest_text_extra),
        (try_end,),
      (try_end,),
    (try_end,),
  ]),

  ("coop_client_quest_title_arg", [
    (store_script_param, ":q", 1),
    (store_script_param, ":field", 2),
    (store_script_param, ":value", 3),
    ] + _branches(_title_arg)),

  ("coop_client_quest_drop", [
    (store_script_param, ":q", 1),
    (try_begin,),
      (check_quest_active, ":q"),
      (str_clear, s60),
      (try_for_range, ":note", 0, 8),
        (add_quest_note_from_sreg, ":q", ":note", s60, 0),
      (try_end,),
      (cancel_quest, ":q"),
    (try_end,),
  ]),

  # Native Q ekrani istemcinin kendi gorev listesini gosterir. Burada yalniz o liste doldurulur.
  ("coop_client_recv_quest", [
    (multiplayer_cur_message_get_int, ":kind", 4),
    (set_show_messages, 0),  # syncing is silent, the server announces real quest events itself
    (try_begin,),
      (neg|multiplayer_is_server,),
      (try_begin,),
        (eq, ":kind", coop_quest_msg_clear),
        (try_for_range, ":q", all_quests_begin, all_quests_end),
          (call_script, "script_coop_client_quest_drop", ":q"),
        (try_end,),
      (else_try,),
        (multiplayer_cur_message_get_int, ":q", 8),
        (is_between, ":q", all_quests_begin, all_quests_end),
        (try_begin,),
          (eq, ":kind", coop_quest_msg_drop),
          (call_script, "script_coop_client_quest_drop", ":q"),
        (else_try,),
          (eq, ":kind", coop_quest_msg_text),
          (multiplayer_cur_message_get_int, ":field", 4),
          (multiplayer_cur_message_get_string, _TEXT),
        ] + own_words(_TEXT) + [
          (try_begin,),
            (lt, ":field", coop_quest_title_args),
            # Baslik parcalari durum mesajindan once gelir ve arada yazmac degisebilir.
            (try_begin,), (le, "$g_coop_quest_dict", 0), (dict_create, "$g_coop_quest_dict"), (try_end,),
            (assign, reg20, ":q"), (assign, reg21, ":field"),
            (str_store_string, s60, "@t{reg20}_{reg21}"),
            (dict_set_str, "$g_coop_quest_dict", s60, _TEXT),
          (else_try,),
            (eq, ":field", coop_quest_text_body),
            (add_quest_note_from_sreg, ":q", 2, _TEXT, 0),
          (else_try,),
            (add_quest_note_from_sreg, ":q", 3, _TEXT, 0),
          (try_end,),
        (else_try,),
          (eq, ":kind", coop_quest_msg_state),
          (multiplayer_cur_message_get_int, ":state", 4),
          (multiplayer_cur_message_get_int, ":days", 16),
          (multiplayer_cur_message_get_int, ":giver", 24),
          (multiplayer_cur_message_get_int, ":hours", 24),
          (multiplayer_cur_message_get_int, ":value", 24),
          (val_sub, ":giver", 1),
          (call_script, "script_coop_client_quest_drop", ":q"),
          (try_begin,), (le, "$g_coop_quest_dict", 0), (dict_create, "$g_coop_quest_dict"), (try_end,),
          (try_for_range, ":field", 0, coop_quest_title_args),
            (assign, reg20, ":q"), (assign, reg21, ":field"),
            (str_store_string, s60, "@t{reg20}_{reg21}"),
            (dict_has_key, "$g_coop_quest_dict", s60),
            (dict_get_str, _TEXT, "$g_coop_quest_dict", s60),
            (call_script, "script_coop_client_quest_title_arg", ":q", ":field", 0),
          (try_end,),
          (call_script, "script_coop_client_quest_title_arg", ":q", -1, ":value"),
          (setup_quest_text, ":q"),
          (start_quest, ":q", ":giver"),
          # Istemcide Native sure ve hedef islemleri bu gorevi sahipsiz saymasin.
          (quest_set_slot, ":q", slot_quest_coop_owner, 1),
          (str_store_date, s60, ":hours"),
          (str_store_string, s60, "@Given on: {s60}"),
          (add_quest_note_from_sreg, ":q", 0, s60, 0),
          (try_begin,),
            (lt, ":giver", 0),
            (str_store_string, s63, "str_political_suggestion"),
            (str_clear, s59),
          (else_try,),
            (str_store_troop_name, s59, ":giver"),
            (str_store_string_reg, s62, s59),
            (str_store_string, s63, "@Given by: {s62}"),
          (try_end,),
          (add_quest_note_from_sreg, ":q", 1, s63, 0),
          (try_begin,),
            (eq, ":state", coop_quest_succeeded),
            (succeed_quest, ":q"),
            (add_quest_note_from_sreg, ":q", 7, "@This quest has been successfully completed. Talk to {s59} to claim your reward.", 0),
          (else_try,),
            (eq, ":state", coop_quest_failed),
            (fail_quest, ":q"),
            (add_quest_note_from_sreg, ":q", 7, "@This quest has failed. Talk to {s59} to explain the situation.", 0),
          (else_try,),
            (eq, ":state", coop_quest_concluded),
            (conclude_quest, ":q"),
            (add_quest_note_from_sreg, ":q", 7, "@This quest has been concluded. Talk to {s59} to finish it.", 0),
          (else_try,),
            (gt, ":days", 0),
            (assign, reg0, ":days"),
            (add_quest_note_from_sreg, ":q", 7, "@You have {reg0} days to finish this quest.", 0),
          (try_end,),
        (try_end,),
      (try_end,),
    (try_end,),
    (set_show_messages, 1),
  ]),

  # Gunluk: bitmis gorevin yeniden verilme suresi her oyuncuda ayri azalir (Native tetik yalniz motordakini azaltir).
  ("coop_quest_daily", [
    (store_add, ":end", "trp_coop_player_00", coop_max_players),
    (try_for_range, ":pt", "trp_coop_player_00", ":end"),
    ] + _record(":pt") + [
      (store_add, ":left", ":base", slot_quest_dont_give_again_remaining_days),
      (store_add, ":state", ":base", slot_quest_coop_rec_state),
      (try_for_range, ":q", all_quests_begin, all_quests_end),
        (quest_slot_ge, ":q", ":left", 1),
        (quest_slot_eq, ":q", ":state", coop_quest_none),
        (quest_get_slot, ":days", ":q", ":left"),
        (val_sub, ":days", 1),
        (quest_set_slot, ":q", ":left", ":days"),
      (try_end,),
    (try_end,),
  ]),
]

# -*- coding: utf-8 -*-
# Diplomacy 4.litdum Reloaded! co-op staff and elite recruit module (Python 2.7).
# Append-only slots (2400..2415 on troop) and server-authoritative economy guards.

from header_common import *
from header_operations import *
from header_game_menus import *
from header_dialogs import *
from ID_factions import *
from ID_troops import *

# Per-player persistent state stored in free troop slots (2400..2415).
slot_troop_coop_litdum_treasury   = 2400
slot_troop_coop_litdum_tax_rate   = 2401  # 75=low, 100=normal, 125=high
slot_troop_coop_litdum_chamb      = 2402  # 1=Chamberlain hired
slot_troop_coop_litdum_constable  = 2403  # 1=Constable hired
slot_troop_coop_litdum_chancellor = 2404  # 1=Chancellor hired
slot_troop_coop_litdum_patrols    = 2405  # 0..3 active patrols
slot_troop_coop_litdum_envoy_hr   = 2406  # last diplomatic envoy timestamp (hours)

# Balance constants matching config/litdum_pack.json (SSOT).
LITDUM_MAX_TREASURY    = 1000000
LITDUM_MAX_TRANSFER    = 100000
LITDUM_APPOINT_COST    = 500
LITDUM_TRAIN_COST      = 600
LITDUM_TRAIN_BATCH     = 5
LITDUM_ELITE_COST      = 1200
LITDUM_PATROL_COST     = 800
LITDUM_MAX_PATROLS     = 3
LITDUM_ENVOY_COST      = 1000
LITDUM_ENVOY_GAIN      = 8
LITDUM_ENVOY_COOLDOWN  = 24
LITDUM_TAX_LOW         = 75
LITDUM_TAX_NORMAL      = 100
LITDUM_TAX_HIGH        = 125

coop_litdum_strings = [
  ("litdum_staff_ready", "Staff appointed."),
  ("litdum_staff_already", "That officer is already appointed."),
  ("litdum_need_staff", "Appoint that officer first."),
  ("litdum_not_enough_gold", "Not enough denars."),
  ("litdum_treasury_cap", "Treasury limit reached."),
  ("litdum_treasury_empty", "Treasury does not hold that amount."),
  ("litdum_party_full", "Not enough space in your party."),
  ("litdum_patrol_cap", "Maximum active patrols already deployed."),
  ("litdum_envoy_cooldown", "Your envoy is still traveling."),
  ("litdum_envoy_sent", "Diplomatic gift delivered (+8 relation)."),
  ("litdum_tax_updated", "Tax rate updated."),
  ("litdum_recruits_added", "Recruits joined your party."),
]

coop_litdum_scripts = [
  # script_coop_litdum_appoint_staff(actor_troop, staff_slot) -> reg0: 1=ok, 0=fail
  ("coop_litdum_appoint_staff", [
    (store_script_param, ":actor", 1),
    (store_script_param, ":staff_slot", 2),
    (assign, reg0, 0),
    (try_begin),
      (neg|is_between, ":staff_slot", slot_troop_coop_litdum_chamb, slot_troop_coop_litdum_chancellor + 1),
    (else_try),
      (troop_slot_ge, ":actor", ":staff_slot", 1),
      (display_message, "str_litdum_staff_already"),
    (else_try),
      (store_troop_gold, ":gold", ":actor"),
      (lt, ":gold", LITDUM_APPOINT_COST),
      (display_message, "str_litdum_not_enough_gold"),
    (else_try),
      (troop_remove_gold, ":actor", LITDUM_APPOINT_COST),
      (troop_set_slot, ":actor", ":staff_slot", 1),
      (try_begin),
        (troop_slot_eq, ":actor", slot_troop_coop_litdum_tax_rate, 0),
        (troop_set_slot, ":actor", slot_troop_coop_litdum_tax_rate, LITDUM_TAX_NORMAL),
      (try_end),
      (display_message, "str_litdum_staff_ready"),
      (assign, reg0, 1),
    (try_end),
  ]),

  # script_coop_litdum_treasury_deposit(actor_troop, amount) -> reg0: 1=ok, 0=fail
  ("coop_litdum_treasury_deposit", [
    (store_script_param, ":actor", 1),
    (store_script_param, ":amount", 2),
    (assign, reg0, 0),
    (val_clamp, ":amount", 0, LITDUM_MAX_TRANSFER + 1),
    (try_begin),
      (le, ":amount", 0),
    (else_try),
      (neg|troop_slot_ge, ":actor", slot_troop_coop_litdum_chamb, 1),
      (display_message, "str_litdum_need_staff"),
    (else_try),
      (store_troop_gold, ":gold", ":actor"),
      (lt, ":gold", ":amount"),
      (display_message, "str_litdum_not_enough_gold"),
    (else_try),
      (troop_get_slot, ":balance", ":actor", slot_troop_coop_litdum_treasury),
      (store_add, ":next", ":balance", ":amount"),
      (gt, ":next", LITDUM_MAX_TREASURY),
      (display_message, "str_litdum_treasury_cap"),
    (else_try),
      (troop_remove_gold, ":actor", ":amount"),
      (troop_set_slot, ":actor", slot_troop_coop_litdum_treasury, ":next"),
      (assign, reg0, 1),
    (try_end),
  ]),

  # script_coop_litdum_treasury_withdraw(actor_troop, amount) -> reg0: 1=ok, 0=fail
  ("coop_litdum_treasury_withdraw", [
    (store_script_param, ":actor", 1),
    (store_script_param, ":amount", 2),
    (assign, reg0, 0),
    (val_clamp, ":amount", 0, LITDUM_MAX_TRANSFER + 1),
    (try_begin),
      (le, ":amount", 0),
    (else_try),
      (neg|troop_slot_ge, ":actor", slot_troop_coop_litdum_chamb, 1),
      (display_message, "str_litdum_need_staff"),
    (else_try),
      (troop_get_slot, ":balance", ":actor", slot_troop_coop_litdum_treasury),
      (lt, ":balance", ":amount"),
      (display_message, "str_litdum_treasury_empty"),
    (else_try),
      (store_sub, ":next", ":balance", ":amount"),
      (troop_set_slot, ":actor", slot_troop_coop_litdum_treasury, ":next"),
      (troop_add_gold, ":actor", ":amount"),
      (assign, reg0, 1),
    (try_end),
  ]),

  # script_coop_litdum_cycle_tax(actor_troop) -> reg0: new tax rate
  ("coop_litdum_cycle_tax", [
    (store_script_param, ":actor", 1),
    (assign, reg0, 0),
    (try_begin),
      (neg|troop_slot_ge, ":actor", slot_troop_coop_litdum_chamb, 1),
      (display_message, "str_litdum_need_staff"),
    (else_try),
      (troop_get_slot, ":cur", ":actor", slot_troop_coop_litdum_tax_rate),
      (try_begin),
        (eq, ":cur", LITDUM_TAX_LOW),
        (assign, ":next", LITDUM_TAX_NORMAL),
      (else_try),
        (eq, ":cur", LITDUM_TAX_HIGH),
        (assign, ":next", LITDUM_TAX_LOW),
      (else_try),
        (assign, ":next", LITDUM_TAX_HIGH),
      (try_end),
      (troop_set_slot, ":actor", slot_troop_coop_litdum_tax_rate, ":next"),
      (display_message, "str_litdum_tax_updated"),
      (assign, reg0, ":next"),
    (try_end),
  ]),

  # script_coop_litdum_recruit(actor_troop, target_party, troop_id, count, cost)
  ("coop_litdum_recruit", [
    (store_script_param, ":actor", 1),
    (store_script_param, ":party", 2),
    (store_script_param, ":troop_id", 3),
    (store_script_param, ":count", 4),
    (store_script_param, ":cost", 5),
    (assign, reg0, 0),
    (val_clamp, ":count", 0, 20),
    (try_begin),
      (le, ":count", 0),
    (else_try),
      (neg|troop_slot_ge, ":actor", slot_troop_coop_litdum_constable, 1),
      (display_message, "str_litdum_need_staff"),
    (else_try),
      (party_get_free_companions_capacity, ":cap", ":party"),
      (lt, ":cap", ":count"),
      (display_message, "str_litdum_party_full"),
    (else_try),
      (store_troop_gold, ":gold", ":actor"),
      (lt, ":gold", ":cost"),
      (display_message, "str_litdum_not_enough_gold"),
    (else_try),
      (troop_remove_gold, ":actor", ":cost"),
      (party_add_members, ":party", ":troop_id", ":count"),
      (display_message, "str_litdum_recruits_added"),
      (assign, reg0, 1),
    (try_end),
  ]),

  # script_coop_litdum_dispatch_patrol(actor_troop) -> reg0: 1=ok, 0=fail
  ("coop_litdum_dispatch_patrol", [
    (store_script_param, ":actor", 1),
    (assign, reg0, 0),
    (troop_get_slot, ":patrols", ":actor", slot_troop_coop_litdum_patrols),
    (try_begin),
      (neg|troop_slot_ge, ":actor", slot_troop_coop_litdum_constable, 1),
      (display_message, "str_litdum_need_staff"),
    (else_try),
      (ge, ":patrols", LITDUM_MAX_PATROLS),
      (display_message, "str_litdum_patrol_cap"),
    (else_try),
      (store_troop_gold, ":gold", ":actor"),
      (lt, ":gold", LITDUM_PATROL_COST),
      (display_message, "str_litdum_not_enough_gold"),
    (else_try),
      (troop_remove_gold, ":actor", LITDUM_PATROL_COST),
      (val_add, ":patrols", 1),
      (troop_set_slot, ":actor", slot_troop_coop_litdum_patrols, ":patrols"),
      (assign, reg0, 1),
    (try_end),
  ]),

  # script_coop_litdum_send_envoy(actor_troop, target_faction) -> reg0: 1=ok, 0=fail
  ("coop_litdum_send_envoy", [
    (store_script_param, ":actor", 1),
    (store_script_param, ":fac", 2),
    (assign, reg0, 0),
    (store_current_hours, ":now"),
    (troop_get_slot, ":last", ":actor", slot_troop_coop_litdum_envoy_hr),
    (store_sub, ":elapsed", ":now", ":last"),
    (try_begin),
      (neg|troop_slot_ge, ":actor", slot_troop_coop_litdum_chancellor, 1),
      (display_message, "str_litdum_need_staff"),
    (else_try),
      (gt, ":last", 0),
      (lt, ":elapsed", LITDUM_ENVOY_COOLDOWN),
      (display_message, "str_litdum_envoy_cooldown"),
    (else_try),
      (store_troop_gold, ":gold", ":actor"),
      (lt, ":gold", LITDUM_ENVOY_COST),
      (display_message, "str_litdum_not_enough_gold"),
    (else_try),
      (troop_remove_gold, ":actor", LITDUM_ENVOY_COST),
      (store_relation, ":rel", ":fac", "fac_player_supporters_faction"),
      (val_add, ":rel", LITDUM_ENVOY_GAIN),
      (val_clamp, ":rel", -100, 101),
      (set_relation, ":fac", "fac_player_supporters_faction", ":rel"),
      (troop_set_slot, ":actor", slot_troop_coop_litdum_envoy_hr, ":now"),
      (display_message, "str_litdum_envoy_sent"),
      (assign, reg0, 1),
    (try_end),
  ]),
]

coop_litdum_menus = [
  ("coop_litdum_hub", 0,
   "Litdum Hall: Treasury {reg1} denars | Tax {reg2}% | Patrols {reg3}/3.",
   "none",
   [
     (troop_get_slot, reg1, "trp_player", slot_troop_coop_litdum_treasury),
     (troop_get_slot, reg2, "trp_player", slot_troop_coop_litdum_tax_rate),
     (try_begin),
       (eq, reg2, 0),
       (assign, reg2, LITDUM_TAX_NORMAL),
     (try_end),
     (troop_get_slot, reg3, "trp_player", slot_troop_coop_litdum_patrols),
   ],
   [
     ("litdum_open_chamb", [], "Chamberlain (Treasury & Taxes).",
      [(jump_to_menu, "mnu_coop_litdum_chamberlain")]),
     ("litdum_open_const", [], "Constable (Recruits & Patrols).",
      [(jump_to_menu, "mnu_coop_litdum_constable")]),
     ("litdum_open_chanc", [], "Chancellor (Diplomacy & Envoys).",
      [(jump_to_menu, "mnu_coop_litdum_chancellor")]),
     ("litdum_back", [], "Back to camp.", [(jump_to_menu, "mnu_camp")]),
   ]),

  ("coop_litdum_chamberlain", 0,
   "Chamberlain Aubrey de Vere manages your treasury ({reg1} denars, tax {reg2}%).",
   "none",
   [
     (troop_get_slot, reg1, "trp_player", slot_troop_coop_litdum_treasury),
     (troop_get_slot, reg2, "trp_player", slot_troop_coop_litdum_tax_rate),
     (try_begin), (eq, reg2, 0), (assign, reg2, LITDUM_TAX_NORMAL), (try_end),
   ],
   [
     ("chamb_hire", [(neg|troop_slot_ge, "trp_player", slot_troop_coop_litdum_chamb, 1)],
      "Appoint Chamberlain (500 denars).",
      [(call_script, "script_coop_litdum_appoint_staff", "trp_player", slot_troop_coop_litdum_chamb)]),
     ("chamb_dep_1k", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chamb, 1)],
      "Deposit 1,000 denars.",
      [(call_script, "script_coop_litdum_treasury_deposit", "trp_player", 1000)]),
     ("chamb_dep_5k", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chamb, 1)],
      "Deposit 5,000 denars.",
      [(call_script, "script_coop_litdum_treasury_deposit", "trp_player", 5000)]),
     ("chamb_wd_1k", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chamb, 1)],
      "Withdraw 1,000 denars.",
      [(call_script, "script_coop_litdum_treasury_withdraw", "trp_player", 1000)]),
     ("chamb_wd_5k", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chamb, 1)],
      "Withdraw 5,000 denars.",
      [(call_script, "script_coop_litdum_treasury_withdraw", "trp_player", 5000)]),
     ("chamb_tax", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chamb, 1)],
      "Cycle tax rate (75% / 100% / 125%).",
      [(call_script, "script_coop_litdum_cycle_tax", "trp_player")]),
     ("chamb_back", [], "Back.", [(jump_to_menu, "mnu_coop_litdum_hub")]),
   ]),

  ("coop_litdum_constable", 0,
   "Constable Miles de Gloucester trains your forces (active patrols: {reg3}/3).",
   "none",
   [(troop_get_slot, reg3, "trp_player", slot_troop_coop_litdum_patrols)],
   [
     ("const_hire", [(neg|troop_slot_ge, "trp_player", slot_troop_coop_litdum_constable, 1)],
      "Appoint Constable (500 denars).",
      [(call_script, "script_coop_litdum_appoint_staff", "trp_player", slot_troop_coop_litdum_constable)]),
     ("const_rec_fol", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_constable, 1)],
      "Recruit 5 Camp Followers (600 denars).",
      [(call_script, "script_coop_litdum_recruit", "trp_player", "p_main_party", "trp_litdum_camp_follower", LITDUM_TRAIN_BATCH, LITDUM_TRAIN_COST)]),
     ("const_rec_valk", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_constable, 1)],
      "Recruit 1 Valkyrie (1,200 denars).",
      [(call_script, "script_coop_litdum_recruit", "trp_player", "p_main_party", "trp_litdum_camp_valkyrie", 1, LITDUM_ELITE_COST)]),
     ("const_rec_shdw", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_constable, 1)],
      "Recruit 1 Shadowkiller (1,200 denars).",
      [(call_script, "script_coop_litdum_recruit", "trp_player", "p_main_party", "trp_litdum_camp_shadowkiller", 1, LITDUM_ELITE_COST)]),
     ("const_rec_wm", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_constable, 1)],
      "Recruit 1 Warmaiden (1,200 denars).",
      [(call_script, "script_coop_litdum_recruit", "trp_player", "p_main_party", "trp_litdum_camp_warmaiden", 1, LITDUM_ELITE_COST)]),
     ("const_patrol", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_constable, 1)],
      "Dispatch patrol (800 denars).",
      [(call_script, "script_coop_litdum_dispatch_patrol", "trp_player")]),
     ("const_back", [], "Back.", [(jump_to_menu, "mnu_coop_litdum_hub")]),
   ]),

  ("coop_litdum_chancellor", 0,
   "Chancellor Herfast handles diplomatic gifts (1,000 denars, 24h cooldown).",
   "none",
   [],
   [
     ("chanc_hire", [(neg|troop_slot_ge, "trp_player", slot_troop_coop_litdum_chancellor, 1)],
      "Appoint Chancellor (500 denars).",
      [(call_script, "script_coop_litdum_appoint_staff", "trp_player", slot_troop_coop_litdum_chancellor)]),
     ("chanc_swad", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chancellor, 1)],
      "Send envoy to Swadia (+8 rel, 1,000 denars).",
      [(call_script, "script_coop_litdum_send_envoy", "trp_player", "fac_kingdom_1")]),
     ("chanc_vaeg", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chancellor, 1)],
      "Send envoy to Vaegirs (+8 rel, 1,000 denars).",
      [(call_script, "script_coop_litdum_send_envoy", "trp_player", "fac_kingdom_2")]),
     ("chanc_kher", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chancellor, 1)],
      "Send envoy to Khergits (+8 rel, 1,000 denars).",
      [(call_script, "script_coop_litdum_send_envoy", "trp_player", "fac_kingdom_3")]),
     ("chanc_nord", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chancellor, 1)],
      "Send envoy to Nords (+8 rel, 1,000 denars).",
      [(call_script, "script_coop_litdum_send_envoy", "trp_player", "fac_kingdom_4")]),
     ("chanc_rhod", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chancellor, 1)],
      "Send envoy to Rhodoks (+8 rel, 1,000 denars).",
      [(call_script, "script_coop_litdum_send_envoy", "trp_player", "fac_kingdom_5")]),
     ("chanc_sarr", [(troop_slot_ge, "trp_player", slot_troop_coop_litdum_chancellor, 1)],
      "Send envoy to Sarranids (+8 rel, 1,000 denars).",
      [(call_script, "script_coop_litdum_send_envoy", "trp_player", "fac_kingdom_6")]),
     ("chanc_back", [], "Back.", [(jump_to_menu, "mnu_coop_litdum_hub")]),
   ]),
]

def get_coop_litdum_dialogs():
  """Build dialogs lazily so process_strings/process_init succeed before ID_troops updates."""
  import ID_troops as _id_troops
  if not hasattr(_id_troops, "trp_litdum_chamberlain"):
    return []
  chamb = _id_troops.trp_litdum_chamberlain
  const = _id_troops.trp_litdum_constable
  chanc = _id_troops.trp_litdum_chancellor
  return [
    [chamb, "start", [],
     "My lord, I keep your treasury ledgers and tax rates in order.", "litdum_chamb_menu", []],
    [chamb|plyr, "litdum_chamb_menu", [],
     "Open the treasury hall.", "close_window", [(jump_to_menu, "mnu_coop_litdum_chamberlain")]],
    [const, "start", [],
     "Commander, your recruits and patrols await your orders.", "litdum_const_menu", []],
    [const|plyr, "litdum_const_menu", [],
     "Inspect the garrison hall.", "close_window", [(jump_to_menu, "mnu_coop_litdum_constable")]],
    [chanc, "start", [],
     "Your grace, our envoys stand ready to carry your seal.", "litdum_chanc_menu", []],
    [chanc|plyr, "litdum_chanc_menu", [],
     "Review diplomatic options.", "close_window", [(jump_to_menu, "mnu_coop_litdum_chancellor")]],
  ]

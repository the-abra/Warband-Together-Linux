# -*- coding: utf-8 -*-
# Warband Co-op Campaign - v41, oyuncunun kendi olaylari.
#
# Native bircok isi tek oyuncu icin zaman tetiginde yapar: davet, mareslin cagrisi, sozlesme bitisi, yoldasin donusu,
# izlenen casus... Bu tetikler kampanya sunucusunda ya kapaliydi ya da bos trp_player / p_main_party ile calisiyordu.
# Burada ayni Native satirlari derlemede menu koprusunden gecirilir (coop_life_K) ve her cevrimici oyuncu adina calisir.
# Actiklari menu ve konusmalar oyuncunun kendi kuyruguna girer (parti slotlari 2060..), oyuncu serbest kalinca acilir.
from header_common import *
from header_operations import *
from header_parties import *
from module_constants import *
from module_coop_constants import *

_PP = "$g_coop_dlg_pp"
_PT = "$g_coop_dlg_pt"

# Menus that Native opens by itself. All of them go through the menu bridge.
NOTE_MENUS = """notification_truce_expired notification_casus_belli_expired notification_lord_defects
notification_treason_indictment notification_war_declared notification_peace_declared notification_faction_defeated
notification_one_faction_left notification_oath_renounced_faction_defeated notification_troop_left_players_faction
notification_troop_joined_players_faction notification_relieved_as_marshal notification_player_faction_political_issue_resolved
notification_player_faction_political_issue_resolved_for_player notification_feast_quest_expired
notification_player_kingdom_holds_feast notification_player_feast_in_progress notification_lady_requests_visit
notification_player_wedding_day notification_court_lost notification_player_should_consult question_peace_offer
invite_player_to_faction invite_player_to_faction_without_center oath_fulfilled kingdom_army_quest_report_to_army
kingdom_army_quest_messenger kingdom_army_follow_failed requested_castle_granted_to_player requested_castle_granted_to_another
notification_rebels_switched_to_faction notification_player_faction_active notification_player_faction_deactive""".split()

FAST = 0 # twice in an hour of the campaign


def _ops(block):
  return [(o,) if not isinstance(o, (tuple, list)) else o for o in block]


def _flat(block):
  for o in _ops(block):
    if isinstance(o, tuple):
      yield o


def _find(blocks, *marks):
  """The one Native trigger that holds all these lines."""
  found = [b for b in blocks if all(any(tuple(o) == m for o in _flat(b)) for m in marks)]
  assert len(found) == 1, (len(found), marks)
  return found[0]


_MOVE_HERD = (quest_get_slot, ":target_party", "qst_move_cattle_herd", slot_quest_target_party)


def _both(*blocks):
  """Several pieces of work in one row. None of them stops the next."""
  return [o for block in blocks for o in [(try_begin,)] + _clean(block) + [(try_end,)]]


_SKIP = (multiplayer_is_campaign, multiplayer_is_server, map_free)


def _clean(block):
  return [o for o in _ops(block) if (o[0] & 0x0fffffff) not in _SKIP]


def _own_companions(block):
  """Every player goes through his own companions, wherever they are."""
  out = []
  for o in block:
    out.append(o)
    if tuple(o) == (try_for_range, ":npc", companions_begin, companions_end):
      out += [(party_get_slot, ":coop_uid", _PP, slot_party_coop_owner_uid),
              (troop_slot_eq, ":npc", slot_troop_coop_owner_uid, ":coop_uid")]
  return out


def _without(block, *lines):
  out = [o for o in block if tuple(o) not in lines]
  assert len(out) == len(block) - len(lines), lines
  return out


_cache = {}


def _own_menu(name):
  import module_coop_v41
  return module_coop_v41._OWN_MENU[name]


def life_blocks():
  """[(hours between two runs, Native lines)]"""
  if "life" in _cache:
    return _cache["life"]
  from module_simple_triggers import simple_triggers
  from module_triggers import triggers
  simple = [t[1] for t in simple_triggers]
  timed = [_ops(t[3]) + _ops(t[4]) for t in triggers]
  active = lambda q: (check_quest_active, q)
  rows = [
    # A mercenary contract that ends.
    (24, _find(simple, (jump_to_menu, "mnu_oath_fulfilled"))),
    # Kings ask free men to join them.
    (32, _find(simple, (jump_to_menu, "mnu_invite_player_to_faction"))),
    # The marshal calls, gives work on the way and loses patience.
    (2, _not_himself(_find(simple, (jump_to_menu, "mnu_kingdom_army_quest_report_to_army")))),
    (3, _find(simple, (jump_to_menu, "mnu_kingdom_army_quest_messenger"))),
    (1, _find(simple, active("qst_scout_waypoints"), (assign, "$qst_scout_waypoints_wp_1_visited", 1))),
    # A school in his village.
    (30 * 24, _find(simple, (party_slot_eq, ":cur_village", slot_center_has_school, 1))),
    # His court.
    (3, _court(_find(simple, (is_between, "$g_player_court", centers_begin, centers_end), (try_for_parties, ":bandit_party")))),
    # Ladies who wait for a visit.
    (24, _find(simple, (assign, ":longest_time_without_visit", 120))),
    # Prisoners who took service and leave at night. The soldiers of kingdoms the player fights.
    (6, _find(simple, (gt, "$g_prisoner_recruit_size", 0), (is_currently_night,))),
    # Companions who come back, leave, complain or remember their home.
    (1, _companions_talk(_find(simple, (gt, "$npc_to_rejoin_party", 0)))),
    (24, _own_companions(_without(_ops(_find(timed, (assign, "$npc_to_rejoin_party", ":npc"))),
                                  (neg|troop_slot_ge, ":npc", slot_troop_coop_owner_uid, 1)))),
    # Quests that go on on the map.
    # v63: the herds with it, each player has his own errand. (One row, so that no script changes its number.)
    (FAST, _both(_find(timed, active("qst_incriminate_loyal_commander")),
                 _find(simple, active("qst_move_cattle_herd"), _MOVE_HERD),
                 [o if tuple(o)[:2] != (call_script, "script_remove_cattles_if_herd_is_close_to_party") else (call_script, "script_coop_herd_arrives") + tuple(o)[2:]
                  for o in _ops(_find(simple, active("qst_deliver_cattle"), active("qst_deliver_cattle_to_army")))],
                 [active("qst_move_cattle_herd"), (neg|check_quest_succeeded, "qst_move_cattle_herd"), (neg|check_quest_failed, "qst_move_cattle_herd"),
                  _MOVE_HERD, (neg|party_is_active, ":target_party"), (call_script, "script_fail_quest", "qst_move_cattle_herd")])),
    (FAST, _find(timed, active("qst_bring_back_runaway_serfs"), (ge, ":sum_removed", 3))),
    (FAST, _find(timed, active("qst_follow_spy"), (assign, ":abort_meeting", 0))),
    (FAST, _find(timed, active("qst_escort_merchant_caravan"), (eq, "$escort_merchant_caravan_mode", 1))),
    (FAST, _find(timed, active("qst_escort_merchant_caravan"), (eq, "$escort_merchant_caravan_mode", 0))),
    (FAST, _find(timed, active("qst_escort_merchant_caravan"), (neg|party_is_active, ":quest_target_party"))),
    (1, _find(timed, active("qst_kidnapped_girl"), (party_is_in_any_town, ":quest_target_party"))),
    # Days at the head of the army, and the time in which nobody asks him again.
    (24, [(try_begin), (is_between, "$players_kingdom", kingdoms_begin, kingdoms_end), (faction_slot_eq, "$players_kingdom", slot_faction_marshall, "trp_player"),
          (neg|faction_slot_eq, "$players_kingdom", slot_faction_leader, "trp_player"), (val_add, "$g_player_days_as_marshal", 1),
          (else_try), (assign, "$g_player_days_as_marshal", 0), (try_end),
          (try_begin), (gt, "$g_dont_give_marshalship_to_player_days", 0), (val_sub, "$g_dont_give_marshalship_to_player_days", 1), (try_end),
          (try_begin), (gt, "$g_dont_give_fief_to_player_days", 0), (val_sub, "$g_dont_give_fief_to_player_days", 1), (try_end)]),
    # A feast he prepares, a wedding she waits for: decide_faction_ai of Native looks at the quests of its one player.
    (1, [(assign, ":place", 0),
         (try_begin), active("qst_organize_feast"), (quest_get_slot, ":place", "qst_organize_feast", slot_quest_target_center), (val_add, ":place", 1), (try_end),
         (party_set_slot, "p_main_party", slot_party_coop_feast_at, ":place"),
         (assign, ":groom", 0),
         (try_begin), active("qst_wed_betrothed_female"), (quest_get_slot, ":groom", "qst_wed_betrothed_female", slot_quest_giver_troop), (try_end),
         (party_set_slot, "p_main_party", slot_party_coop_wed_with, ":groom")]),
    # The throne of his claimant is gone without him.
    (24, _both([active("qst_rebel_against_kingdom"), (le, "$supported_pretender", 0),
          (quest_get_slot, ":claimant", "qst_rebel_against_kingdom", slot_quest_giver_troop),
          (neg|troop_slot_eq, ":claimant", slot_troop_occupation, slto_kingdom_hero),
          (call_script, "script_abort_quest", "qst_rebel_against_kingdom", 0)],
      # v63: the thieves he was asked to beat come back every night until it is done, for every player who was asked.
      [active("qst_deal_with_night_bandits"), (neg|check_quest_succeeded, "qst_deal_with_night_bandits"),
       (quest_get_slot, ":town", "qst_deal_with_night_bandits", slot_quest_target_center),
       (is_between, ":town", centers_begin, centers_end), (party_slot_eq, ":town", slot_center_has_bandits, 0),
       (party_set_slot, ":town", slot_center_has_bandits, "trp_bandit")],
      # Peace: nobody can take prisoners from that kingdom any more. Native looks at the kingdom of its one player.
      *[[active(q), (neg|check_quest_succeeded, q), (quest_get_slot, ":foe", q, slot_quest_target_faction),
         (is_between, ":foe", kingdoms_begin, kingdoms_end),
         (quest_get_slot, ":giver", q, slot_quest_giver_troop), (is_between, ":giver", active_npcs_begin, active_npcs_end),
         (store_troop_faction, ":own", ":giver"), (is_between, ":own", kingdoms_begin, kingdoms_end),
         (store_relation, ":relation", ":own", ":foe"), (ge, ":relation", 0),
         (call_script, "script_cancel_quest", q)] for q in ("qst_capture_prisoners", "qst_capture_enemy_hero")])),
    # The lady is home: she speaks to him once.
    (1, [active("qst_escort_lady"), (quest_get_slot, ":goal", "qst_escort_lady", slot_quest_target_center),
         (store_distance_to_party_from_party, ":left", "p_main_party", ":goal"), (le, ":left", 2),
         (quest_get_slot, ":lady", "qst_escort_lady", slot_quest_object_troop), (gt, ":lady", 0), (val_add, ":lady", coop_note_talk),
         (call_script, "script_coop_note_push", "p_main_party", ":lady", ":goal", tc_entering_center_quest_talk)]),
    # A dark alley near the lord who asked for it.
    (3, [active("qst_kill_local_merchant"), (quest_slot_eq, "qst_kill_local_merchant", slot_quest_current_state, 0),
         (quest_get_slot, ":town", "qst_kill_local_merchant", slot_quest_giver_center),
         (store_distance_to_party_from_party, ":left", "p_main_party", ":town"), (le, ":left", 3),
         (quest_set_slot, "qst_kill_local_merchant", slot_quest_current_state, 1),
         (call_script, "script_coop_note_push", "p_main_party", _own_menu("coop_alley") + 1, 0, 0)]),
    # The caravan he promised to protect.
    (FAST, _caravan(_find(simple, (eq, "$caravan_escort_state", 1), (assign, "$talk_context", tc_party_encounter)))),
    (4, _find(timed, (eq, "$caravan_escort_state", 1), (assign, "$caravan_escort_state", 0))),
    # Bandits somebody else has beaten, and those he has beaten himself.
    (1, _find(timed, active("qst_troublesome_bandits"), (neg|check_quest_failed, "qst_troublesome_bandits"))),
    (1, _find(timed, active("qst_troublesome_bandits"), (neg|check_quest_succeeded, "qst_troublesome_bandits"))),
    (1, _find(timed, active("qst_track_down_bandits"), (assign, ":spot_range", 8))),
  ]
  _cache["life"] = [(hours, _clean(block)) for hours, block in rows]
  return _cache["life"]


def _not_himself(block):
  """v46: in Native the player is troop 0 and "marshal > 0" leaves him out. Here a player who is marshal called himself."""
  block, mark = _ops(block), (gt, ":faction_marshall", 0)
  at = [tuple(o) for o in block].index(mark) + 1
  first = [tuple(o) for o in block].index((is_between, "$players_kingdom", kingdoms_begin, kingdoms_end)) + 1
  drop = []
  for quest in ("qst_report_to_army", "qst_follow_army"):
    drop += [(try_begin), (check_quest_active, quest), (quest_slot_eq, quest, slot_quest_giver_troop, "trp_player"),
             (call_script, "script_abort_quest", quest, 0), (try_end)]
  return block[:first] + drop + block[first:at] + [(neq, ":faction_marshall", "trp_player")] + block[at:]


def _court(block):
  """The same trigger moves the bandits of the world, that part stays where it is."""
  block = _ops(block)
  return block[:[tuple(o) for o in block].index((try_for_parties, ":bandit_party"))]


def _caravan(block):
  """The leader speaks as soon as the town is in sight. Until then the caravan keeps its goal (slot on the caravan)."""
  return [
    (eq, "$caravan_escort_state", 1),
    (party_is_active, "$caravan_escort_party_id"),
    (store_add, ":goal", "$caravan_escort_destination_town", 1),
    (party_set_slot, "$caravan_escort_party_id", slot_party_coop_escort_goal, ":goal"),
    (store_distance_to_party_from_party, ":left", "$caravan_escort_destination_town", "$caravan_escort_party_id"),
    (lt, ":left", 2),
    (store_distance_to_party_from_party, ":near", "p_main_party", "$caravan_escort_party_id"),
    (lt, ":near", 5),
    (call_script, "script_coop_note_party", "$caravan_escort_party_id"),
  ]


def _companions_talk(block):
  """Native starts a pretender's part in the same trigger: there he is a soldier of the player. Here he is not (coop_rebel_*)."""
  block = _ops(block)
  first = [tuple(o) for o in block].index((check_quest_active, "qst_rebel_against_kingdom"))
  assert tuple(block[first - 1]) == (try_begin,)
  return block[:first - 1]


# ---- one-time events, written in Native lines and run for one player
def event_blocks():
  """mnu_total_victory without its windows. $g_coop_v_meta: record of the battle, $g_coop_v_n parties, $g_coop_v_side won,
  $g_coop_v_first: he did most of the fighting, $g_coop_v_pct: his part of it."""
  foes = [
    (try_for_range, ":coop_i", 0, "$g_coop_v_n"),
      (store_add, ":coop_field", slot_battle_meta_parties_begin, ":coop_i"),
      (party_get_slot, ":foe", "$g_coop_v_meta", ":coop_field"),
      (gt, ":foe", 0), (party_is_active, ":foe"),
      (neg|party_slot_eq, ":foe", slot_party_coop_battle_side, "$g_coop_v_side"),
      (store_add, ":coop_end", "p_coop_player_00", coop_max_players),
      (neg|is_between, ":foe", "p_coop_player_00", ":coop_end"),
      (neg|is_between, ":foe", centers_begin, centers_end),
  ]
  victory = foes + [
      (try_begin),
        (check_quest_active, "qst_track_down_bandits"),
        (neg|check_quest_succeeded, "qst_track_down_bandits"),
        (neg|check_quest_failed, "qst_track_down_bandits"),
        (quest_get_slot, ":wanted", "qst_track_down_bandits", slot_quest_target_party),
        (eq, ":wanted", ":foe"),
        (call_script, "script_succeed_quest", "qst_track_down_bandits"),
      (try_end),
      (assign, "$g_enemy_party", ":foe"),
      (call_script, "script_event_player_defeated_enemy_party", ":foe"),
      (try_begin),
        (eq, "$g_coop_v_first", 1), # the world remembers a battle once
        (call_script, "script_battle_political_consequences", ":foe", "p_main_party"),
      (try_end),
      (party_get_num_companion_stacks, ":n", ":foe"), (gt, ":n", 0),
      (party_stack_get_troop_id, ":leader", ":foe", 0),
      (is_between, ":leader", active_npcs_begin, active_npcs_end),
      (store_troop_faction, ":faction", ":leader"),
      (try_begin),
        (ge, "$g_coop_v_pct", 40),
        (call_script, "script_add_log_entry", logent_lord_defeated_by_player, "trp_player", -1, ":leader", ":faction"),
      (else_try),
        (gt, "$g_coop_v_foes", 1000),
        (call_script, "script_get_closest_center", "p_main_party"),
        (call_script, "script_add_log_entry", logent_player_participated_in_major_battle, "trp_player", reg0, -1, ":faction"),
      (try_end),
    (try_end),
    (call_script, "script_post_battle_personality_clash_check"),
    (try_begin),
      (gt, "$g_coop_v_friend", 0), # he came to help this lord
      (party_is_active, "$g_coop_v_friend"),
      (assign, "$g_relation_boost", "$g_coop_v_boost"),
      (store_faction_of_party, ":ally_faction", "$g_coop_v_friend"),
      (call_script, "script_change_player_relation_with_faction", ":ally_faction", "$g_coop_v_boost_faction"),
      (party_stack_get_troop_id, ":ally_leader", "$g_coop_v_friend", 0),
      (troop_is_hero, ":ally_leader"),
      (troop_get_slot, ":hero_relation", ":ally_leader", slot_troop_player_relation),
      (assign, ":rel_boost", "$g_relation_boost"),
      (try_begin), (lt, ":hero_relation", -5), (val_div, ":rel_boost", 3), (try_end),
      (call_script, "script_change_player_relation_with_troop", ":ally_leader", ":rel_boost"),
      (call_script, "script_coop_note_party_as", "$g_coop_v_friend", tc_ally_thanks),
    (try_end),
  ]
  # The end of mt_duel_with_lord. $g_coop_v_side: 1 = he won, $g_coop_v_friend: party of the lord.
  duel = [i for q in ("qst_duel_for_lady", "qst_duel_courtship_rival", "qst_duel_avenge_insult", "qst_denounce_lord") for i in (
    (try_begin),
      (check_quest_active, q),
      (quest_slot_eq, q, slot_quest_target_troop, "$g_coop_v_rival"),
      (neg|check_quest_succeeded, q), (neg|check_quest_failed, q),
      (try_begin), (eq, "$g_coop_v_side", 1), (call_script, "script_succeed_quest", q),
      (else_try), (call_script, "script_fail_quest", q), (try_end),
    (try_end))] + [
    (call_script, "script_coop_note_party_as", "$g_coop_v_friend", tc_after_duel),
  ]
  # Does his king like him well enough to leave him $g_coop_v_center?
  claim = [
    (assign, "$g_coop_v_side", 0),
    (faction_get_slot, ":king", "$players_kingdom", slot_faction_leader), (gt, ":king", 0),
    (eq, "$player_has_homage", 1),
    (call_script, "script_troop_get_relation_with_troop", "trp_player", ":king"), (ge, reg0, 0),
    (neg|troop_slot_ge, "trp_player", slot_troop_controversy, 25),
    (assign, "$g_coop_v_side", 1),
  ]
  # Native faction_conclude_feast for the one who gave it, at $g_coop_v_center. $g_coop_v_pct = how good it was
  feast = [
    (check_quest_active, "qst_organize_feast"), (quest_slot_eq, "qst_organize_feast", slot_quest_target_center, "$g_coop_v_center"),
    (call_script, "script_internal_politics_rate_feast_to_s9", "trp_household_possessions", 400, "$players_kingdom", 1),
    (assign, "$g_coop_v_pct", reg0), (assign, "$g_coop_v_side", 1),
    (call_script, "script_succeed_quest", "qst_organize_feast"), (call_script, "script_end_quest", "qst_organize_feast"),
  ]
  return [("victory", _clean(victory)), ("duel", _clean(duel)), ("claim", _clean(claim)), ("feast", _clean(feast))]


# Triggers of Native that keep the old, empty player busy. The copies above do their work.
def _mute(block, marks):
  off = (neg|multiplayer_is_campaign,)
  if all(any(isinstance(o, tuple) and tuple(o) == m for o in block) for m in marks) and off not in block:
    block.insert(0, off)


def silence_simple(simple_triggers):
  for t in simple_triggers:
    for marks in (((gt, "$g_prisoner_recruit_size", 0), (is_currently_night,)),
                  ((check_quest_active, "qst_scout_waypoints"), (assign, "$qst_scout_waypoints_wp_1_visited", 1)),
                  (_MOVE_HERD,), ((check_quest_active, "qst_deliver_cattle"), (check_quest_active, "qst_deliver_cattle_to_army")),
                  ((assign, ":longest_time_without_visit", 120),)):
      _mute(t[1], marks)


def silence_timed(triggers):
  for t in triggers:
    for q in ("qst_incriminate_loyal_commander", "qst_bring_back_runaway_serfs", "qst_follow_spy",
              "qst_escort_merchant_caravan", "qst_kidnapped_girl", "qst_troublesome_bandits", "qst_track_down_bandits"):
      _mute(t[3], ((check_quest_active, q),))


def _talk(state):
  import module_coop_dialogs
  return module_coop_dialogs._analyze()["states"][state]


def coop_life_scripts():
  hours = [h for h, _ in life_blocks()]
  run = []
  for k, h in enumerate(hours):
    if h == FAST:
      run += [(try_begin), (eq, ":fast", 1), (call_script, "script_cf_coop_life_%d" % k), (try_end)]
    else:
      run += [(try_begin),
              (store_div, ":a", ":now", h), (store_div, ":b", ":last", h), (gt, ":a", ":b"),
              (call_script, "script_cf_coop_life_%d" % k),
              (try_end)]
  ctx = ((slot_troop_coop_dlg_pparty, ":party", ":s1"), (slot_troop_coop_dlg_troop, 0, ":s2"),
         (slot_troop_coop_dlg_tparty, 0, ":s3"), (slot_troop_coop_dlg_ctx, tc_party_encounter, ":s4"),
         (slot_troop_coop_dlg_center, 0, ":s5"))
  begin = [i for slot, value, saved in ctx for i in (
    (troop_get_slot, saved, ":actor", slot), (troop_set_slot, ":actor", slot, value))]
  end = [(troop_set_slot, ":actor", slot, saved) for slot, value, saved in ctx]
  players_end = (store_add, ":end", "p_coop_player_00", coop_max_players)
  return [
    # ---- the queue of one player. INPUT: party, menu + 1 or coop_note_talk + troop, two values
    ("coop_note_push", [
      (store_script_param, ":party", 1),
      (store_script_param, ":what", 2),
      (store_script_param, ":one", 3),
      (store_script_param, ":two", 4),
      players_end,
      (try_begin),
        (is_between, ":party", "p_coop_player_00", ":end"),
        (party_slot_ge, ":party", slot_party_coop_owner_uid, 1),
        (assign, ":free", -1),
        (try_for_range, ":k", 0, coop_note_max),
          (eq, ":free", -1),
          (store_mul, ":slot", ":k", 3), (val_add, ":slot", slot_party_coop_note_begin),
          (try_begin),
            (party_slot_eq, ":party", ":slot", 0),
            (assign, ":free", ":slot"),
          (else_try),
            (party_slot_eq, ":party", ":slot", ":what"),
            (val_add, ":slot", 1), (party_slot_eq, ":party", ":slot", ":one"),
            (assign, ":free", -2), # he knows already that this waits
          (try_end),
        (try_end),
        (ge, ":free", 0),
        (party_set_slot, ":party", ":free", ":what"),
        (val_add, ":free", 1), (party_set_slot, ":party", ":free", ":one"),
        (val_add, ":free", 1), (party_set_slot, ":party", ":free", ":two"),
      (try_end),
    ]),

    # The step of a player opens a menu later. INPUT: menu, two values
    ("coop_note_own", [
      (store_script_param, ":menu", 1), (store_script_param, ":one", 2), (store_script_param, ":two", 3),
      (val_add, ":menu", 1),
      (call_script, "script_coop_note_push", _PP, ":menu", ":one", ":two"),
    ]),

    # The step of a player starts a talk later. INPUT: troop
    ("coop_note_talk", [
      (store_script_param_1, ":troop"),
      (try_begin),
        (gt, ":troop", 0),
        (val_add, ":troop", coop_note_talk),
        (call_script, "script_coop_note_push", _PP, ":troop", 0, 0),
      (try_end),
    ]),

    # The leader of a party on the map wants to speak with him. INPUT: party
    ("coop_note_party", [
      (store_script_param_1, ":party"),
      (try_begin),
        (party_is_active, ":party"),
        (party_get_num_companion_stacks, ":n", ":party"), (gt, ":n", 0),
        (party_stack_get_troop_id, ":troop", ":party", 0),
        (val_add, ":troop", coop_note_talk),
        (call_script, "script_coop_note_push", _PP, ":troop", ":party", 0),
      (try_end),
    ]),

    ("coop_note_party_as", [
      (store_script_param, ":party", 1), (store_script_param, ":context", 2),
      (try_begin),
        (party_is_active, ":party"),
        (party_get_num_companion_stacks, ":n", ":party"), (gt, ":n", 0),
        (party_stack_get_troop_id, ":troop", ":party", 0),
        (val_add, ":troop", coop_note_talk),
        (call_script, "script_coop_note_push", _PP, ":troop", ":party", ":context"),
      (try_end),
    ]),

    # script_add_notification_menu of the world. Who has to know? INPUT: menu, two values
    ("coop_note_world", [
      (store_script_param, ":menu", 1), (store_script_param, ":one", 2), (store_script_param, ":two", 3),
      players_end,
      (assign, ":side_a", -1), (assign, ":side_b", -1), (assign, ":all", 0),
      (try_begin),
        (this_or_next|eq, ":menu", "mnu_notification_war_declared"),
        (this_or_next|eq, ":menu", "mnu_notification_truce_expired"),
        (this_or_next|eq, ":menu", "mnu_notification_casus_belli_expired"),
        (eq, ":menu", "mnu_notification_peace_declared"),
        (assign, ":side_a", ":one"), (assign, ":side_b", ":two"),
        (eq, ":menu", "mnu_notification_casus_belli_expired"),
        (call_script, "script_faction_follows_controversial_policy", ":one", logent_policy_ruler_ignores_provocation),
      (else_try),
        (this_or_next|eq, ":menu", "mnu_notification_faction_defeated"),
        (eq, ":menu", "mnu_notification_one_faction_left"),
        (assign, ":all", 1),
      (else_try),
        (this_or_next|eq, ":menu", "mnu_notification_lord_defects"),
        (eq, ":menu", "mnu_notification_treason_indictment"),
        (assign, ":side_a", ":two"),
        (store_troop_faction, ":side_b", ":one"),
      (else_try),
        (eq, ":menu", "mnu_notification_troop_left_players_faction"),
        (assign, ":side_a", ":two"),
      (else_try),
        (eq, ":menu", "mnu_notification_border_incident"),
        (call_script, "script_coop_border_incident", ":one", ":two"),
      (try_end),
      (try_for_range, ":party", "p_coop_player_00", ":end"),
        (party_slot_ge, ":party", slot_party_coop_owner_uid, 1),
        (store_sub, ":actor", ":party", "p_coop_player_00"), (val_add, ":actor", "trp_coop_player_00"),
        (troop_get_slot, ":own", ":actor", slot_troop_coop_kingdom),
        (this_or_next|eq, ":all", 1), (gt, ":own", 0),
        (this_or_next|eq, ":all", 1), (this_or_next|eq, ":own", ":side_a"), (eq, ":own", ":side_b"),
        (store_add, ":what", ":menu", 1),
        (call_script, "script_coop_note_push", ":party", ":what", ":one", ":two"),
      (try_end),
    ]),

    # Native does this inside mnu_notification_border_incident, which nobody opens here. INPUT: village, other village or -1
    ("coop_border_incident", [
      (store_script_param, ":acting", 1), (store_script_param, ":target", 2),
      (store_faction_of_party, ":by", ":acting"),
      (str_store_party_name, s1, ":acting"),
      (assign, ":against", -1),
      (try_begin),
        (eq, ":target", -1),
        (party_get_slot, ":against", ":acting", slot_center_original_faction),
        (try_begin),
          (this_or_next|eq, ":against", ":by"),
          (neg|faction_slot_eq, ":against", slot_faction_state, sfs_active),
          (party_get_slot, ":against", ":acting", slot_center_ex_faction),
        (try_end),
        (is_between, ":against", kingdoms_begin, kingdoms_end),
        (str_store_faction_name, s3, ":by"), (str_store_faction_name, s4, ":against"),
        (faction_get_slot, ":leader", ":against", slot_faction_leader), (str_store_troop_name, s5, ":leader"),
        (str_store_string, s61, "str_local_notables_from_s1_a_village_claimed_by_the_s4_have_been_mistreated_by_their_overlords_from_the_s3_and_petition_s5_for_protection"),
        (call_script, "script_add_log_entry", logent_border_incident_subjects_mistreated, ":acting", -1, -1, ":by"),
      (else_try),
        (is_between, ":target", villages_begin, villages_end),
        (store_faction_of_party, ":against", ":target"),
        (str_store_party_name, s2, ":target"),
        (store_random_in_range, ":kind", 0, 3),
        (try_begin),
          (eq, ":kind", 0),
          (str_store_string, s61, "str_villagers_from_s1_stole_some_cattle_from_s2"),
          (call_script, "script_add_log_entry", logent_border_incident_cattle_stolen, ":acting", ":target", -1, ":by"),
        (else_try),
          (eq, ":kind", 1),
          (str_store_string, s61, "str_villagers_from_s1_abducted_a_woman_from_a_prominent_family_in_s2_to_marry_one_of_their_boys"),
          (call_script, "script_add_log_entry", logent_border_incident_bride_abducted, ":acting", ":target", -1, ":by"),
        (else_try),
          (str_store_string, s61, "str_villagers_from_s1_killed_some_farmers_from_s2_in_a_fight_over_the_diversion_of_a_stream"),
          (call_script, "script_add_log_entry", logent_border_incident_villagers_killed, ":acting", ":target", -1, ":by"),
        (try_end),
      (try_end),
      (try_begin),
        (is_between, ":against", kingdoms_begin, kingdoms_end),
        (is_between, ":by", kingdoms_begin, kingdoms_end),
        (store_add, ":slot", ":by", slot_faction_provocation_days_with_factions_begin), (val_sub, ":slot", kingdoms_begin),
        (faction_set_slot, ":against", ":slot", 30),
        (str_store_string, s61, "str_coop_life_border"),
        (try_for_players, ":player", 1),
          (player_is_active, ":player"), (player_slot_ge, ":player", slot_player_coop_state, coop_state_hello_ok),
          (call_script, "script_coop_server_notice", ":player"),
        (try_end),
      (try_end),
    ]),

    # ---- the hours of one player. INPUT: player, party, last hour, this hour, 1 = the fast ones too
    ("coop_life_step", [
      (store_script_param, ":player", 1), (store_script_param, ":party", 2),
      (store_script_param, ":last", 3), (store_script_param, ":now", 4), (store_script_param, ":fast", 5),
      (store_sub, ":actor", ":party", "p_coop_player_00"), (val_add, ":actor", "trp_coop_player_00"),
      (call_script, "script_coop_ctx_load", ":actor"),
      (try_begin),
        (eq, reg0, 1),
    ] + begin + [
        (call_script, "script_coop_dlg_ctx_enter", ":actor", 0),
        (store_faction_of_party, "$g_coop_mnu_fac", ":party"),
        (call_script, "script_coop_dlg_lua_clear"),
        (assign, "$g_coop_mnu_next", -1), (assign, "$g_coop_mnu_rest", -1),
    ] + run + [
        (call_script, "script_coop_dlg_ctx_leave", ":actor"),
        (call_script, "script_coop_ctx_save_and_diff", ":actor", ":player"),
    ] + end + [
        (call_script, "script_coop_mnu_send_notes", ":player"),
      (try_end),
    ]),

    # Runs one event for one player, online or not. INPUT: party, number of the event
    ("coop_life_event", [
      (store_script_param, ":party", 1), (store_script_param, ":event", 2),
      (store_sub, ":actor", ":party", "p_coop_player_00"), (val_add, ":actor", "trp_coop_player_00"),
      (assign, ":player", -1),
      (try_begin),
        (party_get_slot, ":holder", ":party", slot_party_coop_player), (gt, ":holder", 0),
        (val_sub, ":holder", 1), (player_is_active, ":holder"), (assign, ":player", ":holder"),
      (try_end),
      (call_script, "script_coop_ctx_load", ":actor"),
      (try_begin),
        (eq, reg0, 1),
    ] + begin + [
        (call_script, "script_coop_dlg_ctx_enter", ":actor", 0),
        (store_faction_of_party, "$g_coop_mnu_fac", ":party"),
        (call_script, "script_coop_dlg_lua_clear"),
    ] + [i for k, (name, _) in enumerate(event_blocks()) for i in (
        (try_begin), (eq, ":event", k), (call_script, "script_cf_coop_event_" + name), (try_end))] + [
        (call_script, "script_coop_dlg_ctx_leave", ":actor"),
        (call_script, "script_coop_ctx_save_and_diff", ":actor", ":player"),
    ] + end + [
        (try_begin), (ge, ":player", 0), (call_script, "script_coop_mnu_send_notes", ":player"), (try_end),
      (try_end),
    ]),

    # Before the losses of a won battle are written down. INPUT: result, record of the battle, parties, side that won, weights
    ("coop_victory_all", [
      (store_script_param, ":d", 1), (store_script_param, ":meta", 2), (store_script_param, ":n", 3),
      (store_script_param, ":side", 4),
      (store_add, ":end", "p_coop_player_00", coop_max_players),
      (assign, ":friends", 0), (assign, ":foes", 0), (assign, ":folk", 0), (assign, ":foe_fac", -1), (assign, ":first", -1), (assign, ":best", -1), (assign, ":scores", 0),
      (assign, ":lead_friend", 0),
      (store_add, ":lead_slot", slot_battle_meta_lead_0, ":side"),
      (party_get_slot, ":lead", ":meta", ":lead_slot"),
      (try_begin),
        (gt, ":lead", 0), (party_is_active, ":lead"),
        (party_slot_eq, ":lead", slot_party_type, spt_kingdom_hero_party),
        (neg|is_between, ":lead", "p_coop_player_00", ":end"),
        (assign, ":lead_friend", ":lead"),
      (try_end),
      (assign, ":looters", 0), (assign, ":trouble", 0),
      (try_for_range, ":i", 0, ":n"),
        (store_add, ":field", slot_battle_meta_parties_begin, ":i"),
        (party_get_slot, ":p", ":meta", ":field"),
        (gt, ":p", 0), (party_is_active, ":p"),
        (call_script, "script_party_calculate_strength", ":p", 0), (assign, ":strength", reg0),
        (try_begin),
          (party_slot_eq, ":p", slot_party_coop_battle_side, ":side"),
          (val_add, ":friends", ":strength"),
          (is_between, ":p", "p_coop_player_00", ":end"),
          (call_script, "script_coop_battle_score", ":d", ":p"), (assign, ":score", reg0),
          (gt, ":score", 0),
          (val_add, ":scores", ":score"),
          (gt, ":score", ":best"), (assign, ":best", ":score"), (assign, ":first", ":p"),
        (else_try),
          (neg|party_slot_eq, ":p", slot_party_coop_battle_side, ":side"),
          (val_add, ":foes", ":strength"),
          (party_get_num_companions, ":men", ":p"), (val_add, ":folk", ":men"),
          (store_faction_of_party, ":its", ":p"),
          (try_begin), (is_between, ":its", npc_kingdoms_begin, npc_kingdoms_end), (assign, ":foe_fac", ":its"), (try_end),
          (neg|is_between, ":p", "p_coop_player_00", ":end"),
          (party_get_template_id, ":kind", ":p"),
          (try_begin), (eq, ":kind", "pt_looters"), (val_add, ":looters", 1), (try_end),
          (try_begin), (eq, ":kind", "pt_troublesome_bandits"), (val_add, ":trouble", 1), (try_end),
        (try_end),
      (try_end),
      (try_begin),
        (ge, ":first", 0),
        (party_get_slot, ":count", "p_main_party", slot_party_coop_beaten_looters), (val_add, ":count", ":looters"),
        (party_set_slot, "p_main_party", slot_party_coop_beaten_looters, ":count"),
        (party_get_slot, ":count", "p_main_party", slot_party_coop_beaten_trouble), (val_add, ":count", ":trouble"),
        (party_set_slot, "p_main_party", slot_party_coop_beaten_trouble, ":count"),
      (try_end),
      (try_for_range, ":i", 0, ":n"),
        (ge, ":first", 0),
        (store_add, ":field", slot_battle_meta_parties_begin, ":i"),
        (party_get_slot, ":p", ":meta", ":field"),
        (is_between, ":p", "p_coop_player_00", ":end"),
        (party_slot_eq, ":p", slot_party_coop_battle_side, ":side"),
        (call_script, "script_coop_battle_score", ":d", ":p"), (assign, ":score", reg0),
        (gt, ":score", 0),
        (party_get_slot, ":count", ":p", slot_party_coop_beaten_looters), (val_add, ":count", ":looters"),
        (party_set_slot, ":p", slot_party_coop_beaten_looters, ":count"),
        (party_get_slot, ":count", ":p", slot_party_coop_beaten_trouble), (val_add, ":count", ":trouble"),
        (party_set_slot, ":p", slot_party_coop_beaten_trouble, ":count"),
        (call_script, "script_party_calculate_strength", ":p", 0), (assign, ":own", reg0),
        # Native calculate_renown_value
        (store_add, ":all", ":friends", 1),
        (store_mul, ":ratio", ":foes", 100), (val_div, ":ratio", ":all"),
        (store_mul, ":renown", ":foes", ":ratio"), (val_div, ":renown", 100),
        (val_mul, ":renown", ":own"), (val_div, ":renown", ":all"), (val_div, ":renown", 5), (val_clamp, ":renown", 0, 2501),
        (convert_to_fixed_point, ":renown"), (store_sqrt, ":renown", ":renown"), (convert_from_fixed_point, ":renown"),
        (party_set_slot, ":p", slot_party_coop_won_renown, ":renown"),
        # Native total_victory: how much did the lord need him?
        (store_sub, ":others", ":friends", ":own"),
        (store_add, ":sum", ":others", ":foes"), (val_add, ":sum", 1),
        (store_mul, ":ally", ":others", 100), (val_div, ":ally", ":sum"),
        (store_sub, ":enemy", 100, ":ally"),
        (store_mul, "$g_coop_v_boost_faction", ":enemy", ":foes"), (val_div, "$g_coop_v_boost_faction", 3000),
        (val_min, "$g_coop_v_boost_faction", 4),
        (store_mul, "$g_coop_v_boost", ":enemy", ":enemy"), (val_div, "$g_coop_v_boost", 700),
        (val_clamp, "$g_coop_v_boost", 0, 20),
        # Native: soldiers of the beaten kingdom resent it, those of the kingdom that he helped are proud
        (store_mul, ":mood", ":score", 100), (store_add, ":parts", ":scores", 1), (val_div, ":mood", ":parts"),
        (val_mul, ":mood", ":folk"), (val_div, ":mood", 8), (val_min, ":mood", 2000), (val_mul, ":mood", 2), (val_div, ":mood", 3),
        (try_begin),
          (is_between, ":foe_fac", npc_kingdoms_begin, npc_kingdoms_end),
          (store_sub, ":slot", ":foe_fac", npc_kingdoms_begin), (val_add, ":slot", slot_party_coop_fac_mood),
          (party_get_slot, ":now", ":p", ":slot"), (val_sub, ":now", ":mood"), (party_set_slot, ":p", ":slot", ":now"),
        (try_end),
        (try_begin),
          (gt, ":lead_friend", 0), (party_is_active, ":lead_friend"), (store_faction_of_party, ":its", ":lead_friend"),
          (is_between, ":its", npc_kingdoms_begin, npc_kingdoms_end),
          (store_sub, ":slot", ":its", npc_kingdoms_begin), (val_add, ":slot", slot_party_coop_fac_mood),
          (party_get_slot, ":now", ":p", ":slot"), (val_add, ":now", ":mood"), (party_set_slot, ":p", ":slot", ":now"),
        (try_end),
        (assign, "$g_coop_v_friend", ":lead_friend"),
        (assign, "$g_coop_v_meta", ":meta"), (assign, "$g_coop_v_n", ":n"), (assign, "$g_coop_v_side", ":side"),
        (assign, "$g_coop_v_foes", ":foes"),
        (assign, "$g_coop_v_first", 0), (try_begin), (eq, ":p", ":first"), (assign, "$g_coop_v_first", 1), (try_end),
        (store_mul, "$g_coop_v_pct", ":score", 100), (val_max, ":scores", 1), (val_div, "$g_coop_v_pct", ":scores"),
        (call_script, "script_coop_life_event", ":p", 0),
      (try_end),
    ]),

    # What a player did in the battle, 0 = he left it. INPUT: result, party. OUTPUT: reg0
    ("coop_battle_score", [
      (store_script_param, ":d", 1), (store_script_param, ":p", 2),
      (party_get_slot, reg22, ":p", slot_party_coop_owner_uid),
      (str_store_string, s51, "@pl_{reg22}_ret"), (dict_get_int, ":gone", ":d", s51, 0),
      (assign, ":score", 0),
      (try_begin),
        (eq, ":gone", 0),
        (str_store_string, s51, "@pl_{reg22}_contrib"), (dict_get_int, ":score", ":d", s51, 1),
        (val_max, ":score", 1),
      (try_end),
      (assign, reg0, ":score"),
    ]),

    # A lord or lady comes free with the beaten party. INPUT: party of the winner or -1, hero
    ("coop_hero_freed", [
      (store_script_param, ":party", 1), (store_script_param, ":hero", 2),
      (try_begin),
        (gt, ":party", 0),
        (is_between, ":hero", active_npcs_begin, kingdom_ladies_end),
        (val_add, ":hero", coop_note_talk),
        (call_script, "script_coop_note_push", ":party", ":hero", 0, tc_hero_freed),
      (try_end),
    ]),

    # Native add_routed_party: men of a beaten army who are still on their feet ride home together. INPUT: beaten party
    ("coop_routed", [
      (store_script_param_1, ":from"),
      (assign, ":men", 0),
      (party_get_num_companion_stacks, ":n", ":from"),
      (try_for_range, ":i", 0, ":n"),
        (party_stack_get_troop_id, ":troop", ":from", ":i"), (neg|troop_is_hero, ":troop"),
        (party_stack_get_size, ":size", ":from", ":i"), (party_stack_get_num_wounded, ":hurt", ":from", ":i"),
        (val_sub, ":size", ":hurt"), (val_add, ":men", ":size"),
      (try_end),
      (store_faction_of_party, ":faction", ":from"),
      (try_begin),
        (ge, ":men", 3),
        (is_between, ":faction", kingdoms_begin, kingdoms_end),
        (assign, ":home", -1), (assign, ":near", 1000000),
        (try_for_range, ":center", walled_centers_begin, walled_centers_end),
          (store_faction_of_party, ":whose", ":center"), (eq, ":whose", ":faction"),
          (store_distance_to_party_from_party, ":distance", ":center", ":from"),
          (lt, ":distance", ":near"), (assign, ":near", ":distance"), (assign, ":home", ":center"),
        (try_end),
        (gt, ":home", 0),
        (set_spawn_radius, 3),
        (spawn_around_party, ":from", "pt_routed_warriors"), (assign, ":new", reg0),
        (gt, ":new", 0),
        (party_set_slot, ":new", slot_party_commander_party, -1),
        (party_clear, ":new"),
        (party_set_faction, ":new", ":faction"),
        (try_for_range, ":i", 0, ":n"),
          (party_stack_get_troop_id, ":troop", ":from", ":i"), (neg|troop_is_hero, ":troop"),
          (party_stack_get_size, ":size", ":from", ":i"), (party_stack_get_num_wounded, ":hurt", ":from", ":i"),
          (val_sub, ":size", ":hurt"), (gt, ":size", 0),
          (party_add_members, ":new", ":troop", ":size"),
        (try_end),
        (party_set_ai_behavior, ":new", ai_bhvr_travel_to_party),
        (party_set_ai_object, ":new", ":home"),
        (party_set_flags, ":new", pf_default_behavior, 1),
      (try_end),
    ]),

    # May a window open by itself in front of this player? INPUT: player
    ("cf_coop_life_free", [
      (store_script_param_1, ":player"),
      (call_script, "script_cf_coop_player_can_manage", ":player"),
      (player_get_party_id, ":pp", ":player"),
      (party_slot_eq, ":pp", slot_party_coop_battle, 0),
      (party_slot_eq, ":pp", slot_party_coop_captive, 0),
      (party_slot_eq, ":pp", slot_party_coop_interact_with, 0),
      (party_slot_eq, ":pp", slot_party_coop_in_post_btl, 0),
      (party_slot_eq, ":pp", slot_party_coop_post_btl_ready, 0),
      (party_slot_eq, ":pp", slot_party_coop_mnu_active, 0),
      (party_slot_eq, ":pp", slot_party_coop_mnu_pending, 0),
      (party_slot_eq, ":pp", slot_party_coop_beaten_begin, 0),
      (party_slot_eq, ":pp", slot_party_coop_beaten_party, 0),
      (player_slot_eq, ":player", slot_player_coop_wait_slot, 0),
      (player_slot_eq, ":player", slot_player_coop_center, 0),
      (player_slot_eq, ":player", slot_player_coop_table, 0),
      (player_get_troop_id, ":actor", ":player"),
      (troop_slot_eq, ":actor", slot_troop_coop_dlg_active, 0),
      (store_application_time, ":now"),
      (party_get_slot, ":quiet", ":pp", slot_party_coop_interact_cd),
      (ge, ":now", ":quiet"),
    ]),

    # Opens what waits longest. INPUT: player, party
    ("coop_note_open", [
      (store_script_param, ":player", 1), (store_script_param, ":party", 2),
      (party_get_slot, ":what", ":party", slot_party_coop_note_begin),
      (store_add, ":slot", slot_party_coop_note_begin, 1), (party_get_slot, ":one", ":party", ":slot"),
      (val_add, ":slot", 1), (party_get_slot, ":two", ":party", ":slot"),
      (try_for_range, ":slot", slot_party_coop_note_begin, slot_party_coop_note_begin + 3 * coop_note_max - 3),
        (store_add, ":next", ":slot", 3), (party_get_slot, ":value", ":party", ":next"),
        (party_set_slot, ":party", ":slot", ":value"),
      (try_end),
      (try_for_range, ":slot", slot_party_coop_note_begin + 3 * coop_note_max - 3, slot_party_coop_note_begin + 3 * coop_note_max),
        (party_set_slot, ":party", ":slot", 0),
      (try_end),
      (try_begin),
        (ge, ":what", coop_note_talk),
        (val_sub, ":what", coop_note_talk),
        (assign, ":state", _talk("event_triggered")),
        (assign, ":context", tc_party_encounter),
        (try_begin), (gt, ":two", 0), (assign, ":context", ":two"), (try_end),
        (try_begin), (this_or_next|gt, ":one", 0), (gt, ":two", 0), (assign, ":state", _talk("start")), (try_end),
        (try_begin), (eq, ":two", tc_rebel_thanks), (assign, ":state", _talk("event_triggered")), (try_end),
        (call_script, "script_coop_talk_open", ":player", ":what", ":context", ":state", ":one"),
      (else_try),
        (gt, ":what", 0),
        (val_sub, ":what", 1),
        (try_begin),
          (party_slot_eq, ":party", slot_party_coop_mnu_seeded, 0),
          (call_script, "script_coop_mnu_glob_in", ":party"), (call_script, "script_coop_mnu_glob_out", ":party"),
        (try_end),
        (party_set_slot, ":party", coop_menu_glob_slot("$g_notification_menu_var1"), ":one"),
        (party_set_slot, ":party", coop_menu_glob_slot("$g_notification_menu_var2"), ":two"),
        (call_script, "script_coop_mnu_visit", ":player", ":what", ":party"),
      (try_end),
    ]),

    # Called four times a second for every player on the map. INPUT: player
    ("coop_life_tick", [
      (store_script_param_1, ":player"),
      (try_begin),
        (multiplayer_is_campaign), (multiplayer_is_server),
        (player_is_active, ":player"),
        (player_slot_ge, ":player", slot_player_coop_state, coop_state_hello_ok),
        (player_get_party_id, ":party", ":player"),
        (ge, ":party", 0), (party_is_active, ":party"),
        (party_slot_eq, ":party", slot_party_coop_char_created, 1),
        (party_slot_eq, ":party", slot_party_coop_battle, 0),
        (try_begin), (party_slot_ge, ":party", slot_party_coop_beacon_ms, 1), (call_script, "script_coop_beacon_look", ":party"), (try_end),
        (store_application_time, ":ms"),
        (store_current_hours, ":now"),
        (party_get_slot, ":last", ":party", slot_party_coop_life_hour),
        (try_begin),
          (neq, ":last", ":now"),
          (party_set_slot, ":party", slot_party_coop_life_hour, ":now"),
          (party_get_slot, ":since", ":party", slot_party_coop_life_ms),
          (party_set_slot, ":party", slot_party_coop_life_ms, ":ms"),
          (store_sub, ":half", ":ms", ":since"), (val_div, ":half", 2), (val_clamp, ":half", 500, 60000),
          (party_set_slot, ":party", slot_party_coop_life_half, ":half"),
          (gt, ":last", 0), (lt, ":last", ":now"),
          (store_sub, ":away", ":now", ":last"),
          (try_begin), (gt, ":away", 32), (store_sub, ":last", ":now", 32), (try_end), # days without him do not count
          (call_script, "script_coop_life_step", ":player", ":party", ":last", ":now", 1),
        (else_try),
          (party_get_slot, ":half", ":party", slot_party_coop_life_half),
          (gt, ":half", 0),
          (party_get_slot, ":since", ":party", slot_party_coop_life_ms),
          (store_sub, ":gone", ":ms", ":since"),
          (ge, ":gone", ":half"),
          (party_set_slot, ":party", slot_party_coop_life_half, 0),
          (call_script, "script_coop_life_step", ":player", ":party", ":now", ":now", 1),
        (else_try),
          (party_slot_ge, ":party", slot_party_coop_talk_back, 1),
          (call_script, "script_cf_coop_life_free", ":player"),
          (call_script, "script_coop_talk_back", ":player", ":party"),
        (else_try),
          (party_slot_ge, ":party", slot_party_coop_duel_lord, 1),
          (call_script, "script_cf_coop_life_free", ":player"),
          (call_script, "script_coop_duel_start", ":player", ":party"),
        (else_try),
          (party_slot_ge, ":party", slot_party_coop_note_begin, 1),
          (player_get_slot, ":next_note", ":player", slot_player_coop_next_note_ms),
          (ge, ":ms", ":next_note"),
          (call_script, "script_cf_coop_life_free", ":player"),
          (call_script, "script_coop_note_open", ":player", ":party"),
        (try_end),
      (try_end),
    ]),

    # ---- talk with somebody who is not in front of the party: a companion, the minister, a prisoner, a craftsman.
    # INPUT: player, troop, talk context, first state, place (0 = on the road)
    ("coop_talk_open", [
      (store_script_param, ":player", 1), (store_script_param, ":troop", 2), (store_script_param, ":context", 3),
      (store_script_param, ":state", 4), (store_script_param, ":center", 5),
      (player_get_party_id, ":party", ":player"),
      (assign, "$g_coop_talk_troop", ":troop"),
      (assign, "$g_coop_talk_ctx", ":context"),
      (assign, "$g_coop_talk_state", ":state"),
      (assign, "$g_coop_talk_center", ":center"),
      (assign, ":target", ":party"),
      (try_begin), (gt, ":center", 0), (assign, ":target", ":center"), (try_end),
      (call_script, "script_coop_dlg_map_start", ":player", ":target"),
      (assign, ":ok", reg0),
      (assign, "$g_coop_talk_troop", 0),
      (assign, reg0, ":ok"),
    ]),

    # Is he still there to talk? INPUT: party, troop, place
    ("cf_coop_talk_still", [
      (store_script_param, ":party", 1), (store_script_param, ":troop", 2), (store_script_param, ":center", 3),
      (assign, ":ok", 0),
      (try_begin),
        (gt, ":center", 0),
        (party_is_active, ":center"),
        (store_distance_to_party_from_party, ":distance", ":party", ":center"),
        (le, ":distance", 5),
        (assign, ":ok", 1),
      (else_try),
        (eq, ":center", 0),
        (party_slot_eq, ":party", slot_party_coop_battle, 0),
        (gt, ":troop", 0),
        (assign, ":ok", 1),
      (try_end),
      (eq, ":ok", 1),
    ]),
  ]


coop_life_strings = [
  ("coop_life_border", "Border incident: {s61}"),
  ("coop_life_later", "Your companion cannot talk right now. Try again on the open map."),
]

# ---- companions, craftsman and the windows that a talk opens
def _works_menu():
  from module_coop_v48 import _own_menu
  return _own_menu("coop_works")


def coop_life_talk_scripts():
  put = lambda v, b: (multiplayer_message_put_int, coop_msg_reg, v, b)
  head = [(multiplayer_message_init, coop_msg_reg), put(0, coop_bits_wse2_pad)]
  owner = [(store_sub, ":owner", _PT, "trp_coop_player_00")]
  return [
    # One player's enterprise in a town. INPUT: town, 0 = goods / 1 = days until it works. OUTPUT: $g_coop_business
    ("coop_business_get", [
      (store_script_param, ":town", 1), (store_script_param, ":what", 2),
    ] + owner + [
      (assign, "$g_coop_business", 0),
      (try_begin),
        (is_between, ":town", towns_begin, towns_end), (is_between, ":owner", 0, coop_max_players),
        (store_add, ":slot", slot_center_coop_ent_begin, ":owner"),
        (try_begin), (eq, ":what", 1), (store_add, ":slot", slot_center_coop_ent_const_begin, ":owner"), (try_end),
        (party_get_slot, "$g_coop_business", ":town", ":slot"),
        (try_begin), # v48: Native slot_center_player_enterprise_production_order
          (eq, ":what", 2), (call_script, "script_coop_works_load", ":town", ":owner"),
          (store_add, ":slot", slot_troop_coop_works_order, ":owner"), (troop_get_slot, "$g_coop_business", reg0, ":slot"),
        (try_end),
        (eq, ":what", 1), (lt, "$g_coop_business", 0),
        (store_current_hours, ":hour"),
        (val_add, "$g_coop_business", ":hour"), (val_mul, "$g_coop_business", -1),
        (val_add, "$g_coop_business", 23), (val_div, "$g_coop_business", 24), (val_max, "$g_coop_business", 0),
      (try_end),
    ]),
    ("coop_business_set", [
      (store_script_param, ":town", 1), (store_script_param, ":what", 2), (store_script_param, ":value", 3),
    ] + owner + [
      (try_begin),
        (is_between, ":town", towns_begin, towns_end), (is_between, ":owner", 0, coop_max_players),
        (store_add, ":goods", slot_center_coop_ent_begin, ":owner"),
        (store_add, ":days", slot_center_coop_ent_const_begin, ":owner"),
        (try_begin),
          (eq, ":what", 2), (call_script, "script_coop_works_load", ":town", ":owner"),
          (store_add, ":slot", slot_troop_coop_works_order, ":owner"), (troop_set_slot, reg0, ":slot", ":value"),
        (else_try),
          (eq, ":what", 0),
          (party_set_slot, ":town", ":goods", ":value"),
          (try_begin), (eq, ":value", 0), (party_set_slot, ":town", ":days", 0), (try_end),
        (else_try),
          (store_current_hours, ":hour"), (val_mul, ":value", 24), (val_add, ":value", ":hour"), (val_mul, ":value", -1),
          (party_set_slot, ":town", ":days", ":value"),
        (try_end),
      (try_end),
    ]),

    # Native party_can_join. INPUT: 1 = as prisoners. OUTPUT: $g_coop_talk_room
    ("coop_talk_party_room", [
      (store_script_param_1, ":captive"),
      (assign, "$g_coop_talk_room", 0),
      (assign, ":need", 1),
      (try_begin),
        (gt, "$g_coop_dlg_party", 0), (party_is_active, "$g_coop_dlg_party"),
        (neg|is_between, "$g_coop_dlg_party", centers_begin, centers_end),
        (neq, "$g_coop_dlg_party", _PP),
        (party_get_num_companions, ":need", "$g_coop_dlg_party"),
      (try_end),
      (try_begin),
        (eq, ":captive", 1), (party_get_free_prisoners_capacity, ":room", _PP),
      (else_try),
        (call_script, "script_coop_free_room", _PP), (assign, ":room", "$g_coop_free_room"),
      (try_end),
      (try_begin), (ge, ":room", ":need"), (assign, "$g_coop_talk_room", 1), (try_end),
    ]),

    # Native party_join: everybody in front of him comes along and their party is gone.
    ("coop_talk_party_joins", [
      (assign, ":from", "$g_coop_dlg_party"),
      (store_add, ":end", "p_coop_player_00", coop_max_players),
      (try_begin),
        (gt, ":from", 0), (party_is_active, ":from"),
        (neg|is_between, ":from", centers_begin, centers_end),
        (neg|is_between, ":from", "p_coop_player_00", ":end"),
        (party_get_num_companion_stacks, ":n", ":from"),
        (try_for_range, ":i", 0, ":n"),
          (party_stack_get_troop_id, ":troop", ":from", ":i"),
          (party_stack_get_size, ":size", ":from", ":i"),
          (party_stack_get_num_wounded, ":hurt", ":from", ":i"),
          (party_add_members, _PP, ":troop", ":size"),
          (gt, ":hurt", 0), (neg|troop_is_hero, ":troop"),
          (party_wound_members, _PP, ":troop", ":hurt"),
        (try_end),
        (assign, "$g_leave_encounter", 1),
        (party_set_slot, _PP, slot_party_coop_interact_with, 0),
        (call_script, "script_coop_party_remove", ":from"),
      (try_end),
    ]),

    # A companion who left for good, or became a lord, belongs to nobody. INPUT: party
    ("coop_friends_settle", [
      (store_script_param_1, ":party"),
      (party_get_slot, ":uid", ":party", slot_party_coop_owner_uid),
      (try_for_range, ":friend", companions_begin, companions_end),
        (gt, ":uid", 0),
        (troop_slot_eq, ":friend", slot_troop_coop_owner_uid, ":uid"),
        (neg|troop_slot_eq, ":friend", slot_troop_occupation, slto_player_companion),
        (party_count_members_of_type, ":here", ":party", ":friend"),
        (eq, ":here", 0),
        (troop_set_slot, ":friend", slot_troop_coop_owner_uid, 0),
      (try_end),
    ]),

    # He asked for a companion in the party window. INPUT: player, companion
    ("coop_talk_asked", [
      (store_script_param, ":player", 1), (store_script_param, ":friend", 2),
      (try_begin),
        (call_script, "script_cf_coop_friend_of", ":player", ":friend"),
        (call_script, "script_cf_coop_life_free", ":player"),
        (call_script, "script_coop_talk_open", ":player", ":friend", tc_party_encounter, _talk("member_chat"), 0),
      (else_try),
        (str_store_string, s61, "str_coop_life_later"),
        (call_script, "script_coop_server_notice", ":player"),
      (try_end),
    ]),

    ("coop_talk_craftsman", [
      (store_script_param_1, ":player"),
      (try_begin),
        (call_script, "script_cf_coop_player_can_manage", ":player"),
        (player_get_party_id, ":party", ":player"), (player_get_troop_id, ":actor", ":player"),
        (party_slot_eq, ":party", slot_party_coop_interact_with, 0),
        (troop_slot_eq, ":actor", slot_troop_coop_dlg_active, 0),
        (player_get_slot, ":town", ":player", slot_player_coop_center), (val_sub, ":town", 1),
        (is_between, ":town", towns_begin, towns_end),
        (call_script, "script_cf_coop_economy_visit", ":player", ":town"),
        (store_sub, ":slot", ":actor", "trp_coop_player_00"), (val_add, ":slot", slot_center_coop_ent_begin),
        (party_slot_ge, ":town", ":slot", 1),
        (store_sub, ":master", ":town", towns_begin), (val_add, ":master", "trp_town_1_master_craftsman"),
        (call_script, "script_coop_talk_open", ":player", ":master", tc_town_talk, _talk("start"), ":town"),
      (try_end),
    ]),

    # INPUT: player, coop_talk_win_*, the man he spoke with, his party
    ("coop_talk_window", [
      (store_script_param, ":player", 1), (store_script_param, ":window", 2),
      (store_script_param, ":troop", 3), (store_script_param, ":with", 4),
      (try_begin),
        (eq, ":window", coop_talk_win_works), # v48: no scene was free, he spoke with him in the menu of the town
        (player_get_slot, ":town", ":player", slot_player_coop_center), (val_sub, ":town", 1),
        (try_begin), (is_between, ":town", towns_begin, towns_end), (call_script, "script_coop_mnu_open", ":player", _works_menu(), ":town", 0), (try_end),
      (else_try),
        (eq, ":window", coop_talk_win_give),
        (call_script, "script_coop_give_open", ":player", ":with"),
      (else_try),
        (eq, ":window", coop_talk_win_caravan), # v59
        (call_script, "script_coop_caravan_open", ":player", ":with"),
      (else_try),
        (val_clamp, ":troop", 0, 65536),
    ] + head + [put(3, 4), put(":window", 4), put(":troop", coop_bits_troop),
        (multiplayer_send_composite_message_to_player, ":player", coop_ev_s2c_chat, coop_msg_reg),
      (try_end),
    ]),

    # ---- client
    ("coop_client_talk_window", [
      (multiplayer_cur_message_get_int, ":window", 4),
      (multiplayer_cur_message_get_int, ":troop", coop_bits_troop),
      (try_begin),
        (is_between, ":troop", companions_begin, companions_end),
        (assign, "$g_coop_fr_troop", ":troop"),
        (assign, "$g_coop_fr_who", 0),
        (assign, "$g_coop_fr_ready", 0),
        (assign, "$g_coop_talk_open", ":window"),
        (call_script, "script_coop_client_friend_ask", ":troop"),
      (try_end),
    ]),

    ("coop_client_talk_ask", [(store_script_param_1, "$g_coop_talk_ask")]),

    # From the frames of the map (coop_client_map_top), never from a message: map_free fails there. What the talk asked for opens.
    ("coop_client_talk_tick", [
      (try_begin),
        (neg|multiplayer_is_server), (multiplayer_is_campaign),
        (this_or_next|gt, "$g_coop_talk_ask", 0), (gt, "$g_coop_talk_open", 0),
        (map_free),
        (eq, "$g_coop_nm_active", 0), (eq, "$nr_window", 0), (eq, "$g_coop_in_center", 0),
        (neg|is_presentation_active, "prsnt_coop_dialog"),
        (neg|is_presentation_active, "prsnt_coop_loading"),
        (neg|is_presentation_active, "prsnt_coop_battle_join"),
        (neg|is_presentation_active, "prsnt_coop_chat"),
        (neg|is_presentation_active, "prsnt_coop_character"),
        (try_begin),
          (gt, "$g_coop_talk_ask", 0),
          (assign, ":friend", "$g_coop_talk_ask"),
          (assign, "$g_coop_talk_ask", 0),
    ] + head + [put(coop_friend_talk, 4), put(":friend", coop_bits_troop),
          (multiplayer_send_composite_message_to_server, coop_ev_c2s_friend, coop_msg_reg),
        (else_try),
          (eq, "$g_coop_fr_ready", "$g_coop_fr_troop"), # his things have arrived
          (try_begin),
            (eq, "$g_coop_talk_open", coop_talk_win_sheet),
            (assign, "$g_coop_talk_open", 0),
            (assign, "$g_coop_fr_who", "$g_coop_fr_troop"),
            (assign, "$g_coop_character_wait", 0),
            (start_presentation, "prsnt_coop_character"),
          (else_try),
            (jump_to_menu, "mnu_coop_friend_gear"),
          (try_end),
        (try_end),
      (try_end),
    ]),
  ]


# The window of a companion's things needs a menu behind it. It opens at once and leads back to the map.
coop_life_menus = [
  ("coop_friend_gear", 0, "{!}.", "none", [
    (call_script, "script_coop_client_check_trade"),
    (try_begin),
      (eq, "$g_coop_talk_open", coop_talk_win_gear),
      (assign, "$g_coop_talk_open", 0),
      (call_script, "script_cf_coop_client_open_market", coop_market_friend),
    (else_try),
      (change_screen_return),
    (try_end),
  ], [("coop_friend_gear_go", [], "{!}.", [(change_screen_return)])]),
]

from header_common import *
from header_operations import *
from module_constants import *
from module_coop_constants import *

# Native character creation choice labels, saved independently for each party.
_choices = (
    (slot_party_coop_history_bg, s10, ((cb_noble, 'noble', 'Impoverished nobility'), (cb_merchant, 'merchant', 'Travelling merchants'), (cb_guard, 'guard', 'Veteran warrior'), (cb_forester, 'hunter', 'Hunter'), (cb_nomad, 'nomad', 'Steppe nomads'), (cb_thief, 'thief', 'Thief'))),
    (slot_party_coop_history_child, s11, ((cb2_page, 'page', 'Page at a noble court'), (cb2_apprentice, 'apprentice', 'Craftsman apprentice'), (cb2_urchin, 'urchin', 'Street urchin'), (cb2_steppe_child, 'steppe', 'Steppe child'), (cb2_merchants_helper, 'helper', 'Merchant helper'))),
    (slot_party_coop_history_youth, s12, ((cb3_poacher, 'poacher', 'Poacher'), (cb3_craftsman, 'craftsman', 'Craftsman'), (cb3_peddler, 'peddler', 'Peddler'), (cb3_troubadour, 'troubadour', 'Troubadour'), (cb3_squire, 'squire', 'Squire'), (cb3_lady_in_waiting, 'lady', 'Lady-in-waiting'), (cb3_student, 'student', 'Student'))),
    (slot_party_coop_history_reason, s13, ((cb4_revenge, 'revenge', 'Personal revenge'), (cb4_loss, 'loss', 'Loss of a loved one'), (cb4_wanderlust, 'wanderlust', 'Wanderlust'), (cb4_disown, 'disown', 'Forced away from home'), (cb4_greed, 'greed', 'Money and power'))),
)
coop_profile_strings = [('coop_profile_' + key, text) for _, _, choices in _choices for _, key, text in choices] + [
    ('coop_profile_unknown', "This character's early history was not recorded."),
    ('coop_profile_history', 'Family: {s10}^Childhood: {s11}^Youth: {s12}^Reason for adventuring: {s13}^Journey began near {s4}.'),
    ('coop_profile_independent', 'Independent adventurer'),
    ('coop_profile_no_spouse', 'Unmarried'),
    ('coop_profile_summary', '{s1}^Allegiance: {s2}^Renown: {reg1}^Honor: {reg2}^Right to rule: {reg3}^Spouse: {s3}'),
    ('coop_profile_banner_taken', 'This banner is already in use or cannot be selected. Choose another.'),
    ('coop_profile_banner_saved', 'Your banner has been saved.'),
    ('coop_profile_pledge', 'I wish to swear allegiance to you.'),
    ('coop_profile_invite', 'Join my kingdom as a vassal.'),
    ('coop_profile_leave', 'I wish to leave your service.'),
    ('coop_profile_release', 'I release you from my service.'),
    ('coop_profile_pledge_request', '{s53} wishes to swear allegiance to you. Accept?'),
    ('coop_profile_invite_request', '{s53} offers you a place as a vassal. Accept?'),
    ('coop_profile_leave_request', '{s53} wishes to leave your service and return any fiefs. Accept?'),
    ('coop_profile_release_request', '{s53} offers to release you from service. Your fiefs return to the kingdom. Accept?'),
    ('coop_profile_membership_done', 'The agreed change in allegiance is complete.'),
    ('coop_profile_membership_failed', 'The change in allegiance is no longer valid.'),
    ('coop_profile_rename', 'Rename your kingdom and choose its color.'),
    ('coop_profile_color', 'Select a kingdom color'),
    ('coop_profile_kingdom_rejected', 'The kingdom name or color could not be accepted. Choose a distinct color and a valid name.'),
    ('coop_profile_marshal_note', '{s0}^Marshal: {s6}'),
    ('coop_profile_no_marshal', 'None appointed'),
    ('coop_profile_offer_mercenary', 'I offer my company as mercenaries.'),
    ('coop_profile_hire_mercenary', 'Serve my kingdom as mercenaries.'),
    ('coop_profile_mercenary_request', '{s53} offers a 30-day mercenary contract. Signing payment: {reg10} denars. Weekly wages depend on company strength and are paid by the ruler. Accept?'),
    ('coop_profile_mercenary_wages', 'Mercenary wages received: {reg10} denars.'),
    ('coop_profile_mercenary_paid', 'Mercenary wages paid: {reg10} denars.'),
    ('coop_profile_mercenary_unpaid', 'The mercenary contract ends because the weekly wages cannot be paid.'),
    ('coop_profile_mercenary_expired', 'Your mercenary contract has ended.'),
]
_profile_slots = (slot_troop_coop_renown, slot_troop_coop_honor, slot_troop_coop_rtr, slot_troop_spouse, slot_troop_coop_own_kingdom_fac, slot_troop_coop_has_homage)

def _mix(sig, value):
    return [(val_mul, sig, 31), (val_add, sig, value), (val_mod, sig, 1000003)]

# The delta scan and full snapshots must use precisely the same signature.
_profile_signature = [
      (assign, ':hard', 1), (store_faction_of_party, ':value', ':party'),
  ] + _mix(':hard', ':value') + [instruction for slot in _profile_slots for instruction in [
      (troop_get_slot, ':value', ':actor', slot)] + _mix(':hard', ':value')] + [
      (val_add, ':hard', 1000004),
]

coop_profile_scripts = [
  ('coop_profile_save_history', [
    (store_script_param, ':party', 1),
  ] + [op for index, slot in enumerate(coop_history_slots[1:], 2) for op in (
    (store_script_param, ':value', index), (party_set_slot, ':party', slot, ':value'))] + [
    (party_set_slot, ':party', slot_party_coop_history_known, 1),
    (party_set_slot, ':party', slot_party_coop_chests, 0), # a new character
    (party_set_slot, ':party', slot_party_coop_wage_debt, 0),
    (party_set_slot, ':party', slot_party_coop_rest_days, 0),
  ]),
  ('coop_server_send_profile', [
    (store_script_param, ':player', 1), (store_script_param, ':party', 2),
    (store_sub, ':index', ':party', 'p_coop_player_00'),
    (store_add, ':actor', 'trp_coop_player_00', ':index'),
    (str_store_troop_name, s55, ':actor'),
    (store_faction_of_party, ':fac', ':party'),
    (troop_get_type, ':gender', ':actor'),
    (party_get_slot, ':banner', ':party', slot_party_coop_banner_prop),
    (party_get_slot, ':selected', ':party', slot_party_coop_banner_selected),
    (try_begin),
      (party_slot_eq, ':party', slot_party_coop_history_known, 0),
      (is_between, ':banner', banner_scene_props_begin, banner_scene_props_end_minus_one),
      (assign, ':selected', 1),
    (try_end),
    (troop_get_slot, ':own', ':actor', slot_troop_coop_own_kingdom_fac),
    (assign, ':active', 0),
    (try_begin), (is_between, ':own', coop_kingdoms_begin, coop_kingdoms_end),
      (faction_slot_eq, ':own', slot_faction_state, sfs_active), (assign, ':active', 1), (try_end),
    (call_script, 'script_coop_read_renown', ':actor'),
  ] + _profile_signature + [
    (store_add, ':seen', slot_player_coop_profile_seen, ':index'),
    (player_set_slot, ':player', ':seen', ':hard'),
    # If a snapshot saw a transient change, rescan even if it reverts before the next tick.
    (store_add, ':stamp', slot_faction_coop_told_player, ':index'),
    (try_begin),
      (neg|faction_slot_eq, 'fac_kingdom_1', ':stamp', ':hard'),
      (faction_set_slot, 'fac_kingdom_1', ':stamp', 0),
    (try_end),
    (multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
    (multiplayer_message_put_int, coop_msg_reg, 4, 4), (multiplayer_message_put_int, coop_msg_reg, 0, 8),
    (multiplayer_message_put_int, coop_msg_reg, ':index', 5),
    (multiplayer_message_put_string, coop_msg_reg, s55),
    (multiplayer_message_put_int, coop_msg_reg, ':gender', 4),
    (multiplayer_message_put_int, coop_msg_reg, ':fac', 16),
    (multiplayer_message_put_int, coop_msg_reg, ':active', 4),
    (multiplayer_message_put_int, coop_msg_reg, ':banner', 16),
    (multiplayer_message_put_int, coop_msg_reg, ':selected', 4),
  ] + [op for slot in coop_history_slots for op in (
    (party_get_slot, ':value', ':party', slot), (multiplayer_message_put_int, coop_msg_reg, ':value', 16))] + [
  ] + [op for slot in _profile_slots for op in (
    (troop_get_slot, ':value', ':actor', slot), (val_add, ':value', coop_slotval_offset),
    (val_clamp, ':value', 0, 16777216), (multiplayer_message_put_int, coop_msg_reg, ':value', coop_bits_slotval))] + [
    (multiplayer_send_composite_message_to_player, ':player', coop_ev_s2c_world_fiefs, coop_msg_reg),
  ]),
  ('cf_coop_client_recv_profile', [
    (multiplayer_cur_message_get_int, ':index', 5), (is_between, ':index', 0, coop_max_players),
    (store_add, ':party', 'p_coop_player_00', ':index'),
    (store_add, ':actor', 'trp_coop_player_00', ':index'),
    (multiplayer_cur_message_get_string, s55), (troop_set_name, ':actor', s55),
    (multiplayer_cur_message_get_int, ':gender', 4), (troop_set_type, ':actor', ':gender'),
    (multiplayer_cur_message_get_int, ':fac', 16),
    (multiplayer_cur_message_get_int, ':active', 4),
    (multiplayer_cur_message_get_int, ':banner', 16),
    (multiplayer_cur_message_get_int, ':selected', 4),
    (party_set_slot, ':party', slot_party_coop_banner_prop, ':banner'),
    (party_set_slot, ':party', slot_party_coop_banner_selected, ':selected'),
  ] + [op for slot in coop_history_slots for op in (
    (multiplayer_cur_message_get_int, ':value', 16), (party_set_slot, ':party', slot, ':value'))] + [
  ] + [op for slot in _profile_slots for op in (
    (multiplayer_cur_message_get_int, ':value', coop_bits_slotval), (val_sub, ':value', coop_slotval_offset),
    (troop_set_slot, ':actor', slot, ':value'))] + [
    (troop_set_note_available, ':actor', 1),
    (troop_get_slot, ':own', ':actor', slot_troop_coop_own_kingdom_fac),
    (try_begin),
      (is_between, ':fac', kingdoms_begin, kingdoms_end),
      (try_begin),
        (eq, ':fac', ':own'), (eq, ':active', 0),
        (troop_set_faction, ':actor', 'fac_commoners'),
      (else_try),
        (troop_set_faction, ':actor', ':fac'),
      (try_end),
    (try_end),
    (try_begin), (is_between, ':own', coop_kingdoms_begin, coop_kingdoms_end),
      (faction_set_slot, ':own', slot_faction_coop_owner_troop, ':actor'),
      (try_begin), (eq, ':active', 1), (faction_set_slot, ':own', slot_faction_state, sfs_active),
        (faction_set_slot, ':own', slot_faction_leader, ':actor'), (faction_set_note_available, ':own', 1),
      (else_try), (faction_set_slot, ':own', slot_faction_state, sfs_inactive),
        (faction_set_slot, ':own', slot_faction_leader, -1), (faction_set_note_available, ':own', 0), (try_end),
    (try_end),
    (call_script, 'script_coop_profile_notes', ':party', ':actor', ':fac'),
    (try_begin),
      (is_between, ':banner', banner_scene_props_begin, banner_scene_props_end_minus_one),
      (troop_set_slot, ':actor', slot_troop_banner_scene_prop, ':banner'),
      (store_sub, ':icon', ':banner', banner_scene_props_begin), (val_add, ':icon', banner_map_icons_begin),
      (party_set_banner_icon, ':party', ':icon'),
    (try_end),
    (try_begin),
      (eq, ':party', '$g_coop_my_party'),
      (troop_set_slot, 'trp_player', slot_troop_banner_scene_prop, ':banner'),
      (troop_set_slot, 'trp_player', slot_troop_coop_banner_sent, ':banner'),
      (try_begin), (eq, ':selected', 0), (eq, '$g_coop_creating_char', 0),
        (neg|is_presentation_active, 'prsnt_banner_selection'),
        # v64: the profile comes a moment after the loot of the battle; do not open over it
        (eq, '$g_coop_pb_open', 0),
        (neg|is_presentation_active, 'prsnt_coop_table'), (neg|is_presentation_active, 'prsnt_coop_dialog'),
        (assign, '$g_presentation_page_no', 0), (start_presentation, 'prsnt_banner_selection'),
      (try_end),
    (try_end),
  ]),
  ('coop_profile_notes', [
    (store_script_param, ':party', 1), (store_script_param, ':actor', 2), (store_script_param, ':fac', 3),
    (str_store_troop_name, s1, ':actor'),
    (str_store_string, s2, 'str_coop_profile_independent'),
    (try_begin), (is_between, ':fac', kingdoms_begin, kingdoms_end), (faction_slot_eq, ':fac', slot_faction_state, sfs_active),
      (str_store_faction_name, s2, ':fac'), (try_end),
    (str_store_string, s3, 'str_coop_profile_no_spouse'),
    (troop_get_slot, ':spouse', ':actor', slot_troop_spouse),
    (try_begin), (gt, ':spouse', 0), (str_store_troop_name, s3, ':spouse'), (try_end),
    (troop_get_slot, reg1, ':actor', slot_troop_coop_renown),
    (troop_get_slot, reg2, ':actor', slot_troop_coop_honor),
    (troop_get_slot, reg3, ':actor', slot_troop_coop_rtr),
    (str_store_string, s54, 'str_coop_profile_summary'),
    (add_troop_note_from_sreg, ':actor', 0, s54, 0),
    (str_store_string, s54, 'str_coop_profile_unknown'),
    (try_begin),
      (party_slot_eq, ':party', slot_party_coop_history_known, 1),
  ] + [op for slot, target, choices in _choices for op in (
      [(party_get_slot, ':choice', ':party', slot), (str_store_string, target, 'str_coop_profile_unknown')] +
      [instruction for value, label, _ in choices for instruction in (try_begin, (eq, ':choice', value), (str_store_string, target, 'str_coop_profile_' + label), try_end)])] + [
      (party_get_slot, ':town', ':party', slot_party_coop_history_town),
      (is_between, ':town', towns_begin, towns_end), (str_store_party_name, s4, ':town'),
      (str_store_string, s54, 'str_coop_profile_history'),
    (try_end),
    (add_troop_note_from_sreg, ':actor', 1, s54, 0),
  ]),
]

# A changed color must be from the shared palette and sufficiently far from
# the colors of all active kingdoms. Selecting the current color is always safe.
coop_profile_scripts += [("cf_coop_kingdom_color", [
    (store_script_param, ":own", 1), (store_script_param, ":color", 2),
    (assign, ":ok", 0), (faction_get_color, ":current", ":own"),
    (try_begin),
      (this_or_next|eq, ":color", 0), (eq, ":color", ":current"), (assign, ":ok", 1),
    (else_try),
  ] + [(this_or_next|eq, ":color", value) for value in coop_kingdom_colors[:-1]] + [(eq, ":color", coop_kingdom_colors[-1]),
      (assign, ":ok", 1),
      (try_for_range, ":other", kingdoms_begin, kingdoms_end),
        (neq, ":other", ":own"), (faction_slot_eq, ":other", slot_faction_state, sfs_active),
        (faction_get_color, ":existing", ":other"),
        (assign, ":distance", 0),
  ] + [op for divisor in (1, 256, 65536) for op in (
        (store_div, ":a", ":color", divisor), (store_and, ":a", ":a", 255),
        (store_div, ":b", ":existing", divisor), (store_and, ":b", ":b", 255),
        (val_sub, ":a", ":b"), (val_mul, ":a", ":a"), (val_add, ":distance", ":a"))] + [
        (lt, ":distance", 2500), (assign, ":ok", 0),
      (try_end),
    (try_end),
    (eq, ":ok", 1),
  ])]

coop_test_scripts = [("cf_coop_test_allowed", [
    (store_script_param, ":player", 1),
    (multiplayer_is_server), (multiplayer_is_campaign),
    (player_is_active, ":player"), (player_get_unique_id, ":uid", ":player"), (gt, ":uid", 0),
    (assign, ":allowed", 0),
    (try_begin),
      # COOP v54: world rule cheats (2 = Everyone, 1 = Host only)
      (eq, "$g_coop_rule_cheats", 2),
      (assign, ":allowed", 1),
    (else_try),
      (eq, "$g_coop_rule_cheats", 1),
      (party_slot_eq, "$g_coop_host_party", slot_party_coop_owner_uid, ":uid"), # v54c
      (assign, ":allowed", 1),
    (else_try),
      (party_slot_eq, "p_main_party", slot_party_coop_world_test_mode, 1),
      (eq, "$g_coop_test_world_enabled", 1),
      (lua_set_top, 0), (lua_push_int, ":uid"), (lua_call, "@coop_test_allowed", 1),
      (lua_to_int, ":allowed", 1), (lua_set_top, 0),
    (try_end),
    (eq, ":allowed", 1),
  ])]

coop_test_scripts += [("coop_test_world_init", [
    (store_script_param, ":fresh", 1),
    (assign, "$g_coop_test_world_enabled", 0),
    (str_store_module_setting, s2, "@test_world", "@Coop"),
    (try_begin),
      (eq, ":fresh", 1), (party_set_slot, "p_main_party", slot_party_coop_world_test_mode, 0),
      (str_equals, s2, "@1"), (party_set_slot, "p_main_party", slot_party_coop_world_test_mode, 1),
    (try_end),
    (try_begin),
      (party_slot_eq, "p_main_party", slot_party_coop_world_test_mode, 1), (str_equals, s2, "@1"),
      (assign, "$g_coop_test_world_enabled", 1),
      (str_store_module_setting, s2, "@test_uids", "@Coop"),
      (lua_set_top, 0), (lua_push_str, s2), (lua_call, "@coop_test_config", 1), (lua_set_top, 0),
    (try_end),
  ])]

# Public political data for Native Notes, independent of the receiving player's faction.
# The world-fiefs message uses flag 8 with zero center rows. A maximum of four
# kingdom rows or 128 NPC rows fit in each WSE2 composite message.
_politics_fields = (slot_faction_leader, slot_faction_marshall)
_politics_pair_fields = ((slot_faction_truce_days_with_factions_begin, 8),
                         (slot_faction_provocation_days_with_factions_begin, 8),
                         (slot_faction_war_damage_inflicted_on_factions_begin, 16))
_politics_header = [(multiplayer_message_init, coop_msg_reg), (multiplayer_message_put_int, coop_msg_reg, 0, coop_bits_wse2_pad),
                    (multiplayer_message_put_int, coop_msg_reg, 8, 4), (multiplayer_message_put_int, coop_msg_reg, 0, 8)]
# Rows 0.. are the kingdoms of Native and of the players, in a chaos world the 16 town realms follow, then the blocks of lords.
# widen() (v56) knows loops and is_between only, a count made with kingdoms_end needs the realms by hand.
_kingdom_rows = [(assign, ':end', kingdoms_end), (store_sub, ':native', ':end', npc_kingdoms_begin), (assign, ':kingdoms', ':native'),
                 (try_begin), (eq, "$g_coop_chaos", 1),
                   (assign, ':end', coop_town_realms_end), (store_sub, ':realms', ':end', coop_town_realms_begin), (val_add, ':kingdoms', ':realms'),
                 (try_end)]
def _row_kingdom(target):
    return [(try_begin), (lt, ':row', ':native'), (store_add, target, ':row', npc_kingdoms_begin),
            (else_try), (store_sub, target, ':row', ':native'), (val_add, target, coop_town_realms_begin), (try_end)]
coop_politics_scripts = [
  ('coop_server_send_politics', [
    (store_script_param, ':player', 1), (store_script_param, ':row', 2), # v63: one row, see coop_politics_tick
    (assign, ':weight', 0),
  ] + _kingdom_rows + [
    (try_begin),
      (is_between, ':row', 0, ':kingdoms'),
  ] + _row_kingdom(':start') + [ # v56: one kingdom in a message, 38 others do not leave room for more
      (store_add, ':end', ':start', 1), (assign, ':count', 1),
  ] + _politics_header + [
      (multiplayer_message_put_int, coop_msg_reg, 0, 2),
      (multiplayer_message_put_int, coop_msg_reg, ':start', 16), (multiplayer_message_put_int, coop_msg_reg, ':count', 8),
      (multiplayer_message_put_int, coop_msg_reg, "$g_coop_chaos", 1),
      (try_for_range, ':fac', ':start', ':end'),
        (faction_get_slot, ':state', ':fac', slot_faction_state), (multiplayer_message_put_int, coop_msg_reg, ':state', 4),
        (try_begin), (eq, ':state', sfs_active), (assign, ':weight', 1), (try_end),
  ] + [instruction for slot in _politics_fields for instruction in (
        (faction_get_slot, ':value', ':fac', slot), (val_add, ':value', 1), (val_clamp, ':value', 0, 65536),
        (multiplayer_message_put_int, coop_msg_reg, ':value', 16))] + [
        (eq, ':state', sfs_active),
        (try_for_range, ':other', npc_kingdoms_begin, kingdoms_end),
          (store_relation, ':relation', ':fac', ':other'), (val_add, ':relation', 100), (val_clamp, ':relation', 0, 201),
          (multiplayer_message_put_int, coop_msg_reg, ':relation', 8),
  ] + [instruction for base, bits in _politics_pair_fields for instruction in (
          (store_add, ':slot', ':other', base), (val_sub, ':slot', kingdoms_begin),
          (faction_get_slot, ':value', ':fac', ':slot'), (val_clamp, ':value', 0, 1 << bits),
          (multiplayer_message_put_int, coop_msg_reg, ':value', bits))] + [
        (try_end),
      (try_end),
      (multiplayer_send_composite_message_to_player, ':player', coop_ev_s2c_world_fiefs, coop_msg_reg),
    (else_try),
      (store_sub, ':start', ':row', ':kingdoms'), (val_mul, ':start', 128), (val_add, ':start', active_npcs_begin),
      (is_between, ':start', active_npcs_begin, kingdom_ladies_end), (assign, ':weight', 1),
      (store_add, ':end', ':start', 128), (val_min, ':end', kingdom_ladies_end), (store_sub, ':count', ':end', ':start'),
  ] + _politics_header + [
      (multiplayer_message_put_int, coop_msg_reg, 1, 2),
      (multiplayer_message_put_int, coop_msg_reg, ':start', 16), (multiplayer_message_put_int, coop_msg_reg, ':count', 8),
      (try_for_range, ':troop', ':start', ':end'),
        (store_troop_faction, ':fac', ':troop'), (val_clamp, ':fac', 0, 256),
        (troop_get_slot, ':occupation', ':troop', slot_troop_occupation), (val_clamp, ':occupation', 0, 16),
        (multiplayer_message_put_int, coop_msg_reg, ':fac', 8), (multiplayer_message_put_int, coop_msg_reg, ':occupation', 4),
      (try_end),
      (multiplayer_send_composite_message_to_player, ':player', coop_ev_s2c_world_fiefs, coop_msg_reg),
    (try_end),
    (assign, reg0, ':weight'), # 1 = about 200 bytes, 0 = a few
  ]),
  ('coop_client_recv_politics', [
    (multiplayer_cur_message_get_int, ':kind', 2),
    (multiplayer_cur_message_get_int, ':start', 16), (multiplayer_cur_message_get_int, ':count', 8),
    (store_add, ':end', ':start', ':count'),
    (try_begin),
      (eq, ':kind', 0), (is_between, ':start', npc_kingdoms_begin, kingdoms_end), (eq, ':count', 1),
      (multiplayer_cur_message_get_int, "$g_coop_chaos", 1), # v56
      (try_for_range, ':fac', ':start', ':end'),
        (multiplayer_cur_message_get_int, ':state', 4), (faction_set_slot, ':fac', slot_faction_state, ':state'),
  ] + [instruction for slot in _politics_fields for instruction in (
        (multiplayer_cur_message_get_int, ':value', 16), (val_sub, ':value', 1), (faction_set_slot, ':fac', slot, ':value'))] + [
        (try_begin),
          (is_between, ':fac', coop_kingdoms_begin, coop_kingdoms_end),
          (neq, ':state', sfs_active),
          (faction_set_slot, ':fac', slot_faction_leader, -1),
        (try_end),
        (call_script, 'script_update_faction_notes', ':fac'),
        (try_begin), (eq, ':state', sfs_inactive), (faction_set_note_available, ':fac', 0), (try_end), # v58: a player has this crown
        (eq, ':state', sfs_active),
        (try_for_range, ':other', npc_kingdoms_begin, kingdoms_end),
          (multiplayer_cur_message_get_int, ':relation', 8), (val_sub, ':relation', 100),
          (try_begin), (neq, ':fac', ':other'), (set_relation, ':fac', ':other', ':relation'), (try_end),
  ] + [instruction for base, bits in _politics_pair_fields for instruction in (
          (store_add, ':slot', ':other', base), (val_sub, ':slot', kingdoms_begin),
          (multiplayer_cur_message_get_int, ':value', bits), (faction_set_slot, ':fac', ':slot', ':value'))] + [
        (try_end),
      (try_end),
    (else_try),
      (eq, ':kind', 1), (is_between, ':start', active_npcs_begin, kingdom_ladies_end), (le, ':end', kingdom_ladies_end), (is_between, ':count', 1, 129),
      (try_for_range, ':troop', ':start', ':end'),
        (multiplayer_cur_message_get_int, ':fac', 8), (multiplayer_cur_message_get_int, ':occupation', 4),
        (store_troop_faction, ':old', ':troop'),
        (troop_set_faction, ':troop', ':fac'), (troop_set_slot, ':troop', slot_troop_occupation, ':occupation'),
        (try_begin), (neq, ':fac', ':old'), (eq, ':occupation', slto_kingdom_hero), (call_script, 'script_coop_lord_title', ':troop', ':fac'), (try_end), # v46
        (try_begin), (eq, ':occupation', slto_coop_gone), (troop_set_note_available, ':troop', 0), (try_end), # v58
      (try_end),
    (try_end),
  ]),
  ('coop_politics_signature', [ # v63: which kingdoms there are. The rest is watched row by row in coop_politics_tick.
    (store_script_param, ':sig', 1),
    (try_for_range, ':fac', npc_kingdoms_begin, kingdoms_end),
      (faction_get_slot, ':value', ':fac', slot_faction_state), (val_mul, ':sig', 31), (val_add, ':sig', ':value'), (val_mod, ':sig', 1000003),
    (try_end),
    (assign, reg0, ':sig'),
  ]),
]

# Every half second. A row is one kingdom or 128 lords; a big one has about 200 bytes, two of them leave room in the packets.
# (v56 to v62: all rows, 6 to 9 KB, to everybody whenever any war damage or renown changed, and after every change of a character.)
coop_politics_scripts_v63 = [
  ('coop_politics_tick', _kingdom_rows + [
    (assign, ':end', kingdom_ladies_end), (store_sub, ':rows', ':end', active_npcs_begin), (val_add, ':rows', 127), (val_div, ':rows', 128),
    (val_add, ':rows', ':kingdoms'),
    (store_application_time, ':now'),
    # Rows that have changed.
    (assign, ':room', 2),
    (faction_get_slot, ':row', 'fac_kingdom_1', slot_faction_coop_told_at),
    (try_for_range, ':unused', 0, 6),
      (gt, ':room', 0),
      (try_begin), (neg|is_between, ':row', 0, ':rows'), (assign, ':row', 0), (try_end),
      (assign, ':hard', 1), (assign, ':soft', 1),
      (try_begin),
        (lt, ':row', ':kingdoms'),
  ] + _row_kingdom(':holder') + [
        (assign, ':slot', slot_faction_coop_told),
        (faction_get_slot, ':value', ':holder', slot_faction_state),
  ] + _mix(':hard', ':value') + [
        (faction_get_slot, ':value', ':holder', slot_faction_leader),
  ] + _mix(':hard', ':value') + [
        (faction_get_slot, ':value', ':holder', slot_faction_marshall),
  ] + _mix(':hard', ':value') + [
        (faction_slot_eq, ':holder', slot_faction_state, sfs_active),
        (try_for_range, ':other', npc_kingdoms_begin, kingdoms_end),
          (store_relation, ':value', ':holder', ':other'),
  ] + _mix(':hard', ':value') + [instruction for base, _ in _politics_pair_fields for instruction in [
          (store_add, ':pair', ':other', base), (val_sub, ':pair', kingdoms_begin), (faction_get_slot, ':value', ':holder', ':pair')] + _mix(':soft', ':value')] + [
        (try_end),
      (else_try),
        (ge, ':row', ':kingdoms'),
        (store_sub, ':block', ':row', ':kingdoms'), (store_add, ':holder', ':block', npc_kingdoms_begin), (assign, ':slot', slot_faction_coop_told_npc),
        (val_mul, ':block', 128), (val_add, ':block', active_npcs_begin),
        (store_add, ':block_end', ':block', 128), (val_min, ':block_end', kingdom_ladies_end),
        (try_for_range, ':troop', ':block', ':block_end'),
          (store_troop_faction, ':value', ':troop'),
  ] + _mix(':hard', ':value') + [
          (troop_get_slot, ':value', ':troop', slot_troop_occupation),
  ] + _mix(':hard', ':value') + [
        (try_end),
      (try_end),
      (val_add, ':hard', 1000004), (val_add, ':soft', 1000004), # never 0
      (store_add, ':soft_slot', ':slot', 1), (store_add, ':when_slot', ':slot', 2),
      (faction_get_slot, ':when', ':holder', ':when_slot'), (store_sub, ':ago', ':now', ':when'),
      (assign, ':tell', 0),
      (try_begin),
        (neg|faction_slot_eq, ':holder', ':slot', ':hard'), (assign, ':tell', 1),
      (else_try),
        (neg|faction_slot_eq, ':holder', ':soft_slot', ':soft'),
        (neg|is_between, ':ago', 0, coop_politics_soft_ms), (assign, ':tell', 1), # the clock begins anew with every start of the server
      (try_end),
      (try_begin),
        (eq, ':tell', 1),
        (faction_set_slot, ':holder', ':slot', ':hard'), (faction_set_slot, ':holder', ':soft_slot', ':soft'),
        (faction_set_slot, ':holder', ':when_slot', ':now'),
        (assign, ':weight', 0),
        (store_add, ':heard', ':row', 2), # whoever has not come so far hears it anyway
        (try_for_players, ':player', 1),
          (player_is_active, ':player'), (player_slot_ge, ':player', slot_player_coop_state, coop_state_hello_ok),
          (player_slot_ge, ':player', slot_player_coop_politics, ':heard'),
          (call_script, 'script_coop_server_send_politics', ':player', ':row'), (assign, ':weight', reg0),
        (try_end),
        (val_sub, ':room', ':weight'),
      (try_end),
      (val_add, ':row', 1),
    (try_end),
    (faction_set_slot, 'fac_kingdom_1', slot_faction_coop_told_at, ':row'),
    # Whoever has just come hears every row once.
    (try_for_players, ':player', 1),
      (player_is_active, ':player'), (player_slot_ge, ':player', slot_player_coop_state, coop_state_hello_ok),
      (player_get_slot, ':next', ':player', slot_player_coop_politics), (is_between, ':next', 1, 100000), (le, ':next', ':rows'),
      # A scheduled join gets its initial rows on the tick after its quests.
      (this_or_next|player_slot_eq, ':player', slot_player_coop_quest_ready, 1),
      (player_slot_eq, ':player', slot_player_coop_world_state_ms, 0),
      (assign, ':room', 2),
      (try_for_range, ':unused', 0, 12),
        (gt, ':room', 0), (le, ':next', ':rows'),
        (store_sub, ':row', ':next', 1), (call_script, 'script_coop_server_send_politics', ':player', ':row'),
        (val_sub, ':room', reg0), (val_add, ':next', 1),
      (try_end),
      (player_set_slot, ':player', slot_player_coop_politics, ':next'),
    (try_end),
    # Public profiles of the players: only the one that has changed.
    (store_add, ':end', 'p_coop_player_00', coop_max_players),
    (try_for_range, ':party', 'p_coop_player_00', ':end'),
      (party_slot_ge, ':party', slot_party_coop_owner_uid, 1), (party_slot_eq, ':party', slot_party_coop_char_created, 1),
      (store_sub, ':index', ':party', 'p_coop_player_00'), (store_add, ':actor', 'trp_coop_player_00', ':index'),
      (call_script, 'script_coop_read_renown', ':actor'), # Native raises only its own renown slot
  ] + _profile_signature + [
      (store_add, ':slot', slot_faction_coop_told_player, ':index'),
      (neg|faction_slot_eq, 'fac_kingdom_1', ':slot', ':hard'),
      (faction_set_slot, 'fac_kingdom_1', ':slot', ':hard'),
      (store_add, ':seen', slot_player_coop_profile_seen, ':index'),
      (try_for_players, ':player', 1),
        (player_is_active, ':player'), (player_slot_ge, ':player', slot_player_coop_state, coop_state_hello_ok),
        (player_slot_ge, ':player', slot_player_coop_politics, 1),
        (neg|player_slot_eq, ':player', ':seen', ':hard'),
        (call_script, 'script_coop_server_send_profile', ':player', ':party'),
      (try_end),
    (try_end),
  ]),
]

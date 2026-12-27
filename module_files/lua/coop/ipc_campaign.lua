-- Campaign server slot FSM, reserve, start, ready, withdraw, and pool scaling.
return function(M)
  local CFG = M.CFG
  local sqlite3 = M.sqlite3()
  local CMD_NONE, CMD_START, CMD_REINFORCE, CMD_END = CFG.CMD_NONE, CFG.CMD_START, CFG.CMD_REINFORCE, CFG.CMD_END
  local CMD_CRASH, CMD_READY, CMD_SOCIAL, CMD_SOCIAL_RES = CFG.CMD_CRASH, CFG.CMD_READY, CFG.CMD_SOCIAL, CFG.CMD_SOCIAL_RES
  local CMD_DLG, CMD_DLG_START, CMD_DLG_CHOOSE = CFG.CMD_DLG, CFG.CMD_DLG_START, CFG.CMD_DLG_CHOOSE
  local CMD_ORDER_SYNC, CMD_WORLD_SYNC, CMD_KINGDOM_REQ = CFG.CMD_ORDER_SYNC, CFG.CMD_WORLD_SYNC, CFG.CMD_KINGDOM_REQ
  local CMD_WITHDRAW, CMD_WARM = CFG.CMD_WITHDRAW, CFG.CMD_WARM
  local FREE, RESERVED, LOADING, ACTIVE, COMPLETING, CLEANUP = CFG.FREE, CFG.RESERVED, CFG.LOADING, CFG.ACTIVE, CFG.COMPLETING, CFG.CLEANUP
  local MAX_SLOTS, SPARE_SLOTS, DLG_CHUNK, HEARTBEAT_TTL, CHAT_KEEP = CFG.MAX_SLOTS, CFG.SPARE_SLOTS, CFG.DLG_CHUNK, CFG.HEARTBEAT_TTL, CFG.CHAT_KEEP
  local CMD_ALLOWED, CMD_CODE, DLG_SEP = CFG.CMD_ALLOWED, CFG.CMD_CODE, M.DLG_SEP
  local now_sec, log_msg, log_err = M.now_sec, M.log_msg, M.log_err
  local open_db, exec_sql, query, write = M.open_db, M.exec_sql, M.query, M.write
  local transaction, scene_write = M.transaction, M.scene_write
  local next_event, delete_event, push_event = M.next_event, M.delete_event, M.push_event
  local push_event_text, consume_scene_event = M.push_event_text, M.consume_scene_event
  local split_plain, chunks = M.split_plain, M.chunks
  local slot_row, valid_slot, matching, live = M.slot_row, M.valid_slot, M.matching, M.live
  local free_if_idle, queue_crash = M.free_if_idle, M.queue_crash

function M.campaign_init()
  if not open_db() then return 0 end
  M.role, M.campaign_cursor, M.campaign_worlds = "campaign", 0, {}
  return 1
end

-- The Warband save is the authority for which generation belongs to this world.
function M.campaign_recover(slot, bid, generation, world_id)
  if not valid_slot(slot) or not open_db() then return -1 end
  world_id = world_id or 0
  M.campaign_worlds = M.campaign_worlds or {}
  M.campaign_worlds[slot] = world_id
  return transaction(function()
    local row = slot_row(slot)
    if not row or row[7] == 0 then return 0 end
    if matching(row, bid, generation) and row[8] == world_id then
      if not queue_crash(slot, row) then return nil end
      return row[1] == CLEANUP and 0 or 1
    end
    if write("UPDATE events SET target='orphaned' WHERE target='campaign' AND slot=? AND cmd IN (?,?);", slot, CMD_END, CMD_CRASH) == nil
      or write("DELETE FROM events WHERE slot=? AND target<>'orphaned';", slot) == nil
      or write("UPDATE slots SET state=? WHERE slot=?;", CLEANUP, slot) == nil
      or not free_if_idle(slot) then return nil end
    log_msg("Eslesen kampanya kaydi yok; varsa sonuc arsivlendi: slot=" .. slot .. " gen=" .. row[3])
    return 0
  end) or -1
end

-- How many scene servers this world needs right now. The launcher reads the file and starts the missing ones.
function M.scene_pool_tick()
  local seen = now_sec() - HEARTBEAT_TTL
  local alive = query(1, "SELECT COUNT(*) FROM slots WHERE worker>0 AND heartbeat>=?;", seen)
  local free = query(1, "SELECT COUNT(*) FROM slots WHERE state=0 AND busy=0 AND worker>0 AND heartbeat>=?;", seen)
  if not alive or not free then return -1 end
  local want = math.min(MAX_SLOTS, alive[1] + math.max(0, SPARE_SLOTS - free[1]))
  if want == M.pool_want then return want end
  local ok = pcall(function()
    local file = assert(io.open("%storage%/coop_scene_pool.txt", "wb"))
    file:write(tostring(want))
    file:close()
  end)
  if ok then M.pool_want = want end
  return want
end

function M.campaign_poll()
  if not open_db() then return CMD_NONE, 0, 0, 0, 0, 0 end
  if now_sec() ~= M.last_expiry_scan then
    M.last_expiry_scan = now_sec()
    M.scene_pool_tick()
    local expired = query(1, "SELECT slot FROM slots WHERE state IN (1,2,3) AND heartbeat<? LIMIT 1;", now_sec() - HEARTBEAT_TTL)
    if expired then
      transaction(function()
        local row = slot_row(expired[1])
        return row and (live(row) or queue_crash(expired[1], row))
      end)
    end
  end
  local event = next_event("campaign", M.campaign_cursor) or next_event("campaign")
  if not event then return CMD_NONE, 0, 0, 0, 0, 0 end
  local id, cmd, a, b, c, slot, generation = unpack(event)
  M.campaign_cursor = id
  if cmd == CMD_READY or cmd == CMD_END or cmd == CMD_CRASH then
    local row = slot_row(slot)
    local expected = cmd == CMD_READY and ACTIVE or COMPLETING
    if not matching(row, b, generation) or row[8] ~= ((M.campaign_worlds or {})[slot] or 0) or row[1] ~= expected or (cmd == CMD_READY and not live(row)) then
      if cmd == CMD_END or cmd == CMD_CRASH then
        write("UPDATE events SET target='orphaned' WHERE id=?;", id)
      else
        delete_event(id)
      end
      return CMD_NONE, 0, 0, 0, 0, 0
    end
    return cmd, slot, b, c, generation, id
  end
  if not delete_event(id) then return CMD_NONE, 0, 0, 0, 0, 0 end
  return cmd, a, b, c, slot, 0
end

function M.campaign_ack(id, slot, bid, generation)
  if not valid_slot(slot) then return 0 end
  if not open_db() then return 0 end
  return transaction(function()
    local event = query(1, "SELECT cmd FROM events WHERE id=? AND target='campaign' AND slot=? AND b=? AND generation=?;", id, slot, bid, generation)
    if not event then return nil end
    local cmd = event[1]
    if cmd == CMD_READY then return delete_event(id) and 1 or nil end
    local row = slot_row(slot)
    if (cmd ~= CMD_END and cmd ~= CMD_CRASH) or not matching(row, bid, generation) or row[8] ~= ((M.campaign_worlds or {})[slot] or 0) or row[1] ~= COMPLETING then return nil end
    if write("UPDATE slots SET state=? WHERE slot=?;", CLEANUP, slot) ~= 1
      or not delete_event(id) or not free_if_idle(slot) then return nil end
    return 1
  end) or 0
end

function M.campaign_find_free(want_scene, keep_scene)
  if not open_db() then return -1 end
  local row = query(1, [[SELECT s.slot FROM slots s LEFT JOIN slotscene c ON c.slot=s.slot
    WHERE s.state=0 AND s.idle=1 AND s.busy=0 AND s.heartbeat>=?
    ORDER BY CASE WHEN c.scene=? THEN 0 WHEN c.scene=? THEN 2 ELSE 1 END,
      CASE WHEN s.slot=0 AND ?<>? THEN 1 ELSE 0 END, s.slot LIMIT 1;]],
    now_sec() - HEARTBEAT_TTL, want_scene, keep_scene, want_scene, keep_scene)
  return row and row[1] or -1
end

-- A battle is likely: let an idle worker load the scene now. While it loads it is not idle, so no battle can be sent to
-- it. battle_idle makes it available again. Three workers always stay free. Returns the slot, -1 = nothing to do.
function M.campaign_warm(scene, keep_scene)
  if type(scene) ~= "number" or scene <= 0 or not open_db() then return -1 end
  local seen = now_sec() - HEARTBEAT_TTL
  return transaction(function()
    local there = query(1, [[SELECT 1 FROM slots s JOIN slotscene c ON c.slot=s.slot
      WHERE s.state=0 AND s.idle=1 AND s.busy=0 AND s.heartbeat>=? AND c.scene=? LIMIT 1;]], seen, scene)
    if there then return -1 end
    local waiting = query(1, "SELECT 1 FROM events WHERE cmd=? AND a=? LIMIT 1;", CMD_WARM, scene)
    if waiting then return -1 end
    local free = query(1, "SELECT COUNT(*) FROM slots WHERE state=0 AND idle=1 AND busy=0 AND heartbeat>=?;", seen)
    if not free or free[1] < 4 then return -1 end
    local row = query(1, [[SELECT s.slot FROM slots s LEFT JOIN slotscene c ON c.slot=s.slot
      WHERE s.state=0 AND s.idle=1 AND s.busy=0 AND s.heartbeat>=?
      ORDER BY CASE WHEN c.scene=? THEN 0 ELSE 1 END, s.slot DESC LIMIT 1;]], seen, keep_scene)
    if not row or write("UPDATE slots SET idle=0 WHERE slot=? AND state=0 AND idle=1 AND busy=0;", row[1]) ~= 1 then return nil end
    return push_event("battle_" .. row[1], row[1], CMD_WARM, scene, 0, 0, 0) and row[1] or nil
  end, true) or -1
end

function M.campaign_count_ready()
  if not open_db() then return 0 end
  local row = query(1, "SELECT COUNT(*) FROM slots WHERE worker>0 AND heartbeat>=?;", now_sec() - HEARTBEAT_TTL)
  return row and row[1] or 0
end

function M.campaign_reserve(slot, bid, world_id)
  if not valid_slot(slot) or bid <= 0 or not open_db() then return 0 end
  world_id = world_id or 0
  local generation = transaction(function()
    if write([[UPDATE slots SET state=?,busy=1,battle_id=?,world_id=?,generation=generation+1
      WHERE slot=? AND state=0 AND idle=1 AND busy=0 AND heartbeat>=? AND generation<2147483647;]],
      RESERVED, bid, world_id, slot, now_sec() - HEARTBEAT_TTL) ~= 1 then return nil end
    if write("DELETE FROM scene_presence WHERE slot=?;", slot) == nil then return nil end
    local row = slot_row(slot)
    return row and row[3]
  end) or 0
  if generation > 0 then
    M.campaign_worlds = M.campaign_worlds or {}
    M.campaign_worlds[slot] = world_id
  end
  return generation
end

function M.campaign_send_start(slot, bid, generation)
  if not valid_slot(slot) then return 0 end
  if not open_db() then return 0 end
  return transaction(function()
    if write([[UPDATE slots SET state=?,idle=0 WHERE slot=? AND battle_id=? AND generation=? AND state=? AND heartbeat>=?;]],
      LOADING, slot, bid, generation, RESERVED, now_sec() - HEARTBEAT_TTL) ~= 1 then return nil end
    return push_event("battle_" .. slot, slot, CMD_START, bid, 0, 0, generation) and 1 or nil
  end) or 0
end

function M.campaign_is_ready(slot, bid, generation)
  if not valid_slot(slot) then return 0 end
  if not open_db() then return 0 end
  local row = slot_row(slot)
  return matching(row, bid, generation) and row[8] == ((M.campaign_worlds or {})[slot] or 0) and row[1] == ACTIVE and live(row) and 1 or 0
end

-- Presence is asserted by the scene server after admission and START membership.
function M.campaign_scene_presence(slot, bid, generation, uid)
  if M.campaign_is_ready(slot, bid, generation) ~= 1 or uid <= 0 then return 0 end
  local row = query(1, [[SELECT 1 FROM scene_presence p JOIN slots s ON p.slot=s.slot
    WHERE p.slot=? AND p.uid=? AND p.battle_id=? AND p.generation=?
      AND p.worker=s.worker AND p.seen>=?;]], slot, uid, bid, generation, now_sec() - HEARTBEAT_TTL)
  return row and 1 or 0
end

function M.battle_scene_presence(bid, generation, uid)
  if not M.worker or uid <= 0 or not open_db() then return 0 end
  return scene_write(write, [[INSERT OR REPLACE INTO scene_presence(slot,uid,battle_id,generation,worker,seen)
    SELECT slot,?,battle_id,generation,worker,? FROM slots
    WHERE slot=? AND worker=? AND battle_id=? AND generation=? AND state=?;]],
    uid, now_sec(), M.my_slot, M.worker, bid, generation, ACTIVE) or 0
end

function M.campaign_send_reinforce(slot, bid, party_idx, side, generation)
  if not valid_slot(slot) then return 0 end
  if not open_db() then return 0 end
  return transaction(function()
    if M.campaign_is_ready(slot, bid, generation) ~= 1 then return nil end
    return push_event("battle_" .. slot, slot, CMD_REINFORCE, bid, party_idx, side, generation) and 1 or nil
  end) or 0
end

-- Kampanya -> Savas: oyuncu haritaya dondu ama partisi hala savasta gorunuyor
function M.campaign_send_withdraw(slot, bid, party_idx, generation)
  if not valid_slot(slot) then return 0 end
  if not open_db() then return 0 end
  return transaction(function()
    if M.campaign_is_ready(slot, bid, generation) ~= 1 then return nil end
    return push_event("battle_" .. slot, slot, CMD_WITHDRAW, bid, party_idx, generation, generation) and 1 or nil
  end) or 0
end

function M.campaign_cancel(slot, bid, generation)
  if not valid_slot(slot) then return 0 end
  if not open_db() then return 0 end
  return transaction(function()
    local row = slot_row(slot)
    if not matching(row, bid, generation) or row[1] > LOADING then return nil end
    return queue_crash(slot, row) and 1 or nil
  end) or 0
end

-- A worker may die after publishing its complete result file and before END.
function M.campaign_promote_result(id, slot, bid, generation, winner)
  if not valid_slot(slot) then return 0 end
  if (winner ~= 0 and winner ~= 1) or not open_db() then return 0 end
  return transaction(function()
    local row = slot_row(slot)
    if not matching(row, bid, generation) or row[1] ~= COMPLETING then return nil end
    return write([[UPDATE events SET cmd=?,c=? WHERE id=? AND target='campaign'
      AND slot=? AND b=? AND generation=? AND cmd=?;]],
      CMD_END, winner, id, slot, bid, generation, CMD_CRASH) == 1 and 1 or nil
  end) or 0
end
end

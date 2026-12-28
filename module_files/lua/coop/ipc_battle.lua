-- Battle/scene server heartbeat, polling, FSM transitions, and KV events.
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

local function battle_heartbeat()
  local now = now_sec()
  if now - M.last_hb < 3 then return end
  if scene_write(write, "UPDATE slots SET heartbeat=? WHERE slot=? AND worker=?;", now, M.my_slot, M.worker) == 1 then
    M.last_hb = now
  end
end

function M.battle_init(slot)
  if not valid_slot(slot) or not open_db() then return 0 end
  if M.my_slot == slot then
    battle_heartbeat()
    return 1
  end
  local worker = transaction(function()
    if write("INSERT OR IGNORE INTO slots(slot) VALUES (?);", slot) == nil then return nil end
    local row = slot_row(slot)
    if not row then return nil end
    if row[7] == 1 and row[1] == FREE then
      if write("UPDATE slots SET state=? WHERE slot=?;", CLEANUP, slot) == nil then return nil end
    elseif not queue_crash(slot, row) then return nil end
    if write("UPDATE slots SET worker=worker+1,idle=0,heartbeat=? WHERE slot=?;", now_sec(), slot) ~= 1
      or write("DELETE FROM events WHERE target=?;", "battle_" .. slot) == nil then return nil end
    return row[4] + 1
  end)
  if not worker then return 0 end
  M.role, M.my_slot, M.worker = "battle", slot, worker
  M.bid, M.generation, M.ending, M.idle_mission = 0, 0, false, false
  M.chat_cursor = nil
  M.chat_advance()
  M.last_hb = now_sec()
  return 1
end

function M.battle_poll()
  if not M.worker then return CMD_NONE, 0, 0, 0, 0, 0 end
  battle_heartbeat()
  local row = slot_row(M.my_slot)
  if not row then return CMD_NONE, 0, 0, 0, 0, 0 end
  if M.generation > 0 and not M.ending
    and (row[4] ~= M.worker or not matching(row, M.bid, M.generation) or row[1] >= COMPLETING) then
    return CMD_CRASH, M.bid, 0, 0, M.my_slot, M.generation
  end
  if row[4] ~= M.worker then return CMD_NONE, 0, 0, 0, 0, 0 end
  local event = next_event("battle_" .. M.my_slot)
  if not event then
    if M.idle_mission and row[5] == 0 and row[1] == CLEANUP then M.battle_release() end
    return CMD_NONE, 0, 0, 0, 0, 0
  end
  local id, cmd, a, b, c, slot, generation = unpack(event)
  local payload = consume_scene_event(id, cmd == CMD_DLG)
  if not payload then return CMD_NONE, 0, 0, 0, 0, 0 end
  if cmd == CMD_START then
    if M.generation ~= 0 or not matching(row, a, generation) or row[1] ~= LOADING then
      return CMD_NONE, 0, 0, 0, 0, 0
    end
    M.bid, M.generation, M.ending, M.idle_mission = a, generation, false, false
    M.chat_advance() -- v54: advance chat cursor at START so old idle messages never replay, while post-START messages arrive
  elseif cmd == CMD_WARM then
    if M.generation ~= 0 then return CMD_NONE, 0, 0, 0, 0, 0 end
  elseif cmd == CMD_REINFORCE or cmd == CMD_WITHDRAW then
    if M.ending or generation ~= M.generation or not matching(row, a, generation) or row[1] ~= ACTIVE then
      return CMD_NONE, 0, 0, 0, 0, 0
    end
  elseif cmd == CMD_DLG then
    local parts = split_plain(payload, DLG_SEP)
    local items = {}
    for pi = 1, #parts do
      local idx = (pi == 1) and 254 or (pi - 2)
      local ch = chunks(parts[pi], DLG_CHUNK)
      for ci = 1, #ch do
        table.insert(items, {code = idx * 16 + (ci > 1 and 1 or 0), text = ch[ci]})
      end
    end
    M.dlg_items = items
  end
  return cmd, a, b, c, slot, generation
end


local function battle_transition(bid, generation, current_state, new_state, cmd, value)
  if not M.worker or M.ending or bid ~= M.bid or generation ~= M.generation then return 0 end
  return scene_write(transaction, function()
    if write([[UPDATE slots SET state=?,heartbeat=? WHERE slot=? AND worker=?
      AND state=? AND battle_id=? AND generation=?;]],
      new_state, now_sec(), M.my_slot, M.worker, current_state, bid, generation) ~= 1 then return nil end
    return push_event("campaign", M.my_slot, cmd, M.my_slot, bid, value, generation) and 1 or nil
  end, true) or 0
end

function M.battle_send_ready(bid, generation)
  return battle_transition(bid, generation, LOADING, ACTIVE, CMD_READY, 0)
end

-- Savas -> Kampanya: oyuncu ayrildi, savas suruyor. Kilit meseleyse 0 doner, sahne yeniden dener.
function M.battle_send_withdraw(bid, party_idx, generation)
  if not M.worker or M.ending or bid ~= M.bid or generation ~= M.generation then return 0 end
  return scene_write(transaction, function()
    local row = slot_row(M.my_slot)
    if not matching(row, bid, generation) or row[4] ~= M.worker or row[1] ~= ACTIVE then return nil end
    return push_event("campaign", M.my_slot, CMD_WITHDRAW, bid, party_idx, generation, generation) and 1 or nil
  end, true) or 0
end

function M.battle_send_social(uid, packed, center)
  if not M.db and not open_db() then return 0 end
  if M.my_slot < 0 then return 0 end
  if push_event("campaign", M.my_slot, CMD_SOCIAL, uid, packed, center) then return 1 end
  return 0
end

-- Kampanya -> Sahne: NPC isleminin sonucu
function M.campaign_send_social_res(slot, uid, code, value)
  if not valid_slot(slot) then return 0 end
  if not M.db and not open_db() then return 0 end
  slot = tonumber(slot) or -1
  if push_event("battle_" .. tostring(slot), slot, CMD_SOCIAL_RES, uid, code, value) then return 1 end
  return 0
end

function M.battle_send_end(bid, winner, generation)
  if winner ~= 0 and winner ~= 1 then return 0 end
  local ok = battle_transition(bid, generation, ACTIVE, COMPLETING, CMD_END, winner)
  if ok == 1 then M.ending = true end
  return ok
end

function M.battle_release()
  if not M.worker then return 0 end
  return scene_write(transaction, function()
    local row = slot_row(M.my_slot)
    if not row or row[4] ~= M.worker then return nil end
    if M.generation > 0 and not matching(row, M.bid, M.generation) then return nil end
    if row[1] == LOADING or row[1] == ACTIVE then return nil end
    if write("UPDATE slots SET idle=1,heartbeat=? WHERE slot=?;", now_sec(), M.my_slot) ~= 1
      or not free_if_idle(M.my_slot) then return nil end
    return 1
  end, true) or 0
end

function M.battle_idle(scene_id)
  if not M.worker then return 0 end
  local recorded = scene_write(write, [[INSERT OR REPLACE INTO slotscene(slot,scene)
    SELECT slot,? FROM slots WHERE slot=? AND worker=?;]], scene_id, M.my_slot, M.worker)
  if recorded ~= 1 or M.battle_release() ~= 1 then return 0 end
  M.bid, M.generation, M.ending, M.idle_mission = 0, 0, false, true
  return 1
end


local function ensure_v19_tables()
  if not M.db then return false end
  M.db:exec([[
    CREATE TABLE IF NOT EXISTS kv_payload (
      eid INTEGER NOT NULL,
      k TEXT NOT NULL,
      v TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_kv_eid ON kv_payload(eid);
  ]])
  return true
end

local function push_event_kv(target, slot, cmd, a, b, c, kv_list)
  if not M.db and not open_db() then return false end
  ensure_v19_tables()
  local began = exec_sql("BEGIN IMMEDIATE;")
  if not began then return false end
  local ok = push_event(target, slot, cmd, a, b, c)
  if ok and type(kv_list) == "table" then
    local eid = M.db:last_insert_rowid()
    local st = M.db:prepare("INSERT INTO kv_payload (eid, k, v) VALUES (?, ?, ?);")
    if st then
      for i = 1, #kv_list do
        local row = kv_list[i]
        if type(row) == "table" then
          st:bind_values(eid, tostring(row[1] or ""), tostring(row[2] or ""))
          local rc = st:step()
          if rc ~= sqlite3.DONE then
            log_err("kv_payload INSERT basarisiz: " .. tostring(M.db:errmsg()))
            ok = false
            break
          end
          st:reset()
        end
      end
      st:finalize()
    else
      ok = false
    end
  end
  if ok then
    if not exec_sql("COMMIT;") then
      exec_sql("ROLLBACK;")
      return false
    end
  else
    exec_sql("ROLLBACK;")
  end
  return ok
end

local function take_event_kv(eid)
  local out = {}
  if not M.db or not eid then return out end
  ensure_v19_tables()
  local st = M.db:prepare("SELECT k, v FROM kv_payload WHERE eid = ?;")
  if st then
    st:bind_values(eid)
    while st:step() == sqlite3.ROW do
      local k = tostring(st:get_value(0) or "")
      local v = tostring(st:get_value(1) or "")
      if k ~= "" then out[k] = v end
    end
    st:finalize()
  end
  local del = M.db:prepare("DELETE FROM kv_payload WHERE eid = ?;")
  if del then
    del:bind_values(eid)
    del:step()
    del:finalize()
  end
  return out
end

M.last_kv = {}

function M.kv_get(key, default_val)
  if M.last_kv and M.last_kv[tostring(key)] ~= nil then
    return M.last_kv[tostring(key)]
  end
  return tostring(default_val or "")
end

-- Savas sunucusu -> Kampanya: cephe/birlik emri bildirimi (cmd = 11)
function M.battle_send_tactical_order(battle_id, side, grp, ord)
  if not M.db and not open_db() then return 0 end
  if M.my_slot < 0 then return 0 end
  local packed = (tonumber(side) or 0) * 16 + (tonumber(grp) or 0)
  if push_event("campaign", M.my_slot, CMD_ORDER_SYNC, tonumber(battle_id) or 0, packed, tonumber(ord) or 0) then
    return 1
  end
  return 0
end

-- Kampanya -> Savas: destek / taraf / lord-vasal-dirlik durum guncellemesi (cmd = 12)
function M.campaign_send_world_sync(slot, uid, code, val)
  if not valid_slot(slot) then return 0 end
  if not M.db and not open_db() then return 0 end
  slot = tonumber(slot) or -1
  if push_event("battle_" .. tostring(slot), slot, CMD_WORLD_SYNC, tonumber(uid) or 0, tonumber(code) or 0, tonumber(val) or 0) then
    return 1
  end
  return 0
end

-- Sahne -> Kampanya: krallik / parali asker kontrat / vasallik / dirlik talebi (cmd = 13)
function M.battle_send_kingdom_req(uid, req_type, arg1, arg2)
  if not M.db and not open_db() then return 0 end
  if M.my_slot < 0 then return 0 end
  local packed = (tonumber(req_type) or 0) * 65536 + ((tonumber(arg1) or 0) % 65536)
  if push_event("campaign", M.my_slot, CMD_KINGDOM_REQ, tonumber(uid) or 0, packed, tonumber(arg2) or 0) then
    return 1
  end
  return 0
end

-- ===================== v20: KAMPANYA HARITASI DOGRUDAN DIYALOG PARCALAYICI =====================
end

-- Dialog chunking, menu notes, cross-scene chat, and tx_log idempotency.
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

function M.battle_dlg_count()
  return #M.dlg_items
end

function M.battle_dlg_code(k)
  local it = M.dlg_items[(tonumber(k) or 0) + 1]
  if not it then return 0 end
  return it.code
end

function M.battle_dlg_text(k)
  local it = M.dlg_items[(tonumber(k) or 0) + 1]
  if not it then return "" end
  return it.text
end

function M.battle_send_dlg_start(uid, troop, packed)
  if not M.db and not open_db() then return 0 end
  if M.my_slot < 0 then return 0 end
  if push_event("campaign", M.my_slot, CMD_DLG_START, uid, troop, packed) then return 1 end
  return 0
end

function M.battle_send_dlg_choose(uid, idx)
  if not M.db and not open_db() then return 0 end
  if M.my_slot < 0 then return 0 end
  if push_event("campaign", M.my_slot, CMD_DLG_CHOOSE, uid, idx, 0) then return 1 end
  return 0
end

-- ===================== KAMPANYA: DIYALOG PAKETI =====================

function M.dlg_clear()
  M.dlg = { line = {}, opts = {}, notes = {} }
  return 1
end

function M.dlg_add_line(s)
  table.insert(M.dlg.line, tostring(s or ""))
  return 1
end

function M.dlg_add_opt(s)
  table.insert(M.dlg.opts, tostring(s or ""))
  return 1
end

function M.dlg_add_note(s)
  table.insert(M.dlg.notes, tostring(s or ""))
  return 1
end

-- Menu koprusu: adim sirasinda biriken bildirimler (her biri tek ag mesajina sigar)
function M.mnu_note_count()
  return #M.dlg.notes
end

function M.mnu_note(k)
  local note = M.dlg.notes[(tonumber(k) or 0) + 1]
  return chunks((string.gsub(note or "", DLG_SEP, " ")), 360)[1]
end

function M.mnu_note_clear()
  M.dlg.notes = {}
  return 1
end

function M.campaign_send_dlg(slot, uid, b, c)
  if not valid_slot(slot) then return 0 end
  if not M.db and not open_db() then return 0 end
  slot = tonumber(slot) or -1
  local text = table.concat(M.dlg.line, "^^")
  if #M.dlg.notes > 0 then
    text = text .. "^^(" .. table.concat(M.dlg.notes, ")^(") .. ")"
  end
  local parts = { (string.gsub(text, DLG_SEP, " ")) }
  for i = 1, #M.dlg.opts do
    table.insert(parts, (string.gsub(M.dlg.opts[i], DLG_SEP, " ")))
  end
  local payload = table.concat(parts, DLG_SEP)
  if push_event_text("battle_" .. tostring(slot), slot, CMD_DLG, uid, b, c, payload) then return 1 end
  return 0
end


M.map_dlg_items = {}

function M.dlg_map_build()
  local text = table.concat(M.dlg.line, "^^")
  if #M.dlg.notes > 0 then
    text = text .. "^^(" .. table.concat(M.dlg.notes, ")^(") .. ")"
  end
  local parts = { (string.gsub(text, DLG_SEP, " ")) }
  for i = 1, #M.dlg.opts do
    table.insert(parts, (string.gsub(M.dlg.opts[i], DLG_SEP, " ")))
  end
  local items = {}
  for pi = 1, #parts do
    local idx = (pi == 1) and 254 or (pi - 2)
    local ch = chunks(parts[pi], DLG_CHUNK)
    for ci = 1, #ch do
      local app = (ci > 1) and 1 or 0
      table.insert(items, { code = idx * 16 + app, text = ch[ci] })
    end
  end
  M.map_dlg_items = items
  return #items
end

function M.dlg_map_count()
  return #M.map_dlg_items
end

function M.dlg_map_code(k)
  local it = M.map_dlg_items[(tonumber(k) or 0) + 1]
  if not it then return 0 end
  return it.code
end

function M.dlg_map_text(k)
  local it = M.map_dlg_items[(tonumber(k) or 0) + 1]
  if not it then return "" end
  return it.text
end

-- v41: Oyuncularin yazdiklari. Harita (kaynak 0) ve her sahne (yuva + 1) ayni tabloya yazar, herkes otekilerin satirini okur.
-- Bir satir kaybolabilir, savasin olaylarini hic etkilemez: ayri tablo, beklemeyen yazma.
local CHAT_KEEP = 200
local function chat_ready()
  if M.chat_cursor then return true end
  if not M.db then return false end
  if not exec_sql("CREATE TABLE IF NOT EXISTS chat_line (id INTEGER PRIMARY KEY AUTOINCREMENT, src INTEGER NOT NULL, kind INTEGER NOT NULL DEFAULT 0, who TEXT NOT NULL, body TEXT NOT NULL);") then return false end
  local row = query(1, "SELECT COALESCE(MAX(id), 0) FROM chat_line;")
  if not row then return false end
  M.chat_cursor = tonumber(row[1]) or 0
  return true
end

function M.chat_advance()
  M.chat_cursor = nil
  return chat_ready()
end

function M.chat_put(src, kind, who, body)
  if not chat_ready() then return 0 end
  local done = scene_write(write, "INSERT INTO chat_line(src, kind, who, body) VALUES (?, ?, ?, ?);",
    tonumber(src) or 0, tonumber(kind) or 0, string.sub(tostring(who or ""), 1, 96), string.sub(tostring(body or ""), 1, 240))
  if done ~= 1 then return 0 end
  scene_write(write, "DELETE FROM chat_line WHERE id <= (SELECT MAX(id) FROM chat_line) - ?;", CHAT_KEEP)
  return 1
end

-- 0 = yeni satir yok, yoksa tur + 1, ad, yazi
function M.chat_next(src)
  if not chat_ready() then return 0, "", "" end
  local row = query(4, "SELECT id, kind, who, body FROM chat_line WHERE id > ? AND src <> ? ORDER BY id LIMIT 1;", M.chat_cursor, tonumber(src) or 0)
  if not row then return 0, "", "" end
  M.chat_cursor = tonumber(row[1]) or M.chat_cursor
  return (tonumber(row[2]) or 0) + 1, tostring(row[3]), tostring(row[4])
end

-- Faz 2: Atomik SQLite tx_log idempotency & crash-recovery kaydi
function M.tx_record(uid, req_id, kind)
  if not M.db and not open_db() then return 0 end
  uid = tonumber(uid) or 0
  req_id = tonumber(req_id) or 0
  kind = tonumber(kind) or 0
  if uid <= 0 or req_id <= 0 then return 0 end
  if M.db:exec("BEGIN IMMEDIATE;") ~= sqlite3.OK then return 0 end
  local st = M.db:prepare("INSERT OR IGNORE INTO tx_log (uid, req_id, kind, status, ts) VALUES (?, ?, ?, 1, ?);")
  if not st then
    M.db:exec("ROLLBACK;")
    return 0
  end
  st:bind_values(uid, req_id, kind, now_sec())
  local rc = st:step()
  st:finalize()
  if rc ~= sqlite3.DONE then
    M.db:exec("ROLLBACK;")
    return 0
  end
  local ch = M.db:changes()
  if M.db:exec("COMMIT;") ~= sqlite3.OK then
    M.db:exec("ROLLBACK;")
    return 0
  end
  return (ch > 0) and 1 or 0
end
end

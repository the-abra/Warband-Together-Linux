-- Cross-platform hybrid control channel (control_queue + coop_cmd.txt).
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

-- Faz 2 (Linux / Proton GE / Docker): Ortak kontrol kanali (coop_cmd)
-- AttachConsole gerektirmeden save / pause / resume / ping komutlarini tasir.
local CMD_ALLOWED = { save = true, pause = true, resume = true, ping = true, tick = true }
local CMD_CODE = { none = 0, tick = 1, save = 2, pause = 3, resume = 4, ping = 5 }

local function control_ready()
  if not M.db and not open_db() then return false end
  return exec_sql([[
    CREATE TABLE IF NOT EXISTS control_queue (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      cmd TEXT NOT NULL,
      status INTEGER NOT NULL DEFAULT 0,
      created_at INTEGER NOT NULL DEFAULT 0,
      acked_at INTEGER NOT NULL DEFAULT 0
    );
  ]])
end

function M.cmd_push(cmd)
  cmd = tostring(cmd or ""):lower()
  if not CMD_ALLOWED[cmd] then return 0 end
  if not control_ready() then return 0 end
  local st = M.db:prepare("INSERT INTO control_queue(cmd, status, created_at) VALUES (?, 0, ?);")
  if not st then return 0 end
  st:bind_values(cmd, now_sec())
  local rc = st:step()
  st:finalize()
  if rc ~= sqlite3.DONE then return 0 end
  return M.db:last_insert_rowid() or 1
end

-- Donus: kod (0=yok, 1=tick, 2=save, 3=pause, 4=resume, 5=ping), id, cmd_adi
function M.cmd_poll()
  if not control_ready() then return 0, 0, "" end
  local row = query(2, "SELECT id, cmd FROM control_queue WHERE status = 0 ORDER BY id LIMIT 1;")
  if not row then return 0, 0, "" end
  local id = tonumber(row[1]) or 0
  local cmd = tostring(row[2] or ""):lower()
  return CMD_CODE[cmd] or 0, id, cmd
end

function M.cmd_ack(id, status)
  if not control_ready() then return 0 end
  id = tonumber(id) or 0
  status = tonumber(status) or 1
  if id <= 0 then return 0 end
  local st = M.db:prepare("UPDATE control_queue SET status = ?, acked_at = ? WHERE id = ?;")
  if not st then return 0 end
  st:bind_values(status, now_sec(), id)
  local rc = st:step()
  st:finalize()
  if rc ~= sqlite3.DONE then return 0 end
  return 1
end

-- Dosya tabanli yedek kanal: %storage%/coop_cmd.txt (ilk satirda tek komut)
function M.cmd_file_read()
  local path = "%storage%/coop_cmd.txt"
  local file = io.open(path, "rb")
  if not file then return 0, "" end
  local line = file:read("*l")
  file:close()
  if not line then return 0, "" end
  local cmd = line:gsub("^%s+", ""):gsub("%s+$", ""):lower()
  if not CMD_ALLOWED[cmd] then return 0, "" end
  local clear = io.open(path, "wb")
  if clear then
    clear:write("")
    clear:close()
  end
  return CMD_CODE[cmd] or 0, cmd
end
end

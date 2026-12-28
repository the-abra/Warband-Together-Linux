-- SQLite connection, WAL migrations, shared helpers, and config constants.
local function load_cfg()
  local ok, m = pcall(require, "coop.config_generated")
  if ok and m then return m end
  ok, m = pcall(require, "lua.coop.config_generated")
  if ok and m then return m end
  error("cannot load coop.config_generated")
end

local CFG = load_cfg()
local ok_sql, sqlite3 = pcall(require, "lsqlite3")

local M = {
  db = nil,
  db_path = "",
  role = "none",
  my_slot = -1,
  last_hb = 0,
  last_err_time = -100,
  err_suppressed = 0,
  seen_slots = {},
  dlg = { line = {}, opts = {}, notes = {} },
  dlg_items = {},
  last_kv = {},
  map_dlg_items = {},
  CFG = CFG,
}

local CMD_NONE, CMD_START, CMD_REINFORCE, CMD_END = CFG.CMD_NONE, CFG.CMD_START, CFG.CMD_REINFORCE, CFG.CMD_END
local CMD_CRASH, CMD_READY, CMD_SOCIAL, CMD_SOCIAL_RES = CFG.CMD_CRASH, CFG.CMD_READY, CFG.CMD_SOCIAL, CFG.CMD_SOCIAL_RES
local CMD_DLG, CMD_DLG_START, CMD_DLG_CHOOSE = CFG.CMD_DLG, CFG.CMD_DLG_START, CFG.CMD_DLG_CHOOSE
local CMD_ORDER_SYNC, CMD_WORLD_SYNC, CMD_KINGDOM_REQ = CFG.CMD_ORDER_SYNC, CFG.CMD_WORLD_SYNC, CFG.CMD_KINGDOM_REQ
local CMD_WITHDRAW, CMD_WARM = CFG.CMD_WITHDRAW, CFG.CMD_WARM
local FREE, RESERVED, LOADING, ACTIVE, COMPLETING, CLEANUP = CFG.FREE, CFG.RESERVED, CFG.LOADING, CFG.ACTIVE, CFG.COMPLETING, CFG.CLEANUP
local MAX_SLOTS, SPARE_SLOTS, DLG_CHUNK, HEARTBEAT_TTL = CFG.MAX_SLOTS, CFG.SPARE_SLOTS, CFG.DLG_CHUNK, CFG.HEARTBEAT_TTL
local DLG_SEP = "\31"

local function now_sec()
  return os.time()
end

local function log_msg(msg)
  if print then
    print("[COOP-LUA] " .. tostring(msg))
  end
end

local function log_err(msg)
  local t = now_sec()
  if t - M.last_err_time >= 10 then
    local extra = M.err_suppressed > 0 and (" (ozet=" .. tostring(M.err_suppressed) .. ")") or ""
    log_msg("HATA: " .. tostring(msg) .. extra)
    M.last_err_time = t
    M.err_suppressed = 0
  else
    M.err_suppressed = M.err_suppressed + 1
  end
end

local function add_missing_columns(db, name, definitions)
  local info = db:prepare("PRAGMA table_info(" .. name .. ");")
  if not info then return false end
  local present = {}
  local rc = info:step()
  while rc == sqlite3.ROW do
    present[info:get_value(1)] = true
    rc = info:step()
  end
  info:finalize()
  if rc ~= sqlite3.DONE then return false end
  for _, column in ipairs(definitions) do
    if not present[column] then
      local sql = "ALTER TABLE " .. name .. " ADD COLUMN " .. column .. " INTEGER NOT NULL DEFAULT 0;"
      if db:exec(sql) ~= sqlite3.OK then return false end
    end
  end
  return true
end

local function migrate(db)
  if db:exec([[
    PRAGMA busy_timeout=1000;
    PRAGMA journal_mode=WAL;
    PRAGMA synchronous=NORMAL;
    PRAGMA temp_store=MEMORY;
    PRAGMA cache_size=-8000;
  ]]) ~= sqlite3.OK then return false end
  if db:exec("BEGIN IMMEDIATE;") ~= sqlite3.OK then return false end
  local ok = db:exec([[
    CREATE TABLE IF NOT EXISTS slots (
      slot INTEGER PRIMARY KEY,
      busy INTEGER NOT NULL DEFAULT 0,
      battle_id INTEGER NOT NULL DEFAULT 0,
      heartbeat INTEGER NOT NULL DEFAULT 0,
      state INTEGER NOT NULL DEFAULT 0,
      generation INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS tx_log (
      uid INTEGER NOT NULL,
      req_id INTEGER NOT NULL,
      kind INTEGER NOT NULL DEFAULT 0,
      status INTEGER NOT NULL DEFAULT 1,
      ts INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY (uid, req_id)
    );
    CREATE INDEX IF NOT EXISTS idx_tx_log_ts ON tx_log(ts);
    CREATE TABLE IF NOT EXISTS slotscene (
      slot INTEGER PRIMARY KEY,
      scene INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS scene_presence (
      slot INTEGER NOT NULL, uid INTEGER NOT NULL,
      battle_id INTEGER NOT NULL, generation INTEGER NOT NULL,
      worker INTEGER NOT NULL, seen INTEGER NOT NULL,
      PRIMARY KEY (slot, uid)
    );
    CREATE TABLE IF NOT EXISTS dlgtext (
      eid INTEGER PRIMARY KEY,
      payload TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      target TEXT NOT NULL,
      slot INTEGER NOT NULL,
      cmd INTEGER NOT NULL,
      a INTEGER NOT NULL DEFAULT 0,
      b INTEGER NOT NULL DEFAULT 0,
      c INTEGER NOT NULL DEFAULT 0
    );
    CREATE TRIGGER IF NOT EXISTS cleanup_event_dialog AFTER DELETE ON events
      BEGIN DELETE FROM dlgtext WHERE eid=OLD.id; END;
    DELETE FROM dlgtext WHERE NOT EXISTS (SELECT 1 FROM events WHERE id=eid);
  ]]) == sqlite3.OK
  ok = ok
    and add_missing_columns(db, "slots", {"state", "generation", "worker", "idle", "world_id"})
    and add_missing_columns(db, "events", {"generation"})
    and db:exec("CREATE INDEX IF NOT EXISTS idx_events_target_id ON events(target, id);") == sqlite3.OK
  if ok and db:exec("COMMIT;") == sqlite3.OK then return true end
  local err = db:errmsg()
  db:exec("ROLLBACK;")
  log_err("SQLite migrasyonu geri alindi: " .. tostring(err))
  return false
end

local function open_db()
  if M.db then return true end
  if not ok_sql or not sqlite3 then
    log_err("lsqlite3 yuklenemedi: " .. tostring(sqlite3))
    return false
  end
  local path = "%storage%/coop_battle_ipc.db"
  local db, code, errmsg = sqlite3.open(path)
  if not db then
    log_err("SQLite acilamadi (" .. path .. "): " .. tostring(errmsg or code))
    return false
  end
  if not migrate(db) then
    log_err("SQLite semasi hazir degil: " .. tostring(db:errmsg()))
    db:close()
    return false
  end
  M.db = db
  M.db_path = path
  return true
end

local function exec_sql(sql)
  if not M.db then return false end
  local rc = M.db:exec(sql)
  if rc ~= sqlite3.OK then
    log_err("SQL hata (" .. tostring(rc) .. "): " .. tostring(M.db:errmsg()))
    return false
  end
  return true
end

local function query(columns, sql, ...)
  local stmt = M.db:prepare(sql)
  if not stmt then return nil end
  stmt:bind_values(...)
  local rc = stmt:step()
  local row
  if rc == sqlite3.ROW then
    row = {}
    for i = 1, columns do row[i] = stmt:get_value(i - 1) end
  end
  stmt:finalize()
  return row
end

local function write(sql, ...)
  local stmt = M.db:prepare(sql)
  if not stmt then return nil end
  stmt:bind_values(...)
  local rc = stmt:step()
  stmt:finalize()
  if rc ~= sqlite3.DONE then return nil end
  return M.db:changes()
end

local function transaction(fn, retry_busy)
  if not M.db then return nil end
  local rc = M.db:exec("BEGIN IMMEDIATE;")
  if rc ~= sqlite3.OK then
    if not retry_busy or rc ~= (sqlite3.BUSY or 5) then
      log_err("SQL hata (" .. tostring(rc) .. "): " .. tostring(M.db:errmsg()))
    end
    return nil
  end
  local ok, result = pcall(fn)
  if ok and result and exec_sql("COMMIT;") then return result end
  exec_sql("ROLLBACK;")
  if not ok then log_err(result) end
  return nil
end

-- A mission trigger must retry a contended write on another tick.
local function scene_write(fn, ...)
  if not exec_sql("PRAGMA busy_timeout=0;") then return nil end
  local ok, result = pcall(fn, ...)
  exec_sql("PRAGMA busy_timeout=1000;")
  if not ok then
    log_err(result)
    return nil
  end
  return result
end

local function next_event(target, after)
  return query(7, "SELECT id, cmd, a, b, c, slot, generation FROM events WHERE target = ? AND id > ? ORDER BY id LIMIT 1;", target, after or 0)
end

local function delete_event(id)
  return write("DELETE FROM events WHERE id = ?;", id) == 1
end

local function push_event(target, slot, cmd, a, b, c, generation)
  if not M.db then return false end
  local stmt = M.db:prepare("INSERT INTO events (target, slot, cmd, a, b, c, generation) VALUES (?, ?, ?, ?, ?, ?, ?);")
  if not stmt then
    log_err("INSERT hazirlanamadi: " .. tostring(M.db:errmsg()))
    return false
  end
  stmt:bind_values(target, tonumber(slot) or 0, tonumber(cmd) or 0, tonumber(a) or 0, tonumber(b) or 0, tonumber(c) or 0, generation or 0)
  local rc = stmt:step()
  stmt:finalize()
  if rc ~= sqlite3.DONE then
    log_err("INSERT basarisiz: " .. tostring(M.db:errmsg()))
    return false
  end
  return true
end

-- Metinli olay: once olay, sonra ayni kimlikle metin (atomik islem, hata olursa ROLLBACK)
local function push_event_text(target, slot, cmd, a, b, c, text)
  if not M.db then return false end
  local began = exec_sql("BEGIN IMMEDIATE;")
  if not began then return false end
  local ok = push_event(target, slot, cmd, a, b, c)
  if ok then
    local eid = M.db:last_insert_rowid()
    local st = M.db:prepare("INSERT OR REPLACE INTO dlgtext (eid, payload) VALUES (?, ?);")
    if st then
      st:bind_values(eid, tostring(text or ""))
      local rc = st:step()
      st:finalize()
      if rc ~= sqlite3.DONE then
        log_err("dlgtext INSERT basarisiz: " .. tostring(M.db:errmsg()))
        ok = false
      end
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

local function consume_scene_event(id, has_text)
  if not has_text then return scene_write(delete_event, id) end
  return scene_write(transaction, function()
    local row = query(1, "SELECT payload FROM dlgtext WHERE eid=?;", id)
    if not delete_event(id) or write("DELETE FROM dlgtext WHERE eid=?;", id) == nil then return nil end
    return row and tostring(row[1]) or ""
  end, true)
end

local function split_plain(s, sep)
  local res = {}
  local pos = 1
  while true do
    local i = string.find(s, sep, pos, true)
    if not i then
      table.insert(res, string.sub(s, pos))
      break
    end
    table.insert(res, string.sub(s, pos, i - 1))
    pos = i + #sep
  end
  return res
end

-- UTF-8 karakterini bolmeden en fazla n baytlik parcalara ayir
local function chunks(s, n)
  local res = {}
  local len = #s
  local pos = 1
  if len == 0 then return { "" } end
  while pos <= len do
    local e = pos + n - 1
    if e >= len then
      e = len
    else
      while e > pos do
        local nb = string.byte(s, e + 1)
        if nb and nb >= 0x80 and nb < 0xC0 then e = e - 1 else break end
      end
    end
    table.insert(res, string.sub(s, pos, e))
    pos = e + 1
  end
  return res
end

local function slot_row(slot)
  return query(8, "SELECT state,battle_id,generation,worker,idle,heartbeat,busy,world_id FROM slots WHERE slot=?;", slot)
end
local function valid_slot(slot)
  return type(slot) == "number" and slot >= 0 and slot < MAX_SLOTS and slot == math.floor(slot)
end
local function matching(row, bid, generation)
  return row and generation and generation > 0 and row[2] == bid and row[3] == generation
end
local function live(row)
  return row and row[6] and (now_sec() - row[6] <= HEARTBEAT_TTL)
end
local function free_if_idle(slot)
  return write("UPDATE slots SET state=?,busy=0,battle_id=0,worker=0,idle=0,world_id=0 WHERE slot=? AND state=?;", FREE, slot, CLEANUP)
end
local function queue_crash(slot, row)
  return row and push_event("campaign", slot, CMD_CRASH, row[2], 0, 0, row[3])
end

M.sqlite3 = function() return sqlite3 end
M.ok_sql = function() return ok_sql end
M.now_sec, M.log_msg, M.log_err = now_sec, log_msg, log_err
M.open_db, M.exec_sql, M.query, M.write = open_db, exec_sql, query, write
M.transaction, M.scene_write = transaction, scene_write
M.next_event, M.delete_event, M.push_event = next_event, delete_event, push_event
M.push_event_text, M.consume_scene_event = push_event_text, consume_scene_event
M.split_plain, M.chunks = split_plain, chunks
M.slot_row, M.valid_slot, M.matching, M.live = slot_row, valid_slot, matching, live
M.free_if_idle, M.queue_crash = free_if_idle, queue_crash
M.DLG_SEP = DLG_SEP
return M

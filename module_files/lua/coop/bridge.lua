-- Global WSE2 lua_call bridge wrappers for dialogs, quests, metrics, chat, and texts.
return function(coop, safe_call)
-- ===== v14 Native diyalog koprusu =====
-- Only transient dialogue registers. A fresh start clears the registers
-- before reading any choices. No handles go into a Warband save.
local dialog_strings = {}
local unpack_strings = table.unpack or unpack
function coop_dlg_save_strings(actor, base, ...)
  if base == 0 then dialog_strings[actor] = {} end
  dialog_strings[actor][base] = {...}
end

function coop_dlg_load_strings(actor, base)
  local page = dialog_strings[actor] and dialog_strings[actor][base]
  if page then return unpack_strings(page, 1, base == 64 and 4 or 8) end
  return "", "", "", "", "", "", "", ""
end

function coop_dlg_clear()
  return safe_call(coop.ipc and coop.ipc.dlg_clear)
end

function coop_dlg_add_line(s)
  return safe_call(coop.ipc and coop.ipc.dlg_add_line, s)
end

function coop_dlg_add_opt(s)
  return safe_call(coop.ipc and coop.ipc.dlg_add_opt, s)
end

function coop_dlg_add_note(s)
  return safe_call(coop.ipc and coop.ipc.dlg_add_note, s)
end

function coop_ipc_campaign_send_dlg(slot, uid, b, c)
  return safe_call(coop.ipc and coop.ipc.campaign_send_dlg, slot, uid, b, c)
end

function coop_ipc_battle_send_dlg_start(uid, troop, packed)
  return safe_call(coop.ipc and coop.ipc.battle_send_dlg_start, uid, troop, packed)
end

function coop_ipc_battle_send_dlg_choose(uid, idx)
  return safe_call(coop.ipc and coop.ipc.battle_send_dlg_choose, uid, idx)
end

function coop_ipc_battle_dlg_count()
  return safe_call(coop.ipc and coop.ipc.battle_dlg_count)
end

function coop_ipc_battle_dlg_code(k)
  return safe_call(coop.ipc and coop.ipc.battle_dlg_code, k)
end

function coop_ipc_battle_dlg_text(k)
  local ok, r = pcall(function()
    if not coop.ipc then return "" end
    return coop.ipc.battle_dlg_text(k)
  end)
  if ok and type(r) == "string" then return r end
  if not ok then print("[COOP-LUA] HATA: " .. tostring(r)) end
  return ""
end

-- ===== v19: Taktik emir, dunya/dirlik senkron ve parali asker/krallik koprusu =====
function coop_ipc_battle_send_tactical_order(battle_id, side, grp, ord)
  return safe_call(coop.ipc and coop.ipc.battle_send_tactical_order, battle_id, side, grp, ord)
end

function coop_ipc_campaign_send_world_sync(slot, uid, code, val)
  return safe_call(coop.ipc and coop.ipc.campaign_send_world_sync, slot, uid, code, val)
end

function coop_ipc_battle_send_kingdom_req(uid, req_type, arg1, arg2)
  return safe_call(coop.ipc and coop.ipc.battle_send_kingdom_req, uid, req_type, arg1, arg2)
end

-- ===== v20: Kampanya haritasi uzerinde dogrudan Native diyalog parcalayici =====
function coop_dlg_map_build()
  return safe_call(coop.ipc and coop.ipc.dlg_map_build)
end

function coop_dlg_map_count()
  return safe_call(coop.ipc and coop.ipc.dlg_map_count)
end

function coop_dlg_map_code(k)
  return safe_call(coop.ipc and coop.ipc.dlg_map_code, k)
end

function coop_dlg_map_text(k)
  local ok, r = pcall(function()
    if not coop.ipc then return "" end
    return coop.ipc.dlg_map_text(k)
  end)
  if ok and type(r) == "string" then return r end
  if not ok then print("[COOP-LUA] HATA: " .. tostring(r)) end
  return ""
end

-- ===== Paket A: Native menu koprusu =====
function coop_mnu_note_count()
  return safe_call(coop.ipc and coop.ipc.mnu_note_count)
end

function coop_mnu_note(k)
  if not coop.ipc then return "" end
  local ok, r = pcall(coop.ipc.mnu_note, k)
  if ok and type(r) == "string" then return r end
  if not ok then print("[COOP-LUA] HATA: " .. tostring(r)) end
  return ""
end

function coop_mnu_note_clear()
  return safe_call(coop.ipc and coop.ipc.mnu_note_clear)
end

print("[COOP-LUA] main.lua yuklendi (ipc=" .. tostring(coop.ipc ~= nil) .. ")")

function coop_ipc_tx_record(uid, req_id, kind)
  return safe_call(coop.ipc and coop.ipc.tx_record, uid, req_id, kind)
end


-- Session-only grants from the local dedicated console. No save or packet data.
local test_uids, test_all = {}, false
function coop_test_grant(command)
  local uid = tonumber(string.match(command or "", "^wt_test_uid_(%d+)$"))
  if not uid or uid <= 0 or uid > 2147483647 then return 0 end
  test_uids[uid] = true
  return 1
end

-- Read only the dedicated campaign's launcher-generated local INI value.
-- "all" = everybody in this test world. The launcher writes it when no players are named.
function coop_test_config(list)
  test_uids = {}
  test_all = list == "all"
  for field in string.gmatch(tostring(list or ""), "[^,]+") do
    if string.match(field, "^%d+$") then coop_test_grant("wt_test_uid_" .. field) end
  end
  return 1
end

function coop_test_allowed(uid)
  return (test_uids[uid] or (test_all and uid > 0)) and 1 or 0
end

-- ===== Paket 3A: gorev metni <-> kayit slotlari (slot basina 3 bayt) =====
-- Lua yalniz cevirir, kalici kopya Warband kaydindaki gorev slotlarindadir.
local quest_text, quest_parts = "", {}
function coop_quest_text_pack(s, max_slots)
  s = tostring(s or ""):gsub("%z", "")
  local limit = max_slots * 3
  if #s > limit then
    -- UTF-8 harfini ortadan bolme
    while limit > 0 and s:byte(limit + 1) >= 128 and s:byte(limit + 1) < 192 do limit = limit - 1 end
    s = s:sub(1, limit)
  end
  quest_text = s
  return math.ceil(#s / 3)
end

function coop_quest_text_chunk(i)
  local a, b, c = quest_text:byte(i * 3 + 1, i * 3 + 3)
  return (a or 0) + (b or 0) * 256 + (c or 0) * 65536
end

function coop_quest_text_begin()
  quest_parts = {}
  return 0
end

function coop_quest_text_add(v)
  local a, b, c = v % 256, math.floor(v / 256) % 256, math.floor(v / 65536) % 256
  quest_parts[#quest_parts + 1] = string.char(a) .. (b > 0 and string.char(b) or "") .. (c > 0 and string.char(c) or "")
  return 0
end

function coop_quest_text_end()
  return table.concat(quest_parts)
end

-- Size of a world file in bytes, -1 when WSE2 does not let Lua open it.
function coop_save_size(slot)
  if type(slot) ~= "number" or slot < 0 then return -1 end
  for _, digits in ipairs({string.format("%02d", slot), tostring(slot)}) do
    local path = "%storage%/Savegames/sg" .. digits .. ".sav"
    local ok, size = pcall(function()
      local file = io.open(path, "rb")
      if not file then return nil end
      local bytes = file:seek("end")
      file:close()
      return bytes
    end)
    if ok and size then return size end
  end
  return -1
end

-- Dedicated servers do not consistently forward Module System display/log operations.
-- Use one file per server process under WSE's own module storage. Only numeric markers pass.
local metric_files = {}
function coop_metric_write(source, line)
  if type(source) ~= "number" or source < -1 or source > 12 or source ~= math.floor(source) then return 0 end
  if type(line) ~= "string" or #line > 220 then return 0 end
  local link = "^%[COOP%-LINK%] stage=%d+ conn=%-?%d+ slot=%-?%d+ bid=%d+ gen=%d+ kind=%-?%d+ t[ _]ms=%d+ code=%-?%d+$"
  local perf = "^%[COOP%-PERF%] stage=%d+ slot=%-?%d+ bid=%d+ gen=%d+ t[ _]ms=%d+$"
  if not line:match(link) and not line:match(perf) then return 0 end
  local ok, result = pcall(function()
    local path = metric_files[source]
    if not path then
      if source == -1 then
        path = "%storage%/coop_metrics_client.log"
      else
        local kind = source == 0 and "campaign" or ("worker_" .. tostring(source - 1))
        local base = "%storage%/coop_metrics_" .. kind .. "_" .. os.date("%Y%m%d%H%M%S") .. "_"
        for i = 0, 99 do
          local candidate = base .. tostring(i) .. ".log"
          local existing = io.open(candidate, "rb")
          if existing then existing:close() else path = candidate; break end
        end
      end
      if not path then return 0 end
      metric_files[source] = path
    end
    local file = io.open(path, "ab")
    if not file then return 0 end
    local written = file:write("[" .. os.date("%Y-%m-%d %H:%M:%S") .. "] " .. line:gsub("t ms=", "t_ms=") .. "\n")
    file:close()
    return written and 1 or 0
  end)
  return ok and result or 0
end

function coop_ipc_campaign_scene_presence(slot, bid, generation, uid)
  return safe_call(coop.ipc and coop.ipc.campaign_scene_presence, slot, bid, generation, uid)
end

function coop_ipc_battle_scene_presence(bid, generation, uid)
  return safe_call(coop.ipc and coop.ipc.battle_scene_presence, bid, generation, uid)
end

function coop_chat_put(src, kind, who, body)
  return safe_call(coop.ipc and coop.ipc.chat_put, src, kind, who, body)
end

function coop_chat_next(src)
  if not (coop.ipc and coop.ipc.chat_next) then return 0, "", "" end
  local ok, kind, who, body = pcall(coop.ipc.chat_next, src)
  if not ok then
    print("[COOP-LUA] HATA: " .. tostring(kind))
    return 0, "", ""
  end
  return kind, who, body
end

-- Client: lines of a server that runs in another language (lua/coop/text.lua)
function coop_text_start(host, own)
  if not coop.text then return 0 end
  local ok, on = pcall(coop.text.start, host, own)
  if not ok then print("[COOP-LUA] HATA: " .. tostring(on)); return 0 end
  print("[COOP-LUA] Dil: sunucu " .. tostring(host) .. ", oyun " .. tostring(own) .. ", ceviri " .. tostring(on))
  return on
end

function coop_text_on()
  return coop.text and coop.text.on() or 0
end

function coop_text_story(line)
  if not coop.text then return 0, 0, "" end
  return coop.text.story(line)
end

function coop_text_say(line)
  return coop.text and coop.text.say(line) or line
end

-- The name of a party on the map: 1 and the new name when it has to change. A name that was made here is left alone.
local own_names = {}
function coop_text_name(line)
  if type(line) ~= "string" or own_names[line] then return 0, "" end
  local said = coop_text_say(line)
  if said == line then return 0, "" end
  own_names[said] = true
  return 1, said
end

-- Campaign server: is the world (seen by the name of one place) made in another language than this one? 1 = names have to be changed
function coop_text_world(place, own)
  if not (coop.text and coop.text.world) then return 0 end
  local ok, on = pcall(coop.text.world, place, own)
  if not ok then print("[COOP-LUA] HATA: " .. tostring(on)); return 0 end
  return on
end

function coop_text_world_done()
  if coop.text and coop.text.stop then coop.text.stop() end
  own_names = {}
end

-- ===== v55: Satranc. Sahne sunucusu taslari ve kurallari tutar, istemciler yalniz gosterir. =====
end

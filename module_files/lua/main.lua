-- Warband Co-op Campaign — WSE2 Lua giris noktasi
-- Kurallar (Bolum 13): ust duzey local sayisi minimal, tum giris noktalari pcall ile sarili.

coop = coop or {}

local function load_mod(name_a, name_b)
  local ok, m = pcall(require, name_a)
  if ok and m then return m end
  ok, m = pcall(require, name_b)
  if ok and m then return m end
  print("[COOP-LUA] Modul yuklenemedi: " .. tostring(name_a) .. " (" .. tostring(m) .. ")")
  return nil
end

coop.ipc = load_mod("coop.battle_ipc", "lua.coop.battle_ipc")
coop.text = load_mod("coop.text", "lua.coop.text")

local function safe_call(fn, ...)
  if not fn then return 0, 0, 0, 0, 0, 0 end
  local ok, r1, r2, r3, r4, r5, r6 = pcall(fn, ...)
  if not ok then
    print("[COOP-LUA] HATA: " .. tostring(r1))
    return 0, 0, 0, 0, 0, 0
  end
  return r1, r2, r3, r4, (r5 or 0), (r6 or 0)
end

-- Module System lua_call giris noktalari (Kampanya Sunucusu)
function coop_ipc_campaign_init()
  return safe_call(coop.ipc and coop.ipc.campaign_init)
end

function coop_ipc_campaign_poll()
  return safe_call(coop.ipc and coop.ipc.campaign_poll)
end

function coop_ipc_campaign_find_free(want_scene, keep_scene)
  if not (coop.ipc and coop.ipc.campaign_find_free) then return -1 end
  local ok, r = pcall(coop.ipc.campaign_find_free, want_scene, keep_scene)
  if not ok then
    print("[COOP-LUA] HATA: " .. tostring(r))
    return -1
  end
  return r
end

function coop_ipc_campaign_warm(scene, keep_scene)
  if not (coop.ipc and coop.ipc.campaign_warm) then return -1 end
  local ok, r = pcall(coop.ipc.campaign_warm, scene, keep_scene)
  if not ok then
    print("[COOP-LUA] HATA: " .. tostring(r))
    return -1
  end
  return r
end

function coop_ipc_campaign_count_ready()
  return safe_call(coop.ipc and coop.ipc.campaign_count_ready)
end

function coop_ipc_campaign_reserve(slot, battle_id, world_id)
  return safe_call(coop.ipc and coop.ipc.campaign_reserve, slot, battle_id, world_id)
end

function coop_ipc_campaign_send_start(slot, battle_id, generation)
  return safe_call(coop.ipc and coop.ipc.campaign_send_start, slot, battle_id, generation)
end

function coop_ipc_campaign_send_reinforce(slot, battle_id, party_id, side, generation)
  return safe_call(coop.ipc and coop.ipc.campaign_send_reinforce, slot, battle_id, party_id, side, generation)
end

function coop_ipc_campaign_is_ready(slot, battle_id, generation)
  return safe_call(coop.ipc and coop.ipc.campaign_is_ready, slot, battle_id, generation)
end

function coop_ipc_campaign_cancel(slot, battle_id, generation)
  return safe_call(coop.ipc and coop.ipc.campaign_cancel, slot, battle_id, generation)
end

function coop_ipc_campaign_recover(slot, battle_id, generation, world_id)
  if not (coop.ipc and coop.ipc.campaign_recover) then return -1 end
  local ok, result = pcall(coop.ipc.campaign_recover, slot, battle_id, generation, world_id)
  if not ok then
    print("[COOP-LUA] HATA: " .. tostring(result))
    return -1
  end
  return result
end

function coop_ipc_campaign_ack(id, slot, battle_id, generation)
  return safe_call(coop.ipc and coop.ipc.campaign_ack, id, slot, battle_id, generation)
end

function coop_ipc_campaign_promote_result(id, slot, battle_id, generation, winner)
  return safe_call(coop.ipc and coop.ipc.campaign_promote_result, id, slot, battle_id, generation, winner)
end

-- Module System lua_call giris noktalari (Savas Sunucusu)
function coop_ipc_battle_init(slot)
  return safe_call(coop.ipc and coop.ipc.battle_init, slot)
end

function coop_ipc_battle_poll()
  return safe_call(coop.ipc and coop.ipc.battle_poll)
end

function coop_ipc_battle_send_ready(battle_id, generation)
  return safe_call(coop.ipc and coop.ipc.battle_send_ready, battle_id, generation)
end

function coop_ipc_battle_send_end(battle_id, winner_side, generation)
  return safe_call(coop.ipc and coop.ipc.battle_send_end, battle_id, winner_side, generation)
end

function coop_ipc_battle_send_withdraw(battle_id, party_idx, generation)
  return safe_call(coop.ipc and coop.ipc.battle_send_withdraw, battle_id, party_idx, generation)
end

function coop_ipc_campaign_send_withdraw(slot, battle_id, party_idx, generation)
  return safe_call(coop.ipc and coop.ipc.campaign_send_withdraw, slot, battle_id, party_idx, generation)
end

function coop_ipc_battle_send_social(uid, packed, center)
  return safe_call(coop.ipc and coop.ipc.battle_send_social, uid, packed, center)
end

function coop_ipc_campaign_send_social_res(slot, uid, code, value)
  return safe_call(coop.ipc and coop.ipc.campaign_send_social_res, slot, uid, code, value)
end

function coop_ipc_battle_idle(scene_id)
  return safe_call(coop.ipc and coop.ipc.battle_idle, scene_id)
end


local bridge = load_mod("coop.bridge", "lua.coop.bridge")
if bridge then bridge(coop, safe_call) end

coop.chess = load_mod("coop.chess", "lua.coop.chess")

function coop_chess_new(t) return safe_call(coop.chess.setup, t) end
function coop_chess_free(t) return safe_call(coop.chess.free, t) end
function coop_chess_move(t, from, to, promo) return safe_call(coop.chess.move, t, from, to, promo) end
function coop_chess_info(t) return safe_call(coop.chess.info, t) end
function coop_chess_word(t, k) return safe_call(coop.chess.word, t, k) end
function coop_chess_choice(t, k) return safe_call(coop.chess.choice, t, k) end

-- Cross-platform hybrid control channel (Linux / Proton GE / Docker headless)
function coop_cmd_push(cmd) return safe_call(coop.ipc and coop.ipc.cmd_push, cmd) end
function coop_cmd_poll() return safe_call(coop.ipc and coop.ipc.cmd_poll) end
function coop_cmd_ack(id, status) return safe_call(coop.ipc and coop.ipc.cmd_ack, id, status) end
function coop_cmd_file_read() return safe_call(coop.ipc and coop.ipc.cmd_file_read) end

-- v65: who stands where in this scene, for the voice of the launchers (golauncher/voice_proto.go). Numbers only: the key of a
-- launcher, centimetres, degrees, alive. Nothing is written while the launcher of the host has not put coop_voice_on.txt there.
local voice = {lines = {}, on = 0, looked = -10, number = 0}
function coop_voice_wanted()
  local now = os.time()
  if now - voice.looked >= 3 or now < voice.looked then
    voice.looked = now
    local ok, file = pcall(io.open, "%storage%/coop_voice_on.txt", "rb")
    voice.on = 0
    if ok and file then file:close(); voice.on = 1 end
  end
  voice.lines = {}
  return voice.on
end

function coop_voice_body(key, x, y, z, turn, alive)
  if #voice.lines < 64 then voice.lines[#voice.lines + 1] = string.format("%d %d %d %d %d %d", key, x, y, z, turn, alive) end
  return 0
end

function coop_voice_flush(slot, scene)
  if type(slot) ~= "number" or slot < 0 or slot > 63 then return 0 end
  voice.number = voice.number + 1
  local ok = pcall(function()
    local file = assert(io.open(string.format("%%storage%%/coop_voice_%d.txt", slot), "wb"))
    file:write(string.format("V1 %d %d\n", voice.number, tonumber(scene) or 0) .. table.concat(voice.lines, "\n") .. "\nEND\n")
    file:close()
  end)
  return ok and 1 or 0
end

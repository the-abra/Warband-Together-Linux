-- Warband Co-op Campaign — Sunucular arasi WSE2 lsqlite3 (WAL) IPC facade
-- Alt moduller: ipc_db, ipc_campaign, ipc_battle, ipc_social, ipc_control.
local function load_sub(a, b)
  local ok, m = pcall(require, a)
  if ok and m then return m end
  ok, m = pcall(require, b)
  if ok and m then return m end
  error("cannot load " .. tostring(a) .. ": " .. tostring(m))
end

local M = load_sub("coop.ipc_db", "lua.coop.ipc_db")
load_sub("coop.ipc_campaign", "lua.coop.ipc_campaign")(M)
load_sub("coop.ipc_battle", "lua.coop.ipc_battle")(M)
load_sub("coop.ipc_social", "lua.coop.ipc_social")(M)
load_sub("coop.ipc_control", "lua.coop.ipc_control")(M)

return M

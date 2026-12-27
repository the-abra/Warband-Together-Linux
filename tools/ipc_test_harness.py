"""Run production IPC Lua in Warband's Lua 5.1 DLL against temporary SQLite files.

The lsqlite3 adapter uses Python's real SQLite library. WSE2 registration and
engine path expansion are covered separately by the runtime smoke test.
Pool requests are written beside the temporary database via a host callback.
"""
import ctypes as C
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "module_files/lua/coop/battle_ipc.lua"
LUA_DLL = ROOT.parent / "lua5164.dll"
CALLBACK = C.CFUNCTYPE(C.c_int, C.c_void_p)
OK, ERROR, ROW, DONE = 0, 1, 100, 101

ADAPTER = """
local function sqlite_call(...)
  sqlite_dispatch(...)
  return sqlite_result, sqlite_error
end
-- The standalone Warband DLL has no WSE2 file host. Its native io.open can
-- crash before Lua pcall can handle the error, even with an absolute path.
io.open = function(path, mode)
  if path ~= "%storage%/coop_scene_pool.txt" or mode ~= "wb" then
    error("unexpected IPC file access: " .. tostring(path))
  end
  local chunks = {}
  return {
    write = function(self, text) chunks[#chunks + 1] = text; return self end,
    close = function()
      sqlite_dispatch("pool_file", path, table.concat(chunks))
      assert(sqlite_result == 0, sqlite_error)
      return true
    end,
  }
end
package.preload.lsqlite3 = function()
  return {OK=0, ROW=100, DONE=101, open=function(path)
    local handle, err = sqlite_call("open", path)
    if not handle then return nil, 1, err end
    return {
      exec=function(_, sql) return sqlite_call("exec", handle, sql) end,
      errmsg=function() return sqlite_call("errmsg", handle) end,
      changes=function() return sqlite_call("changes", handle) end,
      last_insert_rowid=function() return sqlite_call("lastid", handle) end,
      close=function() return sqlite_call("close", handle) end,
      prepare=function(_, sql)
        local stmt = sqlite_call("prepare", handle, sql)
        return {
          bind_values=function(_, ...) return sqlite_call("bind", stmt, ...) end,
          step=function() return sqlite_call("step", stmt) end,
          get_value=function(_, i) return sqlite_call("value", stmt, i) end,
          finalize=function() return sqlite_call("finalize", stmt) end,
        }
      end,
    }
  end}
end
"""


class LuaIPC:
    def __init__(self, path, source=SOURCE):
        self.path = path
        self.connections, self.statements, self.errors = {}, {}, {}
        self.next_handle = 0
        if not LUA_DLL.is_file():
            raise unittest.SkipTest(f"Missing WSE2 Lua DLL: {LUA_DLL}")
        self.lua = C.CDLL(str(LUA_DLL))
        ptr, integer = C.c_void_p, C.c_int
        for name, result, args in [
            ("luaL_newstate", ptr, ()), ("luaL_openlibs", None, (ptr,)),
            ("lua_close", None, (ptr,)), ("luaL_loadstring", integer, (ptr, C.c_char_p)),
            ("lua_pcall", integer, (ptr, integer, integer, integer)),
            ("lua_gettop", integer, (ptr,)), ("lua_settop", None, (ptr, integer)),
            ("lua_type", integer, (ptr, integer)), ("lua_tonumber", C.c_double, (ptr, integer)),
            ("lua_tolstring", ptr, (ptr, integer, C.POINTER(C.c_size_t))),
            ("lua_pushnumber", None, (ptr, C.c_double)), ("lua_pushnil", None, (ptr,)),
            ("lua_pushlstring", None, (ptr, C.c_char_p, C.c_size_t)),
            ("lua_pushcclosure", None, (ptr, CALLBACK, integer)),
            ("lua_setfield", None, (ptr, integer, C.c_char_p)),
        ]:
            api = getattr(self.lua, name)
            api.restype, api.argtypes = result, args
        self.state = self.lua.luaL_newstate()
        self.lua.luaL_openlibs(self.state)
        self.callback = CALLBACK(self.dispatch)
        self.lua.lua_pushcclosure(self.state, self.callback, 0)
        self.lua.lua_setfield(self.state, -10002, b"sqlite_dispatch")
        try:
            self.evaluate(ADAPTER + "\nipc = (function()\n" + source.read_text(encoding="utf-8") + "\nend)()")
        except Exception:
            self.close()
            raise

    def value(self, index):
        kind = self.lua.lua_type(self.state, index)
        if kind == 0:
            return None
        if kind == 3:
            return int(self.lua.lua_tonumber(self.state, index))
        size = C.c_size_t()
        pointer = self.lua.lua_tolstring(self.state, index, C.byref(size))
        return C.string_at(pointer, size.value).decode() if pointer else None

    def push(self, value):
        if value is None:
            self.lua.lua_pushnil(self.state)
        elif isinstance(value, int):
            self.lua.lua_pushnumber(self.state, value)
        else:
            data = value.encode()
            self.lua.lua_pushlstring(self.state, data, len(data))

    def evaluate(self, code):
        self.lua.lua_settop(self.state, 0)
        rc = self.lua.luaL_loadstring(self.state, code.encode())
        if rc == OK:
            rc = self.lua.lua_pcall(self.state, 0, -1, 0)
        if rc != OK:
            raise AssertionError(self.value(-1))
        return tuple(self.value(i) for i in range(1, self.lua.lua_gettop(self.state) + 1))

    def dispatch(self, _):
        action = self.value(1)
        args = [self.value(i) for i in range(2, self.lua.lua_gettop(self.state) + 1)]
        handle = args[0]
        message = None
        try:
            if action == "pool_file":
                # Never use a Lua-provided path to choose a file on this host.
                self.path.with_name("coop_scene_pool.txt").write_bytes(args[1].encode("ascii"))
                result = OK
            else:
                result = self.sqlite(action, handle, args[1:])
        except OSError as error:
            result, message = ERROR, str(error)
        except (sqlite3.Error, AssertionError) as error:
            if action == "open":
                result, message = None, str(error)
            else:
                owner = self.statements[handle]["owner"] if handle in self.statements else handle
                self.errors[owner] = str(error)
                result = getattr(error, "sqlite_errorcode", ERROR)
        # This Windows Lua build cannot return C callback stack values directly.
        self.push(result)
        self.lua.lua_setfield(self.state, -10002, b"sqlite_result")
        self.push(message)
        self.lua.lua_setfield(self.state, -10002, b"sqlite_error")
        return 0

    def allocate(self):
        self.next_handle += 1
        return self.next_handle

    def sqlite(self, action, handle, args):
        if action == "open":
            assert handle == "%storage%/coop_battle_ipc.db", handle
            handle = self.allocate()
            self.connections[handle] = sqlite3.connect(self.path, isolation_level=None)
            return handle
        if action == "prepare":
            statement = self.allocate()
            self.statements[statement] = {"owner": handle, "sql": args[0], "bind": ()}
            return statement
        if action in ("bind", "step", "value", "finalize"):
            statement = self.statements[handle]
            if action == "bind":
                statement["bind"] = args
                return OK
            if action == "step":
                if "cursor" not in statement:
                    db = self.connections[statement["owner"]]
                    statement["cursor"] = db.execute(statement["sql"], statement["bind"])
                statement["row"] = statement["cursor"].fetchone()
                return DONE if statement["row"] is None else ROW
            if action == "value":
                return statement["row"][args[0]]
            self.statements.pop(handle)
            if "cursor" in statement:
                statement["cursor"].close()
            return OK
        db = self.connections[handle]
        if action == "exec":
            pending = ""
            for part in args[0].split(";"):
                pending += part + ";"
                if sqlite3.complete_statement(pending):
                    db.execute(pending).close()
                    pending = ""
            if pending.strip("; \r\n\t"):
                db.execute(pending.rstrip(";")).close()
            return OK
        if action == "errmsg":
            return self.errors.get(handle, "")
        if action == "changes":
            return db.execute("SELECT changes()").fetchone()[0]
        if action == "lastid":
            return db.execute("SELECT last_insert_rowid()").fetchone()[0]
        if action == "close":
            self.connections.pop(handle).close()
            return OK
        raise AssertionError(action)

    def close(self):
        self.lua.lua_close(self.state)
        for db in self.connections.values():
            db.close()


class IPCBaseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "ipc.db"

    def runtime(self):
        runtime = LuaIPC(self.path)
        self.addCleanup(runtime.close)
        return runtime

    def test_fresh_legacy_and_partial_migrations_preserve_data(self):
        for name, columns, state, generation in (
            ("fresh", "", 0, 0), ("legacy", "", 0, 0),
            ("state", ", state INTEGER NOT NULL DEFAULT 7", 7, 0),
            ("generation", ", generation INTEGER NOT NULL DEFAULT 42", 0, 42),
            ("both", ", state INTEGER NOT NULL DEFAULT 7, generation INTEGER NOT NULL DEFAULT 42", 7, 42),
        ):
            with self.subTest(name=name):
                self.path = self.path.with_name(name + ".db")
                if name != "fresh":
                    with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
                        db.execute("CREATE TABLE slots (slot INTEGER PRIMARY KEY, busy INTEGER, battle_id INTEGER, heartbeat INTEGER" + columns + ")")
                        db.execute("INSERT INTO slots (slot,busy,battle_id,heartbeat) VALUES (2,1,99,123)")
                for _ in range(2):
                    self.assertEqual(self.runtime().evaluate("return ipc.campaign_count_ready()"), (0,))
                with closing(sqlite3.connect(self.path)) as db:
                    self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
                    fields = {row[1] for row in db.execute("PRAGMA table_info(slots)")}
                    self.assertTrue({"state", "generation", "world_id"} <= fields)
                    if name != "fresh":
                        expected = (2, 1, 99, 123, state, generation)
                        self.assertEqual(db.execute("SELECT slot,busy,battle_id,heartbeat,state,generation FROM slots").fetchone(), expected)

    def start(self, campaign, scene, bid=42):
        generation, = campaign.evaluate("return ipc.campaign_reserve(0,%d)" % bid)
        self.assertGreater(generation, 0)
        self.assertEqual(campaign.evaluate("return ipc.campaign_send_start(0,%d,%d)" % (bid, generation)), (1,))
        self.assertEqual(scene.evaluate("return ipc.battle_poll()"), (1, bid, 0, 0, 0, generation))
        return generation

    def server_pair(self):
        campaign = self.runtime()
        scene = self.runtime()
        self.assertEqual(campaign.evaluate("return ipc.campaign_init()"), (1,))
        self.assertEqual(scene.evaluate("return ipc.battle_init(0),ipc.battle_idle(7)"), (1, 1))
        return campaign, scene

    def acknowledge(self, campaign, event):
        _, slot, bid, _, generation, event_id = event
        return campaign.evaluate("return ipc.campaign_ack(%d,%d,%d,%d)" % (event_id, slot, bid, generation))


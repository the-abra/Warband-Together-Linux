"""IPC feature tests: migrations, developer grants, chess, pool, and dialogs."""
import os, re, sqlite3, subprocess, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ipc_test_harness import IPCBaseTest, ROOT, SOURCE, MAIN_SOURCE, LuaIPC


class IPCFeatureTests(IPCBaseTest):
    def test_developer_grants_are_exact_and_process_local(self):
        main = (ROOT / "module_files/lua/main.lua").read_text(encoding="utf-8")
        for _ in range(2):
            vm = self.runtime()
            vm.evaluate("package.loaded['coop.battle_ipc'] = ipc\npackage.loaded['coop.text'] = {}\n" + main)
            self.assertEqual(vm.evaluate("return coop_test_allowed(123)"), (0,))
            for value in ("0", "-1", "123,456", "123abc"):
                self.assertEqual(vm.evaluate("return coop_test_grant('wt_test_uid_" + value + "')"), (0,))
            self.assertEqual(vm.evaluate("return coop_test_grant('wt_test_uid_123')"), (1,))
            self.assertEqual(vm.evaluate("return coop_test_allowed(123), coop_test_allowed(12)"), (1, 0))
            vm.evaluate("coop_test_config('all')")
            self.assertEqual(vm.evaluate("return coop_test_allowed(12), coop_test_allowed(0)"), (1, 0))
            vm.evaluate("coop_test_config('')")
            self.assertEqual(vm.evaluate("return coop_test_allowed(12)"), (0,))

    def chess(self):
        vm = self.runtime()
        vm.evaluate("package.loaded['coop.battle_ipc'] = ipc\npackage.loaded['coop.text'] = {}\n" + (ROOT / "module_files/lua/main.lua").read_text(encoding="utf-8"))
        def play(line, fen=None):
            """e2e4 and so on. How it stands after the last move."""
            vm.evaluate("coop.chess.setup(1, %s)" % ("'%s'" % fen if fen else "nil"))
            for step in line.split():
                squares = [ord(step[i]) - 97 + 8 * (int(step[i + 1]) - 1) for i in (0, 2)]
                promo = "nbrq".index(step[4]) + 2 if len(step) > 4 else 0
                self.assertEqual((1,), vm.evaluate("return (coop_chess_move(1, %d, %d, %d))" % (squares[0], squares[1], promo)), step)
            return vm.evaluate("return coop_chess_info(1)")
        return vm, play

    def test_chess_knows_every_move(self):
        vm, _ = self.chess()
        for fen, counts in ( # the known numbers of moves, two and three half moves deep
                ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -", (20, 400, 8902)),
                ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq -", (48, 2039)),
                ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - -", (14, 191, 2812, 43238)),
                ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq -", (6, 264, 9467)),
                ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ -", (44, 1486))):
            vm.evaluate("coop.chess.setup(1, '%s')" % fen)
            self.assertEqual(counts, tuple(vm.evaluate("return coop.chess.count(1, %d)" % (d + 1))[0] for d in range(len(counts))), fen)

    def test_chess_ends_as_it_should(self):
        vm, play = self.chess()
        self.assertEqual((2, 0), play("f2f3 e7e5 g2g4 d8h4")[1::3]) # mate
        self.assertEqual((0, 0), vm.evaluate("return (coop_chess_move(1, 8, 16, 0)), (coop_chess_move(1, 8, 24, 0))"))
        self.assertEqual(1, play("e2e4 e7e5 d1h5 b8c6 h5f7")[1])
        self.assertEqual(3, play("f7g6", "7k/5Q2/8/8/8/8/8/K7 w - -")[1]) # stalemate
        self.assertEqual(6, play("a1b2", "7k/8/8/8/8/8/1q6/K7 w - -")[1])
        self.assertEqual(4, play("g1f3 g8f6 f3g1 f6g8 g1f3 g8f6 f3g1 f6g8")[1])
        self.assertEqual(0, play("g1f3 g8f6 f3g1 f6g8 g1f3 g8f6 f3g1")[1])

    def test_chess_special_moves_and_the_wire(self):
        vm, play = self.chess()
        def men():
            words = [vm.evaluate("return (coop_chess_word(1, %d))" % k)[0] for k in range(11)]
            return [words[sq // 6] // 16 ** (sq % 6) % 16 for sq in range(64)]
        play(""); self.assertEqual([4, 2, 3, 5, 6, 3, 2, 4] + [1] * 8 + [0] * 32 + [7] * 8 + [10, 8, 9, 11, 12, 9, 8, 10], men())
        play("e1g1", "4k3/8/8/8/8/8/8/4K2R w K -"); self.assertEqual([0, 4, 6, 0], men()[4:8])
        play("e5d6", "4k3/8/8/3pP3/8/8/8/4K3 w - d6"); self.assertEqual((0, 1), (men()[35], men()[43]))
        play("a7a8n", "4k3/P7/8/8/8/8/8/4K3 w - -"); self.assertEqual(2, men()[56])
        turn, state, start, end, n = play("e2e4")[:5]
        self.assertEqual((1, 0, 12, 28, 20), (turn, state, start, end, n))
        moves = {vm.evaluate("return (coop_chess_choice(1, %d))" % k)[0] for k in range(n)}
        self.assertEqual(20, len(moves)); self.assertIn(52 + 64 * 36, moves)
        self.assertEqual((0,), vm.evaluate("return (coop_chess_move(1, 52, 28, 0))"))
        vm.evaluate("coop_chess_free(1)")
        self.assertEqual((-1, 0), vm.evaluate("return coop_chess_info(1)")[:2])

    def test_campaign_protocol_and_scene_slots(self):
        import re
        constants = (ROOT / "module_system/module_coop_constants.py").read_text(encoding="utf-8")
        lua = SOURCE.read_text(encoding="utf-8")
        go = (ROOT / "golauncher/steam.go").read_text(encoding="utf-8")
        app = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "golauncher").glob("app_*.go")))
        def number(source, key):
            return int(re.search(r"\b" + key + r'\s*=\s*"?v?(\d+)', source)[1])
        self.assertEqual(number(constants, "coop_protocol_version"), number(go, "versionTag"))
        main = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "golauncher").glob("main*.go")))
        self.assertEqual(number(constants, "coop_protocol_version"), number(main, "appVersion"))
        self.assertEqual(number(constants, "coop_battle_max_slots"), number(app, "battleSlots"))
        self.assertEqual(number(constants, "coop_battle_max_slots"), number(lua, "MAX_SLOTS"))
        for cmd, value in re.findall(r"^coop_ipc_cmd_(\w+)\s*=\s*(\d+)", constants, re.M):
            self.assertEqual(number(lua, "CMD_" + cmd.upper()), int(value))

    def test_pool_file_retries_after_io_failure_and_poll_writes_to_temporary_storage(self):
        campaign = self.runtime()
        self.assertEqual(campaign.evaluate("return ipc.campaign_init()"), (1,))
        target = self.path.with_name("coop_scene_pool.txt")
        target.mkdir()  # A directory in place of the output file forces a real I/O error.
        self.assertEqual(campaign.evaluate("return ipc.scene_pool_tick(), ipc.pool_want"), (2, None))
        target.rmdir()
        self.assertEqual(campaign.evaluate("return ipc.campaign_poll()"), (0, 0, 0, 0, 0, 0))
        self.assertEqual(target.read_bytes(), b"2")
        self.assertEqual(campaign.evaluate("return ipc.pool_want"), (2,))

    def test_campaign_asks_for_more_scene_servers_before_they_run_out(self):
        campaign = self.runtime()
        campaign.evaluate("""
            ipc.campaign_init(); ipc.campaign_find_free(1, 1); written = {}
            io.open = function(path, mode)
              return {write=function(_, text) written[#written + 1] = path .. mode .. text end, close=function() end}
            end""")
        now = int(time.time())
        def pool(rows):
            with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
                db.execute("DELETE FROM slots")
                for slot, state in enumerate(rows):
                    db.execute("INSERT INTO slots(slot,busy,heartbeat,state,worker,idle) VALUES(?,?,?,?,1,1)", (slot, int(state > 0), now, state))
            return campaign.evaluate("return ipc.scene_pool_tick()")[0]
        self.assertEqual(6, pool([0] * 6))
        self.assertEqual(6, pool([3, 3, 3, 3, 0, 0]))
        self.assertEqual(7, pool([3, 3, 3, 3, 3, 0]))
        self.assertEqual(8, pool([3] * 6))
        self.assertEqual(8, pool([3] * 6 + [0, 0]))
        self.assertEqual(12, pool([3] * 12))
        self.assertEqual(4, campaign.evaluate("return #written")[0])  # only when the number changes
        self.assertEqual("%storage%/coop_scene_pool.txtwb12", campaign.evaluate("return written[4]")[0])

    def test_dialog_registers_are_per_actor_and_per_page(self):
        runtime = self.runtime()
        runtime.evaluate('package.loaded["coop.battle_ipc"] = ipc; package.loaded["coop.text"] = {}')
        runtime.evaluate((SOURCE.parent.parent / "main.lua").read_text(encoding="utf-8"))
        runtime.evaluate("""
            coop_dlg_save_strings(1072, 0, "first", "", "quest", "", "", "", "", "last")
            coop_dlg_save_strings(1072, 64, "sir", "lord", "Lady", "Madam")
            coop_dlg_save_strings(1073, 0, "second", "", "", "", "", "", "", "")
        """)
        self.assertEqual(runtime.evaluate("return coop_dlg_load_strings(1072, 0)"),
                         ("first", "", "quest", "", "", "", "", "last"))
        self.assertEqual(runtime.evaluate("return coop_dlg_load_strings(1072, 64)"),
                         ("sir", "lord", "Lady", "Madam"))
        self.assertEqual(runtime.evaluate("return coop_dlg_load_strings(1073, 0)")[0], "second")
        runtime.evaluate('coop_dlg_save_strings(1072, 0, "fresh")')
        self.assertFalse(any(runtime.evaluate("return coop_dlg_load_strings(1072, 64)")))

    def test_invalid_slots_and_dialog_cleanup(self):
        campaign, scene = self.server_pair()
        for slot in ("-1", "12", "0.5", "'0'", "nil"):
            for call in ("campaign_send_start(%s,42,1)", "campaign_send_dlg(%s,1,1,1)",
                         "campaign_ack(1,%s,42,1)", "campaign_send_world_sync(%s,1,1,1)"):
                self.assertEqual(campaign.evaluate("return ipc." + call % slot), (0,))
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("INSERT INTO events(id,target,slot,cmd) VALUES(77,'battle_0',0,8)")
            db.execute("INSERT INTO dlgtext VALUES(77,'test')")
            db.execute("DELETE FROM events WHERE target='battle_0'")
            self.assertEqual(db.execute("SELECT count(*) FROM dlgtext WHERE eid=77").fetchone(), (0,))

    def test_end_is_replayed_until_ack_and_cleanup(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        self.assertEqual(campaign.evaluate("return ipc.campaign_is_ready(0,42,%d)" % gen), (0,))
        self.assertEqual(scene.evaluate("return ipc.battle_send_ready(42,%d)" % gen), (1,))
        ready = campaign.evaluate("return ipc.campaign_poll()")
        self.assertEqual(ready[:5], (5, 0, 42, 0, gen))
        self.assertEqual(self.acknowledge(campaign, ready), (1,))
        self.assertEqual(scene.evaluate("return ipc.battle_send_end(42,1,%d)" % gen), (1,))
        self.assertEqual(scene.evaluate("return ipc.battle_send_end(42,1,%d)" % gen), (0,))
        end = campaign.evaluate("return ipc.campaign_poll()")
        self.assertEqual(end[:5], (3, 0, 42, 1, gen))
        self.assertEqual(campaign.evaluate("return ipc.campaign_poll()"), end)
        self.assertEqual(scene.evaluate("return ipc.battle_idle(9)"), (1,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_find_free(9,7)"), (-1,))
        restarted = self.runtime()
        self.assertEqual(restarted.evaluate("return ipc.campaign_init(),ipc.campaign_recover(0,42,%d)" % gen), (1, 1))
        self.assertEqual(restarted.evaluate("return ipc.campaign_poll()"), end)
        self.assertEqual(self.acknowledge(restarted, end), (1,))
        self.assertEqual(self.acknowledge(restarted, end), (0,))
        self.assertEqual(restarted.evaluate("return ipc.campaign_find_free(9,7)"), (0,))
        self.assertEqual(self.start(restarted, scene), gen + 1)


if __name__ == "__main__":
    unittest.main()

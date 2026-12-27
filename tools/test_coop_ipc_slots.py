"""IPC slot FSM tests: idle warm, contention, withdraw, chat, and fencing."""
import sqlite3, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ipc_test_harness import IPCBaseTest, ROOT, SOURCE, MAIN_SOURCE, LuaIPC


class IPCSlotTests(IPCBaseTest):
    def test_idle_worker_loads_a_scene_before_the_battle(self):
        campaign = self.runtime()
        campaign.evaluate("return ipc.campaign_init()")
        workers = [self.runtime() for _ in range(4)]
        for slot, worker in enumerate(workers[:3]):
            worker.evaluate("return ipc.battle_init(%d)" % slot)
            worker.evaluate("return ipc.battle_idle(7)")
        self.assertEqual(campaign.evaluate("return ipc.campaign_warm(9,7)"), (-1,))  # three stay free
        workers[3].evaluate("return ipc.battle_init(3)")
        workers[3].evaluate("return ipc.battle_idle(7)")
        self.assertEqual(campaign.evaluate("return ipc.campaign_warm(0,7)"), (-1,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_warm(9,7)"), (3,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_warm(9,7)"), (-1,))  # asked already
        self.assertEqual(campaign.evaluate("return ipc.campaign_reserve(3,50,1)"), (0,))  # not while it loads
        self.assertEqual(campaign.evaluate("return ipc.campaign_find_free(9,7)"), (1,))
        self.assertEqual(workers[3].evaluate("return ipc.battle_poll()")[:2], (15, 9))
        self.assertEqual(workers[3].evaluate("return ipc.battle_idle(9)"), (1,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_find_free(9,7)"), (3,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_warm(9,7)"), (-1,))  # it is there
        generation = campaign.evaluate("return ipc.campaign_reserve(3,50,1)")[0]
        self.assertGreater(generation, 0)
        self.assertEqual(campaign.evaluate("return ipc.campaign_send_start(3,50,%d)" % generation), (1,))
        self.assertEqual(workers[3].evaluate("return ipc.battle_poll()")[:2], (1, 50))

    def test_scene_poll_retries_heartbeat_and_dialogue_after_writer_unlocks(self):
        campaign, scene = self.server_pair()
        self.assertEqual(campaign.evaluate('ipc.dlg_add_line("Hello"); return ipc.campaign_send_dlg(0,42,0,0)'), (1,))
        scene.evaluate("local real_time = os.time; os.time = function() return real_time() + 4 end")
        with closing(sqlite3.connect(self.path)) as writer:
            heartbeat = writer.execute("SELECT heartbeat FROM slots WHERE slot=0").fetchone()
            writer.execute("BEGIN IMMEDIATE")
            began = time.perf_counter()
            self.assertEqual(scene.evaluate("return ipc.battle_poll()"), (0, 0, 0, 0, 0, 0))
            self.assertLess(time.perf_counter() - began, 0.15)
            self.assertEqual(writer.execute("SELECT COUNT(*) FROM dlgtext").fetchone(), (1,))
            writer.commit()
            self.assertEqual(scene.evaluate("return ipc.battle_poll()"), (8, 42, 0, 0, 0, 0))
            self.assertEqual(scene.evaluate("return ipc.battle_dlg_text(0)"), ("Hello",))
            self.assertGreater(writer.execute("SELECT heartbeat FROM slots WHERE slot=0").fetchone(), heartbeat)
            self.assertEqual(writer.execute("SELECT COUNT(*) FROM dlgtext").fetchone(), (0,))

    def test_contended_ready_and_end_remain_retryable(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        with closing(sqlite3.connect(self.path)) as writer:
            for invocation, event in (("battle_send_ready(42,%d)" % gen, 5),
                                      ("battle_send_end(42,1,%d)" % gen, 3)):
                writer.execute("BEGIN IMMEDIATE")
                began = time.perf_counter()
                self.assertEqual(scene.evaluate("return ipc." + invocation), (0,))
                self.assertLess(time.perf_counter() - began, 0.15)
                self.assertEqual(campaign.evaluate("return ipc.campaign_poll()")[0], 0)
                writer.commit()
                self.assertEqual(scene.evaluate("return ipc." + invocation), (1,))
                queued = campaign.evaluate("return ipc.campaign_poll()")
                self.assertEqual(queued[0], event)
                self.assertEqual(self.acknowledge(campaign, queued), (1,))

    def test_withdrawal_reaches_the_campaign_once_and_keeps_the_battle_open(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        self.assertEqual(scene.evaluate("return ipc.battle_send_withdraw(42,0,%d)" % gen), (0,))  # not READY yet
        scene.evaluate("return ipc.battle_send_ready(42,%d)" % gen)
        self.acknowledge(campaign, campaign.evaluate("return ipc.campaign_poll()"))
        for wrong in ((41, gen), (42, gen + 1)):
            self.assertEqual(scene.evaluate("return ipc.battle_send_withdraw(%d,0,%d)" % wrong), (0,))
        with closing(sqlite3.connect(self.path)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            began = time.perf_counter()
            self.assertEqual(scene.evaluate("return ipc.battle_send_withdraw(42,2,%d)" % gen), (0,))
            self.assertLess(time.perf_counter() - began, 0.15)
            writer.commit()
        self.assertEqual(scene.evaluate("return ipc.battle_send_withdraw(42,2,%d)" % gen), (1,))
        self.assertEqual(scene.evaluate("return ipc.battle_send_end(42,0,%d)" % gen), (1,))
        self.assertEqual(scene.evaluate("return ipc.battle_send_withdraw(42,0,%d)" % gen), (0,))
        # Order matters: the party that left is settled before the result.
        self.assertEqual(campaign.evaluate("return ipc.campaign_poll()"), (14, 42, 2, gen, 0, 0))
        self.assertEqual(campaign.evaluate("return ipc.campaign_poll()")[0], 3)

    def test_words_of_the_players_reach_the_other_side_once(self):
        campaign, scene = self.server_pair()
        for host, me in ((campaign, 0), (scene, 1)):
            self.assertEqual(host.evaluate("return ipc.chat_next(%d)" % me)[0], 0)
        self.assertEqual(campaign.evaluate("return ipc.chat_put(0, 0, 'Ayşe', 'Rivacheg e gel')"), (1,))
        self.assertEqual(scene.evaluate("return ipc.chat_put(1, 1, 'Ali', 'x')"), (1,))
        self.assertEqual(campaign.evaluate("return ipc.chat_next(0)")[0], 2)
        self.assertEqual(campaign.evaluate("return ipc.chat_next(0)")[0], 0)
        first = scene.evaluate("return ipc.chat_next(1)")
        self.assertEqual(first[0], 1)
        self.assertEqual(scene.evaluate("return ipc.chat_next(1)")[0], 0)
        scene.evaluate("for i = 1, 260 do ipc.chat_put(1, 0, 'a', 'b') end")
        with closing(sqlite3.connect(self.path)) as db:
            self.assertLessEqual(db.execute("SELECT COUNT(*) FROM chat_line").fetchone()[0], 200)

    def test_campaign_can_call_a_party_back_from_a_running_battle_only(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        self.assertEqual(campaign.evaluate("return ipc.campaign_send_withdraw(0,42,1,%d)" % gen), (0,))
        scene.evaluate("return ipc.battle_send_ready(42,%d)" % gen)
        self.assertEqual(campaign.evaluate("return ipc.campaign_send_withdraw(0,42,1,%d)" % (gen + 1)), (0,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_send_withdraw(0,42,1,%d)" % gen), (1,))
        event = scene.evaluate("return ipc.battle_poll()")
        self.assertEqual(event, (14, 42, 1, gen, 0, gen))
        scene.evaluate("return ipc.battle_send_end(42,1,%d)" % gen)
        self.assertEqual(campaign.evaluate("return ipc.campaign_send_withdraw(0,42,1,%d)" % gen), (0,))

    def test_wrong_generation_and_fenced_worker_cannot_publish(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        self.assertEqual(scene.evaluate("return ipc.battle_send_ready(42,%d)" % (gen + 1)), (0,))
        replacement = self.runtime()
        self.assertEqual(replacement.evaluate("return ipc.battle_init(0),ipc.battle_idle(8)"), (1, 1))
        self.assertEqual(scene.evaluate("return ipc.battle_send_ready(42,%d)" % gen), (0,))
        crash = campaign.evaluate("return ipc.campaign_poll()")
        self.assertEqual(crash[:5], (4, 0, 42, 0, gen))
        self.assertEqual(self.acknowledge(campaign, crash), (1,))
        next_generation = self.start(campaign, replacement)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            for cmd in (5, 3, 4):
                db.execute("INSERT INTO events(target,slot,cmd,a,b,c,generation) VALUES('campaign',0,?,0,42,0,?)", (cmd, gen))
        for _ in range(3):
            self.assertEqual(campaign.evaluate("return ipc.campaign_poll()")[0], 0)
        self.assertEqual(replacement.evaluate("return ipc.battle_send_ready(42,%d)" % next_generation), (1,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_poll()")[4], next_generation)

    def test_expired_or_cancelled_loading_never_reports_ready(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        self.assertEqual(campaign.evaluate("return ipc.campaign_cancel(0,42,%d)" % gen), (1,))
        self.assertEqual(scene.evaluate("return ipc.battle_send_ready(42,%d)" % gen), (0,))
        crash = campaign.evaluate("return ipc.campaign_poll()")
        self.assertEqual(crash[:5], (4, 0, 42, 0, gen))
        self.assertEqual(self.acknowledge(campaign, crash), (1,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_find_free(7,7)"), (-1,))
        self.assertEqual(scene.evaluate("return ipc.battle_poll()")[0], 4)
        self.assertEqual(scene.evaluate("return ipc.battle_idle(7)"), (1,))
        gen = self.start(campaign, scene)
        crash = campaign.evaluate("local now=os.time(); os.time=function() return now+26 end; return ipc.campaign_poll()")
        self.assertEqual(crash[:5], (4, 0, 42, 0, gen))
        self.assertEqual(scene.evaluate("return ipc.battle_send_ready(42,%d)" % gen), (0,))

    def test_wrong_world_quarantines_result(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        scene.evaluate("ipc.battle_send_ready(42,%d); ipc.battle_send_end(42,1,%d); ipc.battle_idle(7)" % (gen, gen))
        self.assertEqual(campaign.evaluate("return ipc.campaign_recover(0,0,0)"), (0,))
        self.assertEqual(campaign.evaluate("return ipc.campaign_poll()")[0], 0)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT cmd,b,generation FROM events WHERE target='orphaned'").fetchone(), (3, 42, gen))

    def test_scene_presence_is_bound_to_current_worker_and_session(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        self.assertEqual(scene.evaluate(f"return ipc.battle_scene_presence(42,{gen},500)"), (0,))
        scene.evaluate(f"return ipc.battle_send_ready(42,{gen})")
        self.assertEqual(scene.evaluate(f"return ipc.battle_scene_presence(42,{gen},500)"), (1,))
        self.assertEqual(campaign.evaluate(f"return ipc.campaign_scene_presence(0,42,{gen},500)"), (1,))
        self.assertEqual(campaign.evaluate(f"return ipc.campaign_scene_presence(0,42,{gen},501)"), (0,))
        self.assertEqual(campaign.evaluate(f"return ipc.campaign_scene_presence(0,42,{gen+1},500)"), (0,))
        self.runtime().evaluate("return ipc.battle_init(0)")
        self.assertEqual(campaign.evaluate(f"return ipc.campaign_scene_presence(0,42,{gen},500)"), (0,))

    def test_same_battle_and_generation_in_different_world_is_archived(self):
        campaign, scene = self.server_pair()
        gen, = campaign.evaluate("return ipc.campaign_reserve(0,42,101)")
        campaign.evaluate(f"return ipc.campaign_send_start(0,42,{gen})")
        scene.evaluate("return ipc.battle_poll()")
        scene.evaluate(f"ipc.battle_send_ready(42,{gen}); ipc.battle_send_end(42,1,{gen}); ipc.battle_idle(7)")
        restarted = self.runtime()
        self.assertEqual(restarted.evaluate("return ipc.campaign_init()"), (1,))
        self.assertEqual(restarted.evaluate(f"return ipc.campaign_recover(0,42,{gen},102)"), (0,))
        self.assertEqual(restarted.evaluate("return ipc.campaign_poll()")[0], 0)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT cmd,b,generation FROM events WHERE target='orphaned'").fetchone(), (3, 42, gen))

    def test_result_promotion_after_worker_crash_before_end(self):
        campaign, scene = self.server_pair()
        gen = self.start(campaign, scene)
        scene.evaluate(f"return ipc.battle_send_ready(42,{gen})")
        self.runtime().evaluate("return ipc.battle_init(0),ipc.battle_idle(7)")
        self.assertEqual(campaign.evaluate("return ipc.campaign_poll()")[0], 0)
        crash = campaign.evaluate("return ipc.campaign_poll()")
        self.assertEqual(crash[:5], (4, 0, 42, 0, gen))
        self.assertEqual(campaign.evaluate(f"return ipc.campaign_promote_result({crash[5]},0,42,{gen},1)"), (1,))
        end = campaign.evaluate("return ipc.campaign_poll()")
        self.assertEqual(end, (3, 0, 42, 1, gen, crash[5]))
        self.assertEqual(self.acknowledge(campaign, end), (1,))

    def test_new_scene_start_skips_old_chat_replay(self):
        campaign, scene = self.server_pair()
        gen1 = self.start(campaign, scene, bid=41)
        scene.evaluate(f"return ipc.battle_send_ready(41,{gen1})")
        self.acknowledge(campaign, campaign.evaluate("return ipc.campaign_poll()"))
        self.assertEqual(campaign.evaluate("return ipc.chat_put(0,0,'Alice','hi1')"), (1,))
        self.assertEqual(scene.evaluate("return ipc.chat_next(1)"), (1, "Alice", "hi1"))
        scene.evaluate(f"ipc.battle_send_end(41,1,{gen1}); ipc.battle_idle(7)")
        end = campaign.evaluate("return ipc.campaign_poll()")
        self.assertEqual(end[0], 3)
        self.acknowledge(campaign, end)
        scene.evaluate("return ipc.battle_poll()")
        scene.evaluate("return ipc.battle_idle(7)")
        # Old tavern/map messages accumulated while the scene server was idle:
        self.assertEqual(campaign.evaluate("return ipc.chat_put(0,0,'Alice','old1')"), (1,))
        self.assertEqual(campaign.evaluate("return ipc.chat_put(0,0,'Bob','old2')"), (1,))
        # Starting a new scene advances M.chat_cursor past old lines; only messages sent after START appear:
        gen2 = self.start(campaign, scene, bid=42)
        scene.evaluate(f"return ipc.battle_send_ready(42,{gen2})")
        self.assertEqual(scene.evaluate("return ipc.chat_next(1)"), (0, "", ""))
        self.assertEqual(campaign.evaluate("return ipc.chat_put(0,0,'Bob','fresh')"), (1,))
        self.assertEqual(scene.evaluate("return ipc.chat_next(1)"), (1, "Bob", "fresh"))


if __name__ == "__main__":
    unittest.main()

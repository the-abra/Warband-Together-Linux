"""Boot unmodified WSE2 dedicated engines in an isolated copy and time real scenes.

An external fixture submits scene jobs through the production Lua IPC. No Steam
client is driven, so samples end at Scene Server READY.
"""
import argparse
from contextlib import ExitStack, closing
import ctypes as C
from ctypes import wintypes as W
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import statistics
import subprocess
import time

from test_coop_ipc import LuaIPC, ROOT


from runtime_probe import wait_for, sample_process, unused_port, stop, percentiles

def launch(stack, runtime, module_name, server, executable, port, index=None, load_save=False,
           mission=None, fixture_tag=None, test_world=False):
    config_name = "server_config.ini" if index is None else "battle_config_0.ini"
    script_name = "campaign.txt" if index is None else "battle_0.txt"
    fixture_dir = runtime / "fixture"
    fixture_dir.mkdir(exist_ok=True)
    config = (server / config_name).read_text(encoding="utf-8")
    config = re.sub(r"(?m)^iServerPort=.*$", f"iServerPort={port}", config)
    log_name = fixture_tag or script_name + (".restored" if load_save else "")
    config = re.sub(r"(?m)^sLogPath=.*$", f"sLogPath=Logs/{log_name}.log", config)
    script = (server / script_name).read_text(encoding="utf-8")
    script = re.sub(r"(?m)^set_port .*$", f"set_port {port}", script)
    if index is not None:
        script = re.sub(r"(?m)^set_server_name .*$", f"set_server_name CoopBattle{index}", script)
    if index is None:
        config = re.sub(r"(?m)^\[Coop\]\r?$", "[Coop]\nsave_slot=9\n" + ("test_world=1\ntest_uids=123" if test_world else "test_world=0"), config)
    if mission:
        script = re.sub(r"(?m)^set_mission .*$", f"set_mission {mission}", script)
    script = re.sub(r"(?m)^set_pass_admin .*$", "set_pass_admin", script)
    script = re.sub(r"(?m)^set_pass_admin\r?\n", "", script)
    conf = fixture_dir / (fixture_tag + ".ini" if fixture_tag else config_name)
    commands = fixture_dir / (fixture_tag + ".txt" if fixture_tag else script_name)
    conf.write_text(config, encoding="ascii")
    commands.write_text(script, encoding="ascii")
    stdio = stack.enter_context((fixture_dir / (log_name + ".stdout")).open("wb"))
    args = [runtime / executable, "--config-path", conf.relative_to(runtime),
            "-r", commands.relative_to(runtime), "--module", module_name]
    if index is None:
        args.extend(("--save-no", "9"))
    if load_save:
        args.append("--load-game")
    console_tick = index is None and "bHttpServerQueries=false" in config
    startup = None
    creation = subprocess.CREATE_NO_WINDOW
    if console_tick:
        launcher = server.parent / "CoopCampaignLauncher.exe"
        if not launcher.is_file():
            raise RuntimeError("The isolated campaign requires the current console tick helper.")
        startup = subprocess.STARTUPINFO()
        startup.dwFlags = subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 0
        creation = subprocess.CREATE_NEW_CONSOLE
    streams = {} if console_tick else dict(stdout=stdio, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    process = subprocess.Popen(args, cwd=runtime, creationflags=creation, startupinfo=startup, **streams)
    stack.callback(stop, process)
    if console_tick:
        log = runtime / "Logs" / (log_name + ".log")
        wait_for(lambda: log.is_file() and "[COOP] HAZIR:" in log.read_text(encoding="utf-8", errors="replace"),
                 65, "Campaign did not initialize its world before console attachment.")
        helper_log = stack.enter_context((fixture_dir / (log_name + ".tick.stdout")).open("wb"))
        helper = subprocess.Popen([launcher, "--campaign-tick-helper", str(process.pid)],
                                  stdout=helper_log, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        stack.callback(stop, helper)
        def console_ready():
            if helper.poll() is not None:
                raise RuntimeError("Campaign console helper exited during startup.")
            return "[COOP] Konsol IPC tetigi aktif." in log.read_text(encoding="utf-8", errors="replace")
        wait_for(console_ready, 10, "Campaign console tick was not confirmed.")
    return process


def stage_runtime(output, runtime):
    installed = ROOT.parent
    module_name = "CoopSmoke" + datetime.now().strftime("%m%d%H%M%S%f")
    modules = runtime / "Modules"
    module = modules / module_name
    shutil.copytree(output, module)
    native = installed / "Modules/Native"
    for folder in ("Data", "SceneObj", "Resource"):
        if (native / folder).is_dir():
            shutil.copytree(native / folder, module / folder, dirs_exist_ok=True)
    for folder in ("CommonRes", "Data", "Textures", "Sounds", "languages", "music", "WSE2"):
        if (installed / folder).is_dir():
            shutil.copytree(installed / folder, runtime / folder)
    for name in ("mb_warband_wse2_dedicated_campaign_x64.exe", "mb_warband_wse2_dedicated_x64.exe",
                 "lua5164.dll", "steam_api64.dll", "steam_api_wse2.dll", "fmodex64.dll",
                 "steam_appid.txt", "msvcp140.dll", "msvcr120.dll", "vcruntime140.dll", "zlib1.dll"):
        if (installed / name).is_file():
            shutil.copyfile(installed / name, runtime / name)
    (runtime / "Logs").mkdir()
    storage = runtime / "WSE" / module_name
    storage.mkdir(parents=True)
    return module_name, module, storage



def verify_module(output):
    output = output.resolve()
    build = (ROOT / "build").resolve()
    if build not in output.parents or not (output / "build-manifest.json").is_file():
        raise RuntimeError("Select a manifested module beneath this repository's build directory.")
    manifest = json.loads((output / "build-manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["files"].items():
        path = (output / name).resolve()
        if output not in path.parents or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Staged file differs from packaged input: {name}")
    return output


def smoke(output, rounds=3):
    output = verify_module(output)
    runtime = output.parent / ("runtime-" + datetime.now().strftime("%H%M%S-%f"))
    module_name, module, storage = stage_runtime(output, runtime)
    db_path = storage / "coop_battle_ipc.db"
    port = unused_port()
    scene_slot = 1
    results = {"scope": "WSE2 server-only synthetic scene requests", "samples": [], "errors": []}

    def slot(state=None):
        if not db_path.is_file():
            return None
        with closing(sqlite3.connect(db_path)) as db:
            try:
                row = db.execute("SELECT state,idle,worker FROM slots WHERE slot=?", (scene_slot,)).fetchone()
            except sqlite3.OperationalError:
                return None
        return row if row and (state is None or row[0] == state) else None

    def log_has(file, marker):
        return file.is_file() and marker in file.read_text(encoding="utf-8", errors="replace")

    try:
        with ExitStack() as stack:
            camp = launch(stack, runtime, module_name, module / "server",
                          "mb_warband_wse2_dedicated_campaign_x64.exe", port)
            scene = launch(stack, runtime, module_name, module / "server",
                           "mb_warband_wse2_dedicated_x64.exe", unused_port(port + 1), scene_slot)
            wait_for(lambda: log_has(runtime / "Logs/campaign.txt.log", "WAL) baslatildi: ok=1"),
                     45, "Campaign did not initialize the WSE2 Lua SQLite binding.")
            wait_for(lambda: slot(0) == (0, 1, 1), 40, "Scene server did not publish a warm slot.")
            fixture = LuaIPC(db_path)
            stack.callback(fixture.close)
            fixture.evaluate("return ipc.campaign_init()")
            # Use shipped map IDs from the unchanged Native scene order.
            scene_ids = [497] * rounds + [103] * rounds + [191]
            for index, scene_id in enumerate(scene_ids, 1):
                with closing(sqlite3.connect(db_path)) as db:
                    current = db.execute("SELECT scene FROM slotscene WHERE slot=?", (scene_slot,)).fetchone()
                if scene_id == 103:
                    label = "tavern_reused" if current == (103,) else "tavern_map_load"
                else:
                    label = "siege_map_load" if scene_id == 191 else "field_already_loaded"
                generation, = fixture.evaluate(f"return ipc.campaign_reserve({scene_slot},{index})")
                if generation <= 0:
                    raise RuntimeError("Fixture could not reserve an idle slot.")
                (storage / f"coop battle {scene_slot}.ini").write_text(
                    f"battle id={index}\ngeneration={generation}\nmode={int(scene_id == 103)}\nscene id={scene_id}\n"
                    f"skind={2 if scene_id == 103 else 0}\nis siege={int(scene_id == 191)}\n"
                    f"num parties={1 if scene_id == 103 else 2}\nnpc n=0\n", encoding="ascii")
                cpu0, _, _ = sample_process(scene)
                started = time.perf_counter()
                if fixture.evaluate(f"return ipc.campaign_send_start({scene_slot},{index},{generation})") != (1,):
                    raise RuntimeError("Fixture could not publish START.")
                published = time.perf_counter()
                wait_for(lambda: slot(3), 20, f"Scene never reached READY for {label}.")
                observed = time.perf_counter()
                cpu1, ws, peak = sample_process(scene)
                results["samples"].append({"label": label, "bid": index, "generation": generation,
                                            "start_to_ready_ms": round((observed - started) * 1000, 1),
                                            "publish_call_ms": round((published - started) * 1000, 1),
                                            "publish_return_to_ready_ms": round((observed - published) * 1000, 1),
                                            "scene_cpu_ms": round(cpu1 - cpu0, 1),
                                            "working_set_bytes": ws, "peak_working_set_bytes": peak})
                # Exercise cancellation/reuse with no real player or world mutation.
                fixture.evaluate(f"return ipc.campaign_recover({scene_slot},{index},{generation})")

                def crash_event():
                    item = fixture.evaluate("return ipc.campaign_poll()")
                    return item if item[0] == 4 else None

                event = wait_for(crash_event, 10, "Missing CRASH event after fixture cancellation.")
                if fixture.evaluate(f"return ipc.campaign_ack({event[5]},{scene_slot},{index},{generation})") != (1,):
                    raise RuntimeError("Fixture could not acknowledge CRASH.")
                wait_for(lambda: slot(0) == (0, 1, 1), 25, "Scene slot could not be reused after cancellation.")
            results["campaign_process"] = dict(zip(("cpu_ms", "working_set_bytes", "peak_working_set_bytes"), sample_process(camp)))
    except Exception as error:
        results["errors"].append(str(error))
        raise
    finally:
        results["latency"] = {}
        for label in {sample["label"] for sample in results["samples"]}:
            results["latency"][label] = percentiles(
                [sample["start_to_ready_ms"] for sample in results["samples"] if sample["label"] == label])
        results["completed"] = len(results["samples"])
        results["requested"] = rounds * 2 + 1
        results["uncompleted_rate"] = 1 - results["completed"] / results["requested"]
        report = runtime / "transition-runtime.json"
        report.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(f"WSE2 runtime evidence: {report}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module_dir", type=Path)
    parser.add_argument("--rounds", type=int, default=3, choices=range(1, 21))
    args = parser.parse_args()
    smoke(args.module_dir, args.rounds)

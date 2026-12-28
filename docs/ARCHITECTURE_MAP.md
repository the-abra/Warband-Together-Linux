# Architecture Map (AIDD Quick Index)

Use this index to locate modules without scanning the whole repository.

## Top-Level Directories

| Path | Purpose |
|---|---|
| `AGENTS.md` | Mandatory engineering rules, 250/400 line limits, naming, and verification gates |
| `start-coop.sh` & `Makefile` | Single Linux/Proton GE entry point and common dev/CI/Docker targets |
| `config/` | Shared JSON configs (`version.json`, `network.json`, `ipc_commands.json`, `wse2_builds.json`, `rules_defaults.json`, `legacy_limits_phase_b.json`) |
| `golauncher/` | Pure-Go launcher, Steam SDR tunnel, runtime WSE2 patcher, font merger, and `--headless` server controller |
| `module_files/` | Runtime assets copied into `Modules/CoopCampaign/` (`lua/`, `languages/`, `server/`, `Resource/`, `Sounds/`) |
| `module_system/` | Warband Python 2.7 Module System + `module_coop_*.py` (Phase B refactor target) |
| `tools/` | Build, release, config generation, hygiene/limit/commit validators, and test suites |
| `tools/linux/` | Proton GE installer and launch wrapper scripts |
| `deploy/linux-server/` | Headless Docker (`Wine + Xvfb + coop-server`), Compose, backup, and systemd unit |
| `docs/` | Protocol, changelog, architecture, Linux/Proton GE, headless server, and branch protection guides |

## `golauncher/` Domain Map

- **Config:** `config_embed.go` (`//go:embed config/*.json`)
- **Entry & HTTP UI:** `main.go`, `main_api.go`, `main_ui.go`, `ui/`
- **App Lifecycle:** `app_core.go`, `app_setup.go`, `app_worlds.go`, `app_host.go`, `app_campaign_watch.go`, `app_battles.go`, `app_join.go`, `app_game.go`
- **Files & Patching:** `files_paths.go`, `files_sync.go`, `files_patch.go`, `files_settings.go`, `files_saves.go`, `wse2.go`
- **Networking & Steam:** `tunnel_types.go`, `tunnel_host.go`, `tunnel_client.go`, `tunnel_loop.go`, `tunnel_stats.go`, `steam.go`, `steam_win_core.go`, `steam_win_lobby.go`, `steam_win_net.go`, `steam_win_voice.go`, `steam_other.go`, `steam_fake.go`, `lan.go`, `udp.go`, `udp_windows.go`, `udp_other.go`
- **Scene Voice Chat (v65):** `voice_proto.go`, `voice_hub.go`, `voice_engine.go`, `voice_mixer.go`, `voice_step.go`, `voice_app.go`, `voice_windows.go`, `voice_other.go`
- **Headless Server & Control:** `headless_udp.go`, `headless_http.go`, `campaign_cmd.go`, `campaign_tick_windows.go`, `campaign_tick_other.go`
- **Sessions, Diagnostics & Assets:** `session_store.go`, `session_rules.go`, `diagnostics.go`, `connection_metrics.go`, `gameflow.go`, `fonts_parse.go`, `fonts_merge.go`, `texts.go`

## `module_files/lua/` Map

- `main.lua`: WSE2 Lua entry point & global callback wrappers
- `coop/config_generated.lua`: Auto-generated from `config/ipc_commands.json`
- `coop/battle_ipc.lua`: Thin façade re-exporting `ipc_db`, `ipc_slots`, `ipc_social`, `ipc_control`
- `coop/ipc_db.lua`: SQLite open, WAL migrations, query/write helpers, heartbeat
- `coop/ipc_slots.lua`: Campaign & scene slot 7-state FSM and event publishing
- `coop/ipc_social.lua`: Dialog chunking, chat, presence, and `tx_log` idempotency
- `coop/ipc_control.lua`: Cross-platform `control_queue` + `coop_cmd.txt` control channel
- `coop/chess.lua`: 3D tavern chess rules engine
- `coop/bridge.lua`: Dialog/quest/metric/test bridge helpers
- `coop/text.lua` & `coop/text_parse.lua`: Cross-language client translation matcher

## `tools/` Key Scripts

- `generate_config.py`: Syncs `config/*.json` → `golauncher/config/` & `module_files/lua/coop/config_generated.lua`
- `check_file_limits.py`: Enforces soft `250` / hard `400` total line limits + Phase B ratchet
- `check_versions.py`: Verifies `config/version.json` parity across Go, Python, and `module.ini`
- `check_commits.py`: Enforces Conventional Commits and branch naming
- `check_repo_hygiene.py`: Blocks secrets, binaries, `map.txt`, forbidden Lua calls, and locale drift
- `validate_release.py` & `release_manifest.py`: Cross-platform module build & release manifest verification
- `litdum_parser.py`, `import_litdum_pack.py`, `generate_litdum_modules.py`, `check_litdum_pack.py`, `test_litdum_pack.py`: Optional Diplomacy 4.litdum Reloaded! pack importer, generator, validator, and tests
- `ipc_test_harness.py`, `test_coop_ipc_slots.py`, `test_coop_ipc_features.py`: LuaJIT/DLL IPC tests

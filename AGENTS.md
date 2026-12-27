# AGENTS.md — AI-Driven Development Rules for Warband-Together

This file is the primary contract for any AI coding agent or human contributor working in this repository. Follow these rules strictly before editing code.

## 1. Project Context & Hard Constraints

- **Game / Engine:** Mount & Blade: Warband `v1.174` + **WSE2 `1.1.5.8`** (test support: `1.1.5.9`).
- **3 Runtime Layers:**
  1. `module_system/` — Python 2.7 Warband Module System (`variables.txt` is append-only; NEVER shift existing variable indexes or `ID_parties.py` / `ID_troops.py` / `ID_factions.py`).
  2. `module_files/lua/` — WSE2 Lua 5.1/LuaJIT sandbox with `lsqlite3` WAL IPC. Wrap exported callbacks in `pcall`. **FORBIDDEN:** `os.execute`, `io.popen`, `os.getenv`, `require("ffi")`.
  3. `golauncher/` — Pure Go `1.24` (`go.mod` has **zero external dependencies**; keep stdlib-only).
- **Network / Security:** Steam SDR relay (IP hidden) is the default for player-hosted sessions. Direct UDP (`--headless`) is opt-in with constant-time token auth.
- **Copyright:** NEVER commit `map.txt`, WSE2 binaries (`.exe`/`.dll`/`.so`), `steam_api64.dll`, `.sav`, `.db*`, `.log`, `.bak`, or real server passwords.

## 2. File Size Limits (Strict — Total Raw Lines)

Every `.go`, `.lua`, `.py`, `.sh` file in **Phase A** (`golauncher/`, `module_files/lua/`, `tools/`, `deploy/`, `.githooks/`) is measured by **total raw line count** (blank lines, comments, and tests included):

- **Soft limit:** `250` lines (warning — prefer splitting into a cohesive sibling file).
- **Hard limit:** `400` lines (CI/pre-commit **FAIL**).
- **Phase B ratchet:** Legacy Python 2.7 `module_system/module_coop_*.py` and `tools/test_coop_phase_ab.py` are capped in `config/legacy_limits_phase_b.json`. They may **shrink**, never grow.

Enforced by: `python3 -B tools/check_file_limits.py`

## 3. Directory & Naming Conventions (AIDD-Friendly)

| Layer | Pattern | Rules |
|---|---|---|
| Go (`golauncher/`) | `<domain>_<role>.go` | Keep `package main` flat; group by domain (`app_*.go`, `files_*.go`, `tunnel_*.go`, `steam_win_*.go`, `headless_*.go`, `session_*.go`). Tests: `<domain>_<role>_test.go`. Platform files: `*_windows.go` / `*_other.go`. |
| Lua (`module_files/lua/coop/`) | `<domain>_<role>.lua` | Return a module table `M`. Keep `battle_ipc.lua` as a thin façade re-exporting `M.*`. |
| Python (`tools/`) | `<verb>_<subject>.py` | `snake_case`. Tests: `test_<domain>_<aspect>.py`. |
| Config (`config/`) | `<domain>.json` | Pure JSON single source of truth (no comments). Sync via `tools/generate_config.py`. |
| Docs (`docs/`) | `<UPPER_SNAKE>.md` | Keep `docs/ARCHITECTURE_MAP.md` updated whenever adding/moving files. |

### Identifier Naming

- **Go:** exported `PascalCase`, unexported `camelCase`, constants `camelCase` (no `ALL_CAPS`), `error` always last return value.
- **Lua:** `snake_case` local functions/variables, `M` module table, `UPPER_SNAKE_CASE` constants.
- **Python:** PEP 8 (`snake_case` functions/variables, `UPPER_SNAKE_CASE` constants, `PascalCase` classes).

## 4. JSON Configuration Single Source of Truth

Do **not** hardcode shared magic numbers (ports, pool sizes, timeouts, IPC command IDs, WSE2 SHA-256 hashes, default world rules) across languages:

- Edit `config/network.json`, `config/ipc_commands.json`, `config/wse2_builds.json`, or `config/rules_defaults.json`.
- Run `python3 tools/generate_config.py` to regenerate `module_files/lua/coop/config_generated.lua` and sync `golauncher/config/*.json` (embedded via `//go:embed`).
- CI verifies zero drift with `python3 -B tools/generate_config.py --check`.
- Protocol / build / save versions live in `config/version.json` (checked by `tools/check_versions.py`).

## 5. Mandatory Verification Before Finishing

```bash
python3 -B tools/generate_config.py --check
python3 -B tools/check_file_limits.py
python3 -B tools/check_versions.py
python3 -B tools/check_repo_hygiene.py
python3 -B tools/check_commits.py --self-test
(cd golauncher && gofmt -l . && go vet -unsafeptr=false ./... && go test -vet=off -count=1 ./...)
luac -p module_files/lua/main.lua module_files/lua/coop/*.lua
python3 -B tools/test_connection_metrics.py
```

## 6. Commit & Branch Policy

- **Conventional Commits** required: `<type>(<scope>): <subject>` (≤ 72 chars, lowercase subject, no trailing period).
- Branch names: `feat/*`, `fix/*`, `ci/*`, `docs/*`, `refactor/*`, `perf/*`, `test/*`, `chore/*`, `release/v*`, `hotfix/v*`.
- Never push directly to `main`; use Pull Requests with linear history.

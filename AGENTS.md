# AGENTS.md — Repository Guide for Autonomous Agents

This repository is a Linux-first (Proton 9.0 / GE-Proton & Docker headless) co-op campaign stack for **Mount & Blade: Warband `v1.174` + WSE2 `1.1.5.8`** (test support: `1.1.5.9`).
Read this file and [docs/ARCHITECTURE_MAP.md](docs/ARCHITECTURE_MAP.md) before editing any code.

For changes to protocol compatibility, saves, or release numbers, read [config/version.json](config/version.json) and [docs/PROTOCOL.md](docs/PROTOCOL.md) first.

## Non-Negotiable Rules

1. **Language policy:**
   - All code, identifiers, comments, docstrings, scripts, Makefiles, CI workflows, docs, and commit messages MUST be in **English**.
   - Launcher UI strings MUST keep key and placeholder parity across all locales in [golauncher/ui/strings.json](golauncher/ui/strings.json) (enforced by [tools/check_repo_hygiene.py](tools/check_repo_hygiene.py)).
2. **Clean root directory:**
   - Allowed root files: `AGENTS.md`, `LICENSE`, `Makefile`, `README.md`, `start-coop.sh`, `.editorconfig`, `.gitattributes`, `.gitignore`.
   - Allowed root directories: `.git`, `.githooks`, `.github`, `config`, `deploy`, `docs`, `golauncher`, `module_files`, `module_system`, `tools`.
   - Do not add stray hidden dotfiles (`.env`, backups, temp files) at the repo root.
   - Local build outputs go strictly under ignored `dist/`; Linux runtime/browser/cache state goes under `~/.cache/warband-together/` or Steam `compatdata/`.
3. **Line Limits & File Splitting Policy (enforced by CI & hooks):**
   - **Limits:** `250` lines soft warning (`WARN`), `400` lines hard failure (`FAIL`, exit `1`) enforced by [tools/check_file_limits.py](tools/check_file_limits.py). Counts **total raw lines** (blank lines, comments, and tests included).
   - **Phase A scope:** `.go`, `.lua`, `.py`, `.sh` under `golauncher/`, `module_files/lua/`, `tools/`, `deploy/`, and `.githooks/`.
   - **Phase B ratchet:** Legacy Python 2.7 `module_system/module_coop_*.py` and `tools/test_coop_phase_ab.py` are capped in [config/legacy_limits_phase_b.json](config/legacy_limits_phase_b.json). They may **shrink**, never grow.
   - **Remediation rule:** **NEVER** compress formatting, minify code, strip comments/docstrings, or cram multiple statements onto single lines to satisfy limits. Split vertically by domain or horizontally into cohesive sibling files (`<domain>_<role>.go`, `ipc_<domain>.lua`, topic-scoped `test_*.py`).
4. **Layer Boundaries & Hard Runtime Constraints:**
   - **`module_system/` (Python 2.7):** `variables.txt` is append-only; NEVER shift existing variable indexes or `ID_parties.py` / `ID_troops.py` / `ID_factions.py`. Never commit `FRAME-PROBE` test instrumentation.
   - **`module_files/lua/` (WSE2 Lua 5.1/LuaJIT sandbox):** Uses `lsqlite3` WAL IPC. Wrap exported callbacks in `pcall`. **FORBIDDEN:** `os.execute`, `io.popen`, `os.getenv`, `require("ffi")`. Keep `coop/battle_ipc.lua` as a thin façade re-exporting `M.*`.
   - **`golauncher/` (Pure Go `1.24`):** Flat `package main`, **zero external dependencies** (stdlib-only). Group by domain (`app_*.go`, `files_*.go`, `tunnel_*.go`, `steam_win_*.go`, `headless_*.go`, `session_*.go`); split platforms via `*_windows.go` / `*_other.go`.
   - **Network & security:** Steam SDR relay (IP hidden) is the default for player-hosted sessions. Direct UDP (`--headless`) is opt-in and MUST enforce constant-time token auth.
   - **Copyright & secrets:** NEVER commit `map.txt`, WSE2 binaries (`.exe`/`.dll`/`.so`), `steam_api64.dll`, `.sav`, `.db*`, `.log`, `.bak`, `*.yedek_*`, `launcher_settings*.json`, `.env`, or real server passwords (keep `DEGISTIR` placeholder in `module_files/server/*.txt`).
5. **Contract-First JSON Configuration (Single Source of Truth):**
   - Do **not** hardcode shared magic numbers (ports, pool sizes, timeouts, IPC command IDs, WSE2 SHA-256 hashes, default world rules) across Go, Lua, and Python.
   - Edit `config/network.json`, `config/ipc_commands.json`, `config/wse2_builds.json`, or `config/rules_defaults.json`, then run `make config` (`python3 -B tools/generate_config.py`) to regenerate `module_files/lua/coop/config_generated.lua` and sync `golauncher/config/*.json` (embedded via `//go:embed`).
   - Protocol, build, and save versions live in `config/version.json`. CI verifies zero drift with `python3 -B tools/generate_config.py --check` and `python3 -B tools/check_versions.py`.
6. **Pre-Flight & Git / Commit Discipline:**
   - Enable hooks once with `make hooks` (`core.hooksPath=.githooks`). **NEVER** bypass hooks (`--no-verify`).
   - Never commit or push directly to `main`; use Pull Requests with linear history (`squash` or `rebase` merge).
   - **Branch naming:** `feat/*`, `fix/*`, `ci/*`, `docs/*`, `refactor/*`, `perf/*`, `test/*`, `chore/*`, `release/v*`, `hotfix/v*`.
   - **Conventional Commits (strict):** `<type>(<scope>): <subject>` (enforced by [tools/check_commits.py](tools/check_commits.py)).
     - Types: `feat`, `fix`, `perf`, `refactor`, `test`, `docs`, `ci`, `build`, `chore`, `revert`.
     - Scopes: `module`, `coop`, `lua`, `ipc`, `launcher`, `tunnel`, `ui`, `fonts`, `i18n`, `tools`, `linux`, `proton`, `docker`, `server`, `ci`, `release`, `docs`, `deps`, `version`.
     - Header: ≤ 72 chars, lowercase imperative subject, no trailing period.
     - **Detailed commit body:** Leave a blank line after the header. For any non-trivial change, include concise structured sections covering **Why** (root cause / motivation), **What** (key files and behavior changed), and **Verification** (exact commands and observed results, plus any skipped/unavailable checks).
     - **Breaking changes:** Mark the header with `!` (e.g., `feat(tunnel)!: ...`), add a `BREAKING CHANGE:` footer, and update `config/version.json`.
     - **Atomic commits:** One logical change per commit. Never bundle unrelated edits, and never leave unrelated work modified or staged.
   - **Verification gate:** Run `make check && make lint && make test` after the final edit and report exact observed output before finishing.

## Naming Conventions

| Layer | File Pattern | Identifier Rules |
|---|---|---|
| Go (`golauncher/`) | `<domain>_<role>.go`, `*_test.go` | Exported `PascalCase`, unexported `camelCase`, constants `camelCase` (no `ALL_CAPS`), `error` always last return value. |
| Lua (`module_files/lua/coop/`) | `<domain>_<role>.lua` | `snake_case` locals/functions, `M` module table, `UPPER_SNAKE_CASE` constants. |
| Python (`tools/`) | `<verb>_<subject>.py`, `test_<domain>_<aspect>.py` | PEP 8 (`snake_case` functions/variables, `UPPER_SNAKE_CASE` constants, `PascalCase` classes). |
| Config (`config/`) | `<domain>.json` | Pure JSON single source of truth (no comments). |
| Docs (`docs/`) | `<UPPER_SNAKE>.md` | Keep `docs/ARCHITECTURE_MAP.md` updated when adding or moving files. |

## Ruthless Audit & Remediation Discipline

Apply this mindset to every feature change, code review, and bug hunt — never soften findings or trust assumptions:

1. **Intended vs. Actual:** Never trust comments, manifest flags, function names, or mocked unit tests as proof that behavior works. Trace the real call graph end-to-end across Go launcher → SQLite WAL / `coop_cmd` → Lua → WSE2 → Steam SDR/Proton and contrast what the code *claims* against what it *actually* executes.
2. **Adversarial Failure-Mode Checklist:** Before signing off on any change or audit, actively hunt for:
   - Swallowed errors and silent fallbacks (ignored Go `error`, bare Lua `pcall` discarding failures, returning healthy/empty status when Steam or SQLite fails).
   - Destructive fallbacks (overwriting saves/settings on parse errors, wiping `Modules/CoopCampaign/` or compatdata without backup, shifting `variables.txt` indexes, regenerating broken NPOT fonts over working native glyphs).
   - Races, stale state, and non-idempotent retries (SQLite WAL lock contention, unguarded `tx_log` commands, leaked `control_queue` rows, double-launching `AppID 48700`, missing HTTP/RPC/subprocess timeouts).
   - Resource leaks and orphaned processes (orphaned `mb_warband_wse2_x64*.exe` scene servers on crash/exit, unbounded polling loops, dead shims, duplicate browser windows/profiles).
   - Disabled or bypassed guards (skipping constant-time token comparison on `--headless` UDP, exposing mutating HTTP endpoints without `X-Coop` check, forbidden Lua calls, leaking binaries or credentials).
   - Silent/dead UI interactions (buttons reporting "started" without a live child process, swallowed launcher errors, version mismatch errors without actionable recovery steps).
3. **Evidence & Fix-Plan Standard:**
   - Cite exact files and line numbers for every claim; verify all callers/references before declaring code dead.
   - Separate verified bugs (fix immediately) from destructive, product, or protocol changes (confirm explicitly before changing contracts or save compatibility).
   - Execute remediations in atomic waves: **root-cause fix → focused regression test → `make check && make lint && make test` → detailed conventional commit**.
4. **Exploratory Audit Target Selection:**
   - Prioritize parity gaps between Go launcher API/config, Lua IPC handlers, Module System hooks, Linux/Proton wrappers, and Workshop vs. repo `build-manifest.json` compatibility.
   - Rotate across untouched domains (`app_*`, `files_*`, `tunnel_*`, `steam_win_*`, `headless_*`, `ipc_*`, `tools/linux/`, `deploy/linux-server/`).
5. **Preventing Recurring Mistakes (Lessons from Audits):**
   - **Single `AppID 48700` owner on Steam:** Never call `steam://rungameid/48700` while `CoopCampaignLauncher.exe` is running (both call `SteamAPI_Init(48700)` → `"Game already running"`). Route Steam Play through `tools/linux/steam-launch-wrapper.sh %command%`.
   - **Proton & DXVK stability:** `GE-Proton11-7` crashes WSE2 clients (`0xC0000409`); keep `Proton 9.0 (Beta)` default in isolated `compatdata/48700-proton9`, keep `bThreadedRenderer=false` for DXVK, and guard font merging (`nextPow2` + `COOP_SKIP_FONT_MERGE=1`).
   - **Workshop vs. repo parity:** Keep `splitLuaModuleFiles` optional when validating `build-manifest.json` so repo launchers stay compatible with monolithic Workshop builds, and flag when upstream Workshop binaries lack fork-only CLI flags.
   - **Direct UDP (`--headless`) auth:** Never ship `return true` auth stubs; keep constant-time token verification (`crypto/subtle.ConstantTimeCompare`) whenever Direct UDP is enabled.
   - **Verify real runtime seams, not just mocked tests:** `steam_fake.go` unit tests do not catch `SteamAPI_Init`, Proton crashes, DXVK font corruption, or `lua5164.dll` bugs. Explicitly report skipped/unavailable runtime checks (e.g., missing `python2`, `lua5164.dll`, or `docker build`).
   - **Keep docs and generated artifacts aligned:** Update `docs/ARCHITECTURE_MAP.md`, `config/*.json` (+ `make config`), and docstrings in the same commit as structural or default changes.

## Detailed Guides

- [docs/ARCHITECTURE_MAP.md](docs/ARCHITECTURE_MAP.md) — Directory, Go domain, Lua IPC, and tooling index
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) — Hooks, commit format, branch rules, and hygiene
- [docs/BRANCH_PROTECTION.md](docs/BRANCH_PROTECTION.md) — GitHub branch protection and merge rules
- [docs/LINUX_PROTON_GE.md](docs/LINUX_PROTON_GE.md) — Linux, Steam wrapper, and Proton setup
- [docs/LINUX_HEADLESS_SERVER.md](docs/LINUX_HEADLESS_SERVER.md) — Docker/Wine/Xvfb dedicated server stack
- [docs/PROTOCOL.md](docs/PROTOCOL.md) — Co-op protocol and save compatibility reference
- [docs/FILES.md](docs/FILES.md) — Runtime and module file layout

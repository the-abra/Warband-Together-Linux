# Contributing to Warband-Together

Thank you for contributing! Because Warband-Together coordinates compiled Warband Module System opcodes, Lua/SQLite WAL IPC, and runtime WSE2 x64 patches, strict CI and commit hygiene protect player saves and multiplayer compatibility.

## 1. Local Setup (Mandatory)

Enable repository Git hooks once after cloning:

```bash
./tools/install_hooks.sh
```

This configures `core.hooksPath=.githooks` to run:
- `commit-msg`: validates Conventional Commits via `tools/check_commits.py`
- `pre-commit`: validates branch name, hygiene/secrets/Lua sandbox rules, `config/version.json` SSOT, `gofmt`, Lua syntax, and shell syntax (`bash -n` + `shellcheck`)
- `pre-push`: blocks accidental direct pushes to `main` and runs fast Go + Python tests

## 2. Commit Message Format (Conventional Commits)

```text
<type>(<scope>): <subject>
```

- **Types:** `feat`, `fix`, `perf`, `refactor`, `test`, `docs`, `ci`, `build`, `chore`, `revert`
- **Scopes:** `module`, `coop`, `lua`, `ipc`, `launcher`, `tunnel`, `ui`, `fonts`, `i18n`, `tools`, `linux`, `proton`, `docker`, `server`, `ci`, `release`, `docs`, `deps`, `version`
- **Rules:** lowercase start, imperative mood, no trailing period, header ≤ 72 chars.
- **Detailed commit body:** leave a blank line after the header; for non-trivial changes include **Why** (root cause / motivation), **What** (key files and behavior changes), and **Verification** (exact checks run and any skipped seams).
- **Atomic commits:** one logical change per commit; never bypass hooks (`--no-verify`) or bundle unrelated work.
- **Breaking protocol/save changes:** add `!` (`feat(tunnel)!: ...`) and a `BREAKING CHANGE:` footer, and update `config/version.json`.

## 3. Branch Naming

- Allowed: `main`, `feat/*`, `fix/*`, `ci/*`, `docs/*`, `refactor/*`, `perf/*`, `test/*`, `chore/*`, `release/v*`, `hotfix/v*`.
- Never commit directly to `main`; open a Pull Request and use **squash** or **rebase** merge (linear history).

## 4. Copyright & Clean Repository Rules

Never commit:
- `map.txt`, WSE2 binaries (`.exe`/`.dll`/`.so`), `steam_api64.dll`
- Savegames (`.sav`), SQLite databases (`.db*`), logs (`.log`), backups (`.bak`, `*.yedek_*`)
- Real server passwords in `module_files/server/*.txt` (keep `DEGISTIR` placeholder)
- Forbidden Lua sandbox calls (`os.execute`, `io.popen`, `os.getenv`, `require("ffi")`)

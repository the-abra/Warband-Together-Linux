## Summary

<!-- Briefly describe what this PR changes and why. -->

## Type of Change

- [ ] `feat` (new feature)
- [ ] `fix` (bug fix)
- [ ] `perf` / `refactor` / `test`
- [ ] `ci` / `build` / `docs` / `chore`

## Mandatory Engineering Checklist

- [ ] PR title and all commits follow **Conventional Commits** (`type(scope): subject`).
- [ ] Branch name follows repository rules (`feat/*`, `fix/*`, `ci/*`, `docs/*`, `release/v*`, etc.).
- [ ] `python3 tools/check_versions.py` passes (`config/version.json` matches all constants).
- [ ] `python3 tools/generate_config.py --check` passes (`config/*.json` in sync with Go and Lua).
- [ ] `python3 tools/check_file_limits.py` passes (total raw lines ≤ 400 hard, ≤ 250 soft target; Phase B ratchet not increased).
- [ ] `python3 tools/check_repo_hygiene.py` passes (no binaries, `map.txt`, `.sav`, `.db`, secrets, or forbidden Lua calls).
- [ ] If `coop_ev_*` messages changed: `docs/PROTOCOL.md` is updated and `protocol` bumped if breaking.
- [ ] Existing `module_system/variables.txt` indexes were **NOT** shifted (append-only).
- [ ] `gofmt -l`, `go vet -unsafeptr=false ./...`, `go test ./...`, and `test_connection_metrics.py` passed locally (`test_coop_ipc_*.py` on Windows/WSE2).
- [ ] Linux / Proton GE & headless Docker impact evaluated (if applicable).

## Test Output

```text
Paste exact command results here.
```

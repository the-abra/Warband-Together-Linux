#!/usr/bin/env bash
set -euo pipefail

repo_root="$(git rev-parse --show-toplevel)"
chmod +x "$repo_root"/.githooks/* "$repo_root"/tools/install_hooks.sh "$repo_root"/tools/check_*.py
git -C "$repo_root" config core.hooksPath .githooks
echo "OK: Git hooks enabled (.githooks). Test with: python3 tools/check_commits.py --self-test"

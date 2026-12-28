#!/usr/bin/env bash
set -euo pipefail

# Single root entry point for Linux / Proton GE setup and launch.
# Usage:
#   ./start-coop.sh           # launch via Proton GE
#   ./start-coop.sh --setup   # verify/install module files first, then exit
#   ./start-coop.sh --dry-run # print detected paths without launching

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "${1:-}" in
  --setup)
    shift
    exec "$ROOT_DIR/tools/linux/install-proton.sh" "$@"
    ;;
  --help|-h)
    sed -n '4,8p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
  *)
    exec "$ROOT_DIR/tools/linux/launch-proton.sh" "$@"
    ;;
esac

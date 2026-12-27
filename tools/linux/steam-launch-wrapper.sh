#!/usr/bin/env bash
set -euo pipefail

# Warband-Together — Steam Launch Options wrapper for Mount & Blade: Warband (AppID 48700)
# Usage in Steam -> Properties -> Launch Options:
#   /path/to/Warband-Together/tools/linux/steam-launch-wrapper.sh %command%
#
# Replaces mb_warband.exe with WSE2 (mb_warband_wse2_x64_coop5.exe or mb_warband_wse2_x64.exe)
# and injects one-shot launch arguments written by CoopCampaignLauncher via steam-launch-args.txt.

if [[ $# -eq 0 ]]; then
  echo "Usage: $0 %command%" >&2
  exit 2
fi

CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/warband-together"
ARGS_FILE="${COOP_STEAM_ARGS_FILE:-$CACHE_DIR/steam-launch-args.txt}"
export COOP_SKIP_FONT_MERGE=1

new_cmd=()
replaced=0
for arg in "$@"; do
  if [[ "$replaced" -eq 0 && "$arg" == *"mb_warband.exe" ]]; then
    game_dir="$(dirname "$arg")"
    if [[ -f "$game_dir/mb_warband_wse2_x64_coop5.exe" ]]; then
      new_cmd+=("$game_dir/mb_warband_wse2_x64_coop5.exe")
      replaced=1
      continue
    elif [[ -f "$game_dir/mb_warband_wse2_x64.exe" ]]; then
      new_cmd+=("$game_dir/mb_warband_wse2_x64.exe")
      replaced=1
      continue
    fi
  fi
  new_cmd+=("$arg")
done

if [[ -f "$ARGS_FILE" ]]; then
  consumed="${ARGS_FILE}.consumed"
  if mv -f "$ARGS_FILE" "$consumed" 2>/dev/null; then
    while IFS= read -r line; do
      [[ -n "$line" ]] && new_cmd+=("$line")
    done < "$consumed"
    rm -f "$consumed"
  fi
fi

exec "${new_cmd[@]}"

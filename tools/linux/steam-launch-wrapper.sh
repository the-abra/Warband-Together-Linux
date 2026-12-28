#!/usr/bin/env bash
set -euo pipefail

# Warband-Together — Single-AppID Steam Launch Options wrapper (AppID 48700)
# Usage in Steam -> Mount & Blade: Warband -> Properties -> Launch Options:
#   /path/to/Warband-Together/tools/linux/steam-launch-wrapper.sh %command%
#
# Architectural rule:
#   Steam allows only ONE running process tree per AppID (48700). Because
#   CoopCampaignLauncher.exe calls SteamAPI_Init(48700), invoking
#   steam://rungameid/48700 later always fails with "Game already running".
#   Instead, Steam launches CoopCampaignLauncher.exe as the AppID 48700 owner,
#   and clicking "Open Game" spawns mb_warband_wse2_x64_coop5.exe as a child
#   inside the exact same Steam + Proton 9.0 session (Overlay + Playtime intact).
#
# Optional env override:
#   COOP_DIRECT_WSE2=1  -> bypass CoopCampaign UI and launch WSE2 directly.

if [[ $# -eq 0 ]]; then
  echo "Usage: $0 %command%" >&2
  exit 2
fi

export COOP_NO_UI_TIMEOUT=1
export COOP_NO_BROWSER=1
export COOP_SKIP_FONT_MERGE=1

UI_URL="http://127.0.0.1:7288/"
PROFILE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/warband-together/ui-profile"

open_ui_once() {
  mkdir -p "$PROFILE_DIR"
  for _ in $(seq 1 40); do
    if curl -fsS "$UI_URL" >/dev/null 2>&1; then
      for browser in chromium google-chrome brave brave-browser; do
        if command -v "$browser" >/dev/null 2>&1; then
          "$browser" \
            --app="$UI_URL" \
            --user-data-dir="$PROFILE_DIR" \
            --class=WarbandTogether \
            --window-size=1120,800 \
            --no-first-run \
            --no-default-browser-check \
            --disable-background-timer-throttling \
            --disable-backgrounding-occluded-windows \
            --disable-renderer-backgrounding \
            --disable-features=Translate,CalculateNativeWinOcclusion,IntensiveWakeUpThrottling \
            >/dev/null 2>&1 &
          return 0
        fi
      done
      if command -v xdg-open >/dev/null 2>&1; then
        xdg-open "$UI_URL" >/dev/null 2>&1 &
      fi
      return 0
    fi
    sleep 0.5
  done
}

new_cmd=()
replaced=0
launched_ui=0
for arg in "$@"; do
  if [[ "$replaced" -eq 0 && "$arg" == *"mb_warband.exe" ]]; then
    game_dir="$(dirname "$arg")"
    coop_launcher="$game_dir/Modules/CoopCampaign/CoopCampaignLauncher.exe"
    if [[ "${COOP_DIRECT_WSE2:-0}" != "1" && -f "$coop_launcher" ]]; then
      new_cmd+=("$coop_launcher" "--no-ui-timeout" "--no-browser")
      replaced=1
      launched_ui=1
      continue
    elif [[ -f "$game_dir/mb_warband_wse2_x64_coop5.exe" ]]; then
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

if [[ "$launched_ui" -eq 1 ]]; then
  open_ui_once &
  BROWSER_PID=$!
  trap 'kill "$BROWSER_PID" 2>/dev/null || true' EXIT
fi

exec "${new_cmd[@]}"

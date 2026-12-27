#!/usr/bin/env bash
set -euo pipefail

# Warband-Together — Launch CoopCampaignLauncher.exe inside Warband's Proton GE prefix
# Reuses steam_api64.dll, AttachConsole (when available), and Wine plainUDP sockets.

APP_ID="48700"
UI_URL="http://127.0.0.1:7288/"

find_steam_root() {
  local candidates=(
    "${STEAM_ROOT:-}"
    "$HOME/.local/share/Steam"
    "$HOME/.steam/steam"
    "$HOME/.var/app/com.valvesoftware.Steam/.local/share/Steam"
  )
  for c in "${candidates[@]}"; do
    if [[ -n "$c" && -d "$c/steamapps" ]]; then
      echo "$c"
      return 0
    fi
  done
  return 1
}

find_warband_dir() {
  local steam_root="$1"
  local libraries=("$steam_root")
  local vdf="$steam_root/steamapps/libraryfolders.vdf"
  if [[ -f "$vdf" ]]; then
    while IFS= read -r line; do
      if [[ "$line" =~ \"path\"[[:space:]]+\"([^\"]+)\" ]]; then
        libraries+=("${BASH_REMATCH[1]}")
      fi
    done < "$vdf"
  fi
  for lib in "${libraries[@]}"; do
    local candidate="$lib/steamapps/common/MountBlade Warband"
    if [[ -d "$candidate" ]]; then
      echo "$candidate"
      return 0
    fi
  done
  return 1
}

find_proton() {
  if [[ -n "${PROTON_BIN:-}" && -x "$PROTON_BIN" ]]; then
    echo "$PROTON_BIN"
    return 0
  fi
  local steam_root="$1"
  # Prefer Proton 9.0 first: WSE2 1.1.5.8 client crashes with 0xC0000409 on GE-Proton11-7.
  local p9_dirs=(
    "$steam_root/steamapps/common"
    "$steam_root/compatibilitytools.d"
    "$HOME/.steam/root/compatibilitytools.d"
    "/usr/share/steam/compatibilitytools.d"
  )
  for d in "${p9_dirs[@]}"; do
    if [[ -d "$d" ]]; then
      local found9
      found9="$(find "$d" -maxdepth 1 -type d \( -name 'Proton 9*' -o -name 'GE-Proton9*' \) | sort -V | tail -n 1 || true)"
      if [[ -n "$found9" && -x "$found9/proton" ]]; then
        echo "$found9/proton"
        return 0
      fi
    fi
  done
  local compat_dirs=(
    "$steam_root/compatibilitytools.d"
    "$HOME/.steam/root/compatibilitytools.d"
    "$HOME/.var/app/com.valvesoftware.Steam/data/Steam/compatibilitytools.d"
    "/usr/share/steam/compatibilitytools.d"
    "/usr/local/share/steam/compatibilitytools.d"
  )
  for d in "${compat_dirs[@]}"; do
    if [[ -d "$d" ]]; then
      local found
      found="$(find "$d" -maxdepth 1 -type d \( -name 'GE-Proton*' -o -name 'proton-ge*' \) | sort -V | tail -n 1 || true)"
      if [[ -n "$found" && -x "$found/proton" ]]; then
        echo "$found/proton"
        return 0
      fi
    fi
  done
  return 1
}

open_native_browser() {
  local url="$1"
  local profile_dir="${XDG_CACHE_HOME:-$HOME/.cache}/warband-together/ui-profile"
  mkdir -p "$profile_dir"
  for _ in $(seq 1 30); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      for browser in chromium google-chrome brave brave-browser; do
        if command -v "$browser" >/dev/null 2>&1; then
          "$browser" \
            --app="$url" \
            --user-data-dir="$profile_dir" \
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
        xdg-open "$url" >/dev/null 2>&1 &
      fi
      return 0
    fi
    sleep 0.5
  done
}

watch_steam_launch_requests() {
  local req_file="$1"
  local args_file="$2"
  while true; do
    if [[ -f "$req_file" ]]; then
      if mv -f "$req_file" "$args_file" 2>/dev/null; then
        echo "[steam-wrapper] Triggering steam://rungameid/$APP_ID ..."
        if command -v steam >/dev/null 2>&1; then
          steam "steam://rungameid/$APP_ID" >/dev/null 2>&1 &
        elif command -v xdg-open >/dev/null 2>&1; then
          xdg-open "steam://rungameid/$APP_ID" >/dev/null 2>&1 &
        fi
      fi
    fi
    sleep 0.4
  done
}

DRY_RUN=0
STEAM_MODE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --steam) STEAM_MODE=1; shift ;;
    --) shift; break ;;
    *) break ;;
  esac
done

STEAM_ROOT="$(find_steam_root)" || { echo "FAIL: Steam root not found" >&2; exit 1; }
WARBAND_DIR="$(find_warband_dir "$STEAM_ROOT")" || { echo "FAIL: Warband directory not found" >&2; exit 1; }
PROTON_BIN="$(find_proton "$STEAM_ROOT")" || { echo "FAIL: GE-Proton not found. Set PROTON_BIN=/path/to/proton" >&2; exit 1; }

DEFAULT_COMPAT_DATA="$(cd "$(dirname "$WARBAND_DIR")/../.." && pwd)/compatdata/$APP_ID"
if [[ "$PROTON_BIN" == *"Proton 9"* || "$PROTON_BIN" == *"GE-Proton9"* ]]; then
  DEFAULT_COMPAT_DATA="${DEFAULT_COMPAT_DATA}-proton9"
fi
COMPAT_DATA="${STEAM_COMPAT_DATA_PATH:-$DEFAULT_COMPAT_DATA}"
LAUNCHER_EXE="${COOP_LAUNCHER_EXE:-$WARBAND_DIR/Modules/CoopCampaign/CoopCampaignLauncher.exe}"

echo "Launching Warband-Together via Proton GE"
echo "  STEAM_COMPAT_CLIENT_INSTALL_PATH=$STEAM_ROOT"
echo "  STEAM_COMPAT_DATA_PATH=$COMPAT_DATA"
echo "  PROTON=$PROTON_BIN"
echo "  LAUNCHER=$LAUNCHER_EXE"

if [[ "$DRY_RUN" -eq 1 ]]; then
  exit 0
fi

if [[ ! -f "$LAUNCHER_EXE" ]]; then
  echo "FAIL: Launcher executable not found: $LAUNCHER_EXE" >&2
  exit 1
fi

mkdir -p "$COMPAT_DATA"
export STEAM_COMPAT_CLIENT_INSTALL_PATH="$STEAM_ROOT"
export STEAM_COMPAT_DATA_PATH="$COMPAT_DATA"
export SteamAppId="$APP_ID"
export SteamGameId="$APP_ID"
export COOP_NO_UI_TIMEOUT=1
export COOP_NO_BROWSER=1
export COOP_SKIP_FONT_MERGE=1
export COOP_STORAGE_DIR="$COMPAT_DATA/pfx/drive_c/users/steamuser/Documents/Mount&Blade Warband WSE2/CoopCampaign"

CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/warband-together"
mkdir -p "$CACHE_DIR"
STEAM_REQ_FILE="$CACHE_DIR/steam-launch-request.txt"
STEAM_ARGS_FILE="$CACHE_DIR/steam-launch-args.txt"
WATCHER_PID=""
if [[ "$STEAM_MODE" -eq 1 || "${COOP_LAUNCH_VIA_STEAM:-0}" == "1" ]]; then
  export COOP_LAUNCH_VIA_STEAM=1
  export COOP_STEAM_REQ_FILE="Z:${STEAM_REQ_FILE//\//\\}"
  export COOP_STEAM_ARGS_FILE="$STEAM_ARGS_FILE"
  rm -f "$STEAM_REQ_FILE" "$STEAM_ARGS_FILE"
  echo "  STEAM_LAUNCH=enabled (steam://rungameid/$APP_ID)"
  watch_steam_launch_requests "$STEAM_REQ_FILE" "$STEAM_ARGS_FILE" &
  WATCHER_PID=$!
fi

open_native_browser "$UI_URL" &
BROWSER_PID=$!
trap 'kill "$BROWSER_PID" ${WATCHER_PID:+"$WATCHER_PID"} 2>/dev/null || true' EXIT

exec "$PROTON_BIN" run "$LAUNCHER_EXE" --no-ui-timeout --no-browser "$@"

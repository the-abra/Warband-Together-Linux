#!/usr/bin/env bash
set -euo pipefail

# Warband-Together — Linux / Proton GE installation helper
# Detects Steam (native & Flatpak), Warband (AppID 48700), and GE-Proton builds,
# then validates or copies the CoopCampaign module files into Modules/CoopCampaign.

APP_ID="48700"
MOD_DIR_NAME="CoopCampaign"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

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

find_proton_ge() {
  local steam_root="$1"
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
        echo "$found"
        return 0
      fi
    fi
  done
  return 1
}

DRY_RUN=0
SOURCE_MODULE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --source) SOURCE_MODULE="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: $0 [--dry-run] [--source <compiled_module_dir>]"
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

STEAM_ROOT="$(find_steam_root)" || {
  echo "FAIL: Steam installation not found. Set STEAM_ROOT=/path/to/Steam." >&2
  exit 1
}
WARBAND_DIR="$(find_warband_dir "$STEAM_ROOT")" || {
  echo "FAIL: Mount & Blade: Warband ($APP_ID) directory not found under Steam libraries." >&2
  exit 1
}
PROTON_DIR="$(find_proton_ge "$STEAM_ROOT" || true)"
COMPAT_DATA="$(dirname "$WARBAND_DIR")/../../compatdata/$APP_ID"

echo "Steam root   : $STEAM_ROOT"
echo "Warband dir  : $WARBAND_DIR"
echo "Compat data  : $COMPAT_DATA"
echo "Proton GE    : ${PROTON_DIR:-NOT FOUND (install via ProtonUp-Qt or GitHub)}"

TARGET_MOD="$WARBAND_DIR/Modules/$MOD_DIR_NAME"
echo "Target mod   : $TARGET_MOD"

# Verify required base WSE2 files
for req in mb_warband_wse2_x64.exe steam_api64.dll; do
  if [[ -f "$WARBAND_DIR/$req" ]]; then
    echo "  [OK] $req"
  else
    echo "  [MISSING] $req (install WSE2 1.1.5.8 into Warband directory)"
  fi
done

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "Dry run complete; no files copied."
  exit 0
fi

if [[ -n "$SOURCE_MODULE" ]]; then
  if [[ ! -d "$SOURCE_MODULE" ]]; then
    echo "FAIL: Source module directory not found: $SOURCE_MODULE" >&2
    exit 1
  fi
  mkdir -p "$TARGET_MOD"
  cp -a "$SOURCE_MODULE/." "$TARGET_MOD/"
else
  mkdir -p "$TARGET_MOD"
  cp -a "$REPO_ROOT/module_files/." "$TARGET_MOD/"
  echo "Copied module_files/ into $TARGET_MOD (compiled *.txt files come from release/Workshop package)."
fi

# Copy Native map.txt if missing (user's own legally owned file)
if [[ ! -f "$TARGET_MOD/map.txt" && -f "$WARBAND_DIR/Modules/Native/map.txt" ]]; then
  cp -f "$WARBAND_DIR/Modules/Native/map.txt" "$TARGET_MOD/map.txt"
  echo "Copied local Modules/Native/map.txt -> $TARGET_MOD/map.txt"
fi

echo "OK: Linux Proton GE setup ready. Launch with: $SCRIPT_DIR/launch-proton.sh"

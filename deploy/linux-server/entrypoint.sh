#!/usr/bin/env bash
set -euo pipefail

# Warband-Together Headless Linux Server Entrypoint
# - Downloads official WSE2 release on first boot and verifies SHA-256 against config/version.json
# - Mounts user-provided Native map.txt from /data/native/map.txt
# - Starts Xvfb + Wine WSE2 campaign server + scene server pool + Go headless controller
# - On SIGTERM/SIGINT, writes 'save' to coop_cmd.txt for graceful shutdown

SERVER_ROOT="/opt/warband-together/warband"
MOD_DIR="$SERVER_ROOT/Modules/CoopCampaign"
WSE2_CACHE="/data/wse2-cache"
WSE2_VERSION="${WSE2_VERSION:-1.1.5.8}"
WSE2_URL="${WSE2_URL:-https://github.com/Ruslan-700/WSE2-Releases/releases/download/v${WSE2_VERSION}/WSE2.zip}"
SCENE_SLOTS="${SCENE_SLOTS:-6}"
STORAGE_DIR="${COOP_STORAGE_DIR:-/data/saves}"
DISPLAY_NUM=":99"

log() { echo "[entrypoint] $*"; }

verify_sha256() {
  local file="$1"
  local expected="$2"
  local actual
  actual="$(sha256sum "$file" | awk '{print $1}')"
  if [[ "$actual" != "$expected" ]]; then
    log "FAIL: SHA-256 mismatch for $file (got $actual, expected $expected)"
    return 1
  fi
  log "OK: Verified SHA-256 for $(basename "$file")"
}

# 1. Require user-owned Native map.txt (never bundled in image/repo)
if [[ ! -f /data/native/map.txt ]]; then
  log "FAIL: /data/native/map.txt is missing. Mount your owned Warband Modules/Native/map.txt."
  exit 1
fi

# 2. Download official WSE2 archive on first boot if not cached
mkdir -p "$SERVER_ROOT" "$MOD_DIR" "$WSE2_CACHE" "$STORAGE_DIR"
if [[ ! -f "$SERVER_ROOT/mb_warband_wse2_dedicated_campaign_x64.exe" ]]; then
  archive="$WSE2_CACHE/WSE2-${WSE2_VERSION}.zip"
  if [[ ! -f "$archive" ]]; then
    log "Downloading official WSE2 release from $WSE2_URL ..."
    curl -fL --retry 3 -o "$archive" "$WSE2_URL"
  fi
  log "Extracting WSE2 into $SERVER_ROOT ..."
  unzip -qo "$archive" -d "$SERVER_ROOT"
fi

# 3. Verify WSE2 SHA-256 digests from config/version.json
if command -v sha256sum >/dev/null 2>&1; then
  expected_server="$(sed -n 's/.*"server_sha256": "\([a-f0-9]*\)".*/\1/p' /opt/warband-together/config/version.json | head -n 1)"
  expected_battle="$(sed -n 's/.*"battle_sha256": "\([a-f0-9]*\)".*/\1/p' /opt/warband-together/config/version.json | head -n 1)"
  if [[ -n "$expected_server" && -f "$SERVER_ROOT/mb_warband_wse2_dedicated_campaign_x64.exe" ]]; then
    verify_sha256 "$SERVER_ROOT/mb_warband_wse2_dedicated_campaign_x64.exe" "$expected_server"
  fi
  if [[ -n "$expected_battle" && -f "$SERVER_ROOT/mb_warband_wse2_dedicated_x64.exe" ]]; then
    verify_sha256 "$SERVER_ROOT/mb_warband_wse2_dedicated_x64.exe" "$expected_battle"
  fi
fi

# 4. Sync module assets and map.txt
cp -a /opt/warband-together/module_files/. "$MOD_DIR/"
cp -f /data/native/map.txt "$MOD_DIR/map.txt"
if [[ -d /data/config ]]; then
  cp -an /data/config/. "$MOD_DIR/server/" 2>/dev/null || true
fi

# 5. Initialize Wine prefix on first boot
if [[ ! -f "$WINEPREFIX/.vcrun_ready" ]]; then
  log "Initializing Wine prefix and Visual C++ runtimes..."
  wineboot --init || true
  winetricks -q vcrun2012 vcrun2013 vcrun2019 || log "WARNING: winetricks returned non-zero; verify prefix manually"
  touch "$WINEPREFIX/.vcrun_ready"
fi

# 6. Start Xvfb for headless Wine execution
export DISPLAY="$DISPLAY_NUM"
Xvfb "$DISPLAY_NUM" -screen 0 1024x768x16 >/tmp/xvfb.log 2>&1 &
XVFB_PID=$!

declare -a SERVER_PIDS=()

cleanup() {
  log "Shutting down gracefully (requesting coop_cmd save)..."
  mkdir -p "$STORAGE_DIR"
  printf 'save\n' > "$STORAGE_DIR/coop_cmd.txt.tmp" && mv "$STORAGE_DIR/coop_cmd.txt.tmp" "$STORAGE_DIR/coop_cmd.txt"
  sleep 2
  for pid in "${SERVER_PIDS[@]}"; do
    kill -TERM "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
  kill "$XVFB_PID" 2>/dev/null || true
  log "Shutdown complete."
}
trap cleanup SIGTERM SIGINT

# 7. Launch campaign server + scene server pool
cd "$SERVER_ROOT"
if [[ -f "$SERVER_ROOT/mb_warband_wse2_dedicated_campaign_x64.exe" ]]; then
  wine64 mb_warband_wse2_dedicated_campaign_x64.exe \
    --config-path 'Modules\CoopCampaign\server\server_config.ini' \
    -r 'Modules\CoopCampaign\server\campaign.txt' \
    --module CoopCampaign >/tmp/campaign.log 2>&1 &
  SERVER_PIDS+=($!)
fi

for ((i = 0; i < SCENE_SLOTS; i++)); do
  cfg="Modules\\CoopCampaign\\server\\battle_config_${i}.ini"
  txt="Modules\\CoopCampaign\\server\\battle_${i}.txt"
  if [[ -f "$MOD_DIR/server/battle_${i}.txt" && -f "$SERVER_ROOT/mb_warband_wse2_dedicated_x64.exe" ]]; then
    wine64 mb_warband_wse2_dedicated_x64.exe \
      --config-path "$cfg" \
      -r "$txt" \
      --module CoopCampaign >"/tmp/battle_${i}.log" 2>&1 &
    SERVER_PIDS+=($!)
  fi
done

# 8. Start Go headless controller (Direct UDP opt-in + /healthz + /admin/*)
coop-server --headless \
  --storage-dir "$STORAGE_DIR" \
  --world-id "${COOP_WORLD_ID:-default}" \
  --admin-addr "${COOP_ADMIN_ADDR:-127.0.0.1:7289}" \
  --admin-token "${COOP_ADMIN_TOKEN:-}" \
  --direct-udp-addr "${COOP_DIRECT_UDP_ADDR:-}" \
  --direct-udp-token "${COOP_DIRECT_UDP_TOKEN:-}" \
  --scene-slots "$SCENE_SLOTS" &
CTRL_PID=$!
SERVER_PIDS+=("$CTRL_PID")

wait "$CTRL_PID"

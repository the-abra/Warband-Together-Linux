#!/usr/bin/env bash
set -euo pipefail

# Scheduled backup helper for Warband-Together headless server saves.
# Requests a fresh save via coop_cmd.txt, waits briefly, and archives /data/saves.

SAVES_DIR="${COOP_STORAGE_DIR:-/data/saves}"
BACKUP_DIR="${BACKUP_DIR:-/data/backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"

mkdir -p "$BACKUP_DIR"
if [[ -d "$SAVES_DIR" ]]; then
  printf 'save\n' > "$SAVES_DIR/coop_cmd.txt.tmp" && mv "$SAVES_DIR/coop_cmd.txt.tmp" "$SAVES_DIR/coop_cmd.txt"
  sleep 2
fi

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
archive="$BACKUP_DIR/warband-saves-${stamp}.tar.gz"
tar -czf "$archive" -C "$SAVES_DIR" .
find "$BACKUP_DIR" -name 'warband-saves-*.tar.gz' -type f -mtime +"$KEEP_DAYS" -delete
echo "OK: Backup created -> $archive"

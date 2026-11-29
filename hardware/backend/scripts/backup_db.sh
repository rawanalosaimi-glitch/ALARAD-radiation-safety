#!/usr/bin/env bash
# Phase 4 §9 — backup the ALARAD hardware database.
# Usage: ./scripts/backup_db.sh [output_directory]
# Reads DATABASE_URL from the environment (same variable the app itself
# uses — see app/config.py) so this always backs up whichever database
# the app is actually configured against.
set -euo pipefail

OUT_DIR="${1:-./backups}"
mkdir -p "$OUT_DIR"

if [ -z "${DATABASE_URL:-}" ]; then
  echo "DATABASE_URL is not set — refusing to guess which database to back up." >&2
  exit 1
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${OUT_DIR}/alarad_hardware_${TIMESTAMP}.dump"

# -Fc = custom format: compressed, and restorable selectively with pg_restore.
pg_dump --dbname="$DATABASE_URL" -Fc -f "$OUT_FILE"
echo "Backup written to $OUT_FILE"

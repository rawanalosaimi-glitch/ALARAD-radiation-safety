#!/usr/bin/env bash
# Phase 4 §9 — restore the ALARAD hardware database from a backup made by
# backup_db.sh. DESTRUCTIVE: drops and recreates every table in the target
# database before restoring — never run this against a database you did
# not intend to overwrite.
# Usage: ./scripts/restore_db.sh <dump_file>
set -euo pipefail

DUMP_FILE="${1:?Usage: restore_db.sh <dump_file>}"

if [ -z "${DATABASE_URL:-}" ]; then
  echo "DATABASE_URL is not set — refusing to guess which database to restore into." >&2
  exit 1
fi

echo "About to DROP and restore all tables in the database at:"
echo "  $DATABASE_URL"
read -r -p "Type 'yes' to continue: " CONFIRM
if [ "$CONFIRM" != "yes" ]; then
  echo "Aborted."
  exit 1
fi

pg_restore --dbname="$DATABASE_URL" --clean --if-exists "$DUMP_FILE"
echo "Restore complete from $DUMP_FILE"

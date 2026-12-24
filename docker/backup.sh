#!/usr/bin/env bash
# Saves the database to a file, restores it into a second database and compares the row counts.
# A backup that was never restored is only a hope.   Usage: docker/backup.sh [folder]
set -euo pipefail

CONTAINER="${POSTGRES_CONTAINER:-$(docker compose ps -q postgres)}"
FOLDER="${1:-backups}"
FILE="$FOLDER/inbox-$(date +%Y%m%d-%H%M%S).dump"
CHECK_DB="inbox_restore_check"

run() { docker exec -i "$CONTAINER" "$@"; }
count() {
  run psql -U inbox -d "$1" -At -c "SELECT (SELECT count(*) FROM messages), (SELECT count(*) FROM orders), (SELECT count(*) FROM users)"
}

mkdir -p "$FOLDER"
run pg_dump -U inbox -d inbox --format=custom > "$FILE"
chmod 600 "$FILE" # it holds customer data

run dropdb -U inbox --if-exists "$CHECK_DB"
run createdb -U inbox "$CHECK_DB"
trap 'run dropdb -U inbox --if-exists "$CHECK_DB"' EXIT
run pg_restore -U inbox -d "$CHECK_DB" --exit-on-error < "$FILE"

# New rows can arrive while the backup runs, so the restored count may be a little lower.
echo "messages|orders|users   now: $(count inbox)   restored: $(count "$CHECK_DB")"
echo "Saved $FILE"

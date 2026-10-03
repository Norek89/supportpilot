#!/usr/bin/env bash
# Daily backup of the database and the (encrypted) uploads.
#
# Usage (from the repository root, e.g. via cron at 02:30):
#   infra/scripts/backup.sh /var/backups/supportpilot
#
# Creates db-<timestamp>.dump (pg_dump custom format) and uploads-<timestamp>.tar.gz and removes
# backups older than BACKUP_KEEP_DAYS (default 14). The backups contain personal data: keep the
# directory readable for root only and copy it off-site only encrypted (see docs/Betrieb.md).
# STORAGE_MASTER_KEY is NOT part of the backup - store it separately.
set -euo pipefail

DEST="${1:?Bitte Zielverzeichnis angeben, z. B. /var/backups/supportpilot}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
COMPOSE=(docker compose -f infra/docker-compose.yml -f infra/docker-compose.prod.yml --env-file .env)
PROJECT="supportpilot"

umask 077
mkdir -p "$DEST"

echo "Sichere Datenbank …"
# shellcheck disable=SC2016 # the variables are expanded inside the container
"${COMPOSE[@]}" exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' \
  > "$DEST/db-$STAMP.dump.partial"
mv "$DEST/db-$STAMP.dump.partial" "$DEST/db-$STAMP.dump"

echo "Sichere Dateien (verschlüsselt gespeichert) …"
docker run --rm -v "${PROJECT}_uploads:/data:ro" alpine:3 tar czf - -C /data . \
  > "$DEST/uploads-$STAMP.tar.gz.partial"
mv "$DEST/uploads-$STAMP.tar.gz.partial" "$DEST/uploads-$STAMP.tar.gz"

echo "Entferne Sicherungen älter als $KEEP_DAYS Tage …"
find "$DEST" -maxdepth 1 -type f \( -name 'db-*.dump' -o -name 'uploads-*.tar.gz' \) \
  -mtime +"$KEEP_DAYS" -delete

echo "Fertig: $DEST/db-$STAMP.dump, $DEST/uploads-$STAMP.tar.gz"

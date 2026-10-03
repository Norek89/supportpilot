#!/usr/bin/env bash
# Restores a backup created by backup.sh. REPLACES the current database and uploads.
#
# Usage (from the repository root):
#   infra/scripts/restore.sh /var/backups/supportpilot/db-<ts>.dump /var/backups/supportpilot/uploads-<ts>.tar.gz
#
# The STORAGE_MASTER_KEY in .env must be the one that was in use when the backup was taken.
set -euo pipefail

DB_DUMP="${1:?Bitte die Datenbanksicherung (db-*.dump) angeben}"
UPLOADS="${2:?Bitte die Dateisicherung (uploads-*.tar.gz) angeben}"
COMPOSE=(docker compose -f infra/docker-compose.yml -f infra/docker-compose.prod.yml --env-file .env)
PROJECT="supportpilot"

[[ -f "$DB_DUMP" && -f "$UPLOADS" ]] || { echo "Sicherungsdatei nicht gefunden." >&2; exit 1; }

read -r -p "Aktuelle Daten werden ÜBERSCHRIEBEN. Fortfahren? (ja/nein) " answer
[[ "$answer" == "ja" ]] || { echo "Abgebrochen."; exit 1; }

echo "Stoppe Anwendung …"
"${COMPOSE[@]}" stop caddy frontend backend worker scheduler

echo "Stelle Datenbank wieder her …"
# shellcheck disable=SC2016 # the variables are expanded inside the container
"${COMPOSE[@]}" exec -T postgres sh -c \
  'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --role="$POSTGRES_USER" --exit-on-error' \
  < "$DB_DUMP"

echo "Stelle Dateien wieder her …"
docker run --rm -i -v "${PROJECT}_uploads:/data" alpine:3 \
  sh -c 'find /data -mindepth 1 -delete && tar xzf - -C /data' < "$UPLOADS"

echo "Starte Anwendung (Migrationen laufen automatisch) …"
"${COMPOSE[@]}" up -d

echo "Wiederherstellung abgeschlossen. Bitte Anmeldung und eine Testfrage prüfen."

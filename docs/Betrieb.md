# Betrieb

Hinweise für Installation, Konfiguration, Updates und Wartung. Wird bis Phase 7 zu einem
vollständigen Betriebshandbuch (Produktivbetrieb auf Hetzner, Backups, Monitoring) ausgebaut.

> Stand: Version 0.1.0 – lokale Umgebung

## 1. Komponenten

| Dienst | Aufgabe |
|---|---|
| `caddy` | Einstiegspunkt, leitet `/api/*` an das Backend und alles andere an das Frontend |
| `frontend` | Next.js-Oberfläche |
| `backend` | FastAPI-Anwendung (API) |
| `worker` | Celery-Worker für Hintergrundaufgaben (E-Mail-Versand) |
| `migrate` | führt beim Start einmalig die Datenbankmigrationen aus |
| `postgres` | PostgreSQL 16 mit pgvector |
| `redis` | Warteschlange und Rate-Limits (keine dauerhafte Speicherung) |
| `mailpit` | nur Entwicklung: fängt alle ausgehenden E-Mails ab |

## 2. Konfiguration

Alle Einstellungen erfolgen über Umgebungsvariablen in `.env` (Vorlage: `.env.example`).
Wichtig für den Produktivbetrieb:

- `APP_ENV=production` – die Anwendung verweigert dann den Start mit unsicheren Werten
  (z. B. `COOKIE_SECURE=false`, Beispiel-Geheimnis, `FRONTEND_URL` ohne HTTPS).
- `JWT_SECRET` – mindestens 32 zufällige Zeichen, geheim halten.
- Datenbank-Passwörter für die drei Rollen unterschiedlich und zufällig wählen.
- SMTP-Zugangsdaten eines EU-E-Mail-Dienstes.

## 3. Starten

```bash
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
docker compose -f infra/docker-compose.yml --env-file .env ps
```

Die Datenbankrollen werden beim **ersten** Start des Postgres-Containers angelegt
(`infra/postgres/init/10-roles.sh`). Migrationen laufen bei jedem Start automatisch.

## 4. Superadmin anlegen

```bash
docker compose -f infra/docker-compose.yml --env-file .env exec backend \
  python -m app.cli create-superadmin --email admin@example.de --name "Vorname Nachname"
```

Das Passwort wird interaktiv abgefragt.

## 5. Updates

```bash
git pull
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
```

## 6. Zustand prüfen

- `GET /healthz` (Backend intern): Prozess läuft.
- `GET /readyz` (Backend intern): Datenbank erreichbar.
- Logs: `docker compose … logs -f backend worker` (JSON-Format im Produktivbetrieb).

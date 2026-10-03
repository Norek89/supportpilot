# Betrieb

Hinweise für Installation, Konfiguration, Updates und Wartung. Wird bis Phase 7 zu einem
vollständigen Betriebshandbuch (Produktivbetrieb auf Hetzner, Backups, Monitoring) ausgebaut.

> Stand: Version 0.5.0 – lokale Umgebung

## 1. Komponenten

| Dienst | Aufgabe |
|---|---|
| `caddy` | Einstiegspunkt, leitet `/api/*` an das Backend und alles andere an das Frontend |
| `frontend` | Next.js-Oberfläche; liefert auch das Chat-Widget unter `/widget/v1.js` aus |
| `backend` | FastAPI-Anwendung (API) |
| `worker` | Celery-Worker für Hintergrundaufgaben (E-Mail-Versand, Dokumentverarbeitung) |
| `migrate` | führt beim Start einmalig die Datenbankmigrationen aus |
| `postgres` | PostgreSQL 16 mit pgvector |
| `redis` | Warteschlange, Rate-Limits und Live-Nachrichten (Widget und Posteingang; keine dauerhafte Speicherung) |
| `mailpit` | nur Entwicklung: fängt alle ausgehenden E-Mails ab |
| `embeddings` | Embedding-Modell BAAI/bge-m3 (text-embeddings-inference, CPU) – Profil `full` |
| `clamav` | Virenscanner für Uploads – Profil `full` |

Die Dienste `embeddings` und `clamav` gehören zum Compose-Profil **`full`**
(`COMPOSE_PROFILES=full` in `.env`). Beim ersten Start lädt `embeddings` das Modell (ca. 2 GB)
und `clamav` die Virensignaturen – das dauert einige Minuten. Ressourcenbedarf: mindestens
8 GB RAM für den gesamten Stack.

## 2. Konfiguration

Alle Einstellungen erfolgen über Umgebungsvariablen in `.env` (Vorlage: `.env.example`).
Wichtig für den Produktivbetrieb:

- `APP_ENV=production` – die Anwendung verweigert dann den Start mit unsicheren Werten
  (z. B. `COOKIE_SECURE=false`, Beispiel-Geheimnis, `FRONTEND_URL` ohne HTTPS).
- `JWT_SECRET` – mindestens 32 zufällige Zeichen, geheim halten.
- Datenbank-Passwörter für die drei Rollen unterschiedlich und zufällig wählen.
- SMTP-Zugangsdaten eines EU-E-Mail-Dienstes.
- `STORAGE_MASTER_KEY` – 32 zufällige Bytes (base64). **Unbedingt sicher und getrennt von den
  Daten sichern:** Ohne diesen Schlüssel sind alle hochgeladenen Dateien unwiederbringlich
  verloren. Erzeugen:
  `python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`
- `ANTHROPIC_API_KEY` – Schlüssel aus https://platform.claude.com (Kostenlimit einrichten!).
- `CLAMAV_ENABLED=true`, `EMBEDDING_PROVIDER=http`, `LLM_PROVIDER=anthropic` – die Anwendung
  startet in Produktion nicht mit Test-Ersatzdiensten.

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

### Plattform-Administration

Der Superadmin meldet sich unter `/platform/login` an (eigene Anmeldung, getrennt von den
Unternehmenskonten). Die Plattform-Übersicht zeigt:

- Kennzahlen der Plattform: aktive Unternehmen, Gespräche, KI-Antworten und Tokens der letzten
  30 Tage sowie den Speicherbedarf;
- die Unternehmensliste mit Suche und Statusfilter und der Nutzung je Unternehmen. Aus den Tokens
  lassen sich die KI-Kosten abschätzen.

Ein Klick auf ein Unternehmen öffnet die Details: Administratoren als Ansprechpartner und den
Verlauf der Plattform-Aktionen.

**Unternehmen sperren** (z. B. bei Missbrauch oder Zahlungsverzug):

- alle Nutzer werden sofort abgemeldet, eine Anmeldung ist nicht mehr möglich;
- der Website-Chat ist nicht mehr erreichbar;
- es werden **keine Daten gelöscht**; die Sperre lässt sich mit „Sperre aufheben“ jederzeit rückgängig machen;
- jede Sperrung und Freischaltung wird im Plattform-Audit-Log protokolliert.

Aus Datenschutzgründen sieht der Superadmin keine Gesprächsinhalte, Dokumente oder Daten von
Endkunden.

## 5. Daten und Sicherung (Überblick)

| Volume | Inhalt | Sicherung |
|---|---|---|
| `postgres-data` | Datenbank | täglich (Details folgen in Phase 7) |
| `uploads` | verschlüsselte Dateien | täglich, zusammen mit der Datenbank |
| `embedding-models`, `clamav-db` | Modell / Signaturen | nicht nötig (werden neu geladen) |

## 6. Updates

```bash
git pull
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
```

## 7. Zustand prüfen

- `GET /healthz` (Backend intern): Prozess läuft.
- `GET /readyz` (Backend intern): Datenbank erreichbar.
- Logs: `docker compose … logs -f backend worker` (JSON-Format im Produktivbetrieb).

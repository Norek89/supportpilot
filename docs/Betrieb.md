# Betrieb

Betriebshandbuch für Installation, Konfiguration, Produktivbetrieb (Hetzner), Datensicherung,
Wartung, Updates und Überwachung.

> Stand: Version 1.0.0

## 1. Komponenten

| Dienst | Aufgabe |
|---|---|
| `caddy` | Einstiegspunkt, im Produktivbetrieb mit automatischem HTTPS (Let's Encrypt); leitet `/api/*` an das Backend und alles andere an das Frontend |
| `frontend` | Next.js-Oberfläche; liefert auch das Chat-Widget unter `/widget/v1.js` aus |
| `backend` | FastAPI-Anwendung (API) |
| `worker` | Celery-Worker für Hintergrundaufgaben (E-Mail-Versand, Dokumentverarbeitung, Wartung) |
| `scheduler` | Celery Beat: stößt die tägliche Wartung an (genau eine Instanz) |
| `migrate` | führt beim Start einmalig die Datenbankmigrationen aus |
| `postgres` | PostgreSQL 16 mit pgvector |
| `redis` | Warteschlange, Rate-Limits und Live-Nachrichten (keine dauerhafte Speicherung) |
| `mailpit` | nur Entwicklung: fängt alle ausgehenden E-Mails ab |
| `embeddings` | Embedding-Modell BAAI/bge-m3 (text-embeddings-inference, CPU) – Profil `full` |
| `clamav` | Virenscanner für Uploads – Profil `full` |

Die Dienste `embeddings` und `clamav` gehören zum Compose-Profil **`full`**
(`COMPOSE_PROFILES=full` in `.env`). Beim ersten Start lädt `embeddings` das Modell (ca. 2 GB)
und `clamav` die Virensignaturen – das dauert einige Minuten.

## 2. Konfiguration

Alle Einstellungen erfolgen über Umgebungsvariablen in `.env` (Vorlage: `.env.example`).
Die Datei enthält Geheimnisse: Rechte `600`, niemals ins Git-Repository.

| Variable | Hinweis |
|---|---|
| `APP_ENV=production` | Die Anwendung verweigert dann den Start mit unsicheren Werten (z. B. `COOKIE_SECURE=false`, Beispiel-Geheimnis, `FRONTEND_URL` ohne HTTPS, Test-Ersatzdienste). |
| `DOMAIN`, `ACME_EMAIL` | Öffentliche Adresse (z. B. `support.ihre-firma.de`) und Kontakt für Let's Encrypt. |
| `FRONTEND_URL` | `https://<DOMAIN>` |
| `JWT_SECRET` | mindestens 32 zufällige Zeichen: `openssl rand -hex 32` |
| `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`, `PLATFORM_DB_PASSWORD` | drei unterschiedliche, zufällige Passwörter (auch in den `DATABASE_*_URL` eintragen) |
| `STORAGE_MASTER_KEY` | 32 zufällige Bytes (base64): `openssl rand -base64 32`. **Getrennt von den Daten sichern** (z. B. Passwort-Manager): Ohne diesen Schlüssel sind alle Dateien unwiederbringlich verloren. |
| `ANTHROPIC_API_KEY` | Schlüssel aus https://platform.claude.com – Kostenlimit einrichten |
| `SMTP_*`, `MAIL_FROM` | Zugang eines EU-E-Mail-Dienstes |
| `SUPPORT_EMAIL` | Kontakt des Betreibers; wird z. B. in der E-Mail zur geplanten Löschung genannt |
| `BILLING_PROVIDER`, `STRIPE_*`, `BILLING_TRIAL_DAYS`, `BILLING_GRACE_DAYS` | Abrechnung, siehe Abschnitt 5a (`none` = ohne Abrechnung) |
| `CLAMAV_ENABLED=true`, `EMBEDDING_PROVIDER=http`, `LLM_PROVIDER=anthropic` | in Produktion Pflicht |

## 3. Lokale Umgebung

```bash
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
```

App: http://localhost:8080 · Mailpit: http://localhost:8025. Die Datenbankrollen werden beim
**ersten** Start des Postgres-Containers angelegt (`infra/postgres/init/10-roles.sh`).

## 4. Produktivbetrieb auf Hetzner

### Server

- Hetzner Cloud, Standort Deutschland (Falkenstein oder Nürnberg).
- Empfehlung: **4 vCPU, 16 GB RAM**, 160 GB SSD (z. B. CPX41 oder CCX23); das
  Embedding-Modell läuft auf der CPU und benötigt den größten Teil des Speichers.
- Betriebssystem: Ubuntu 24.04 LTS, Anmeldung nur per SSH-Schlüssel.
- Hetzner-Firewall: eingehend nur **22** (SSH, möglichst nur von Ihrer IP), **80** und **443**.

### Einrichtung

```bash
# als root auf dem neuen Server
apt update && apt -y upgrade && apt -y install unattended-upgrades git
curl -fsSL https://get.docker.com | sh
adduser --disabled-password supportpilot && usermod -aG docker supportpilot

su - supportpilot
git clone git@github.com:<Organisation>/supportpilot.git && cd supportpilot
cp .env.example .env && chmod 600 .env   # Werte gemäß Abschnitt 2 setzen
```

DNS: A- (und AAAA-)Eintrag für `DOMAIN` auf die Server-IP setzen. Danach starten:

```bash
docker compose -f infra/docker-compose.yml -f infra/docker-compose.prod.yml --env-file .env up -d --build
```

`docker-compose.prod.yml` aktiviert automatisches HTTPS (`infra/Caddyfile.production`, HSTS),
Neustart nach Fehlern oder Reboot, schließt den Datenbank-Port und deaktiviert Mailpit.

Tipp: Ein Alias spart Tipparbeit:

```bash
alias sp='docker compose -f infra/docker-compose.yml -f infra/docker-compose.prod.yml --env-file .env'
```

### Superadmin anlegen

```bash
sp exec backend python -m app.cli create-superadmin --email admin@ihre-firma.de --name "Vorname Nachname"
```

Das Passwort wird interaktiv abgefragt.

## 5. Plattform-Administration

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
- es werden keine Daten gelöscht, die Sperre lässt sich jederzeit aufheben;
- jede Aktion wird im Plattform-Audit-Log protokolliert.

**Löschung planen** (z. B. auf schriftlichen Wunsch des Kunden):

- Das Unternehmen wird gesperrt, die Administratoren erhalten eine E-Mail mit dem
  Löschdatum.
- Nach **30 Tagen** löscht die tägliche Wartung alle Daten endgültig.
- Bis dahin kann die Löschung mit „Löschung abbrechen und entsperren“ rückgängig gemacht werden.
- Kunden können die Löschung auch selbst beantragen (Seite „Unternehmen“). Abbrechen kann sie
  dann nur der Superadmin; der Kunde wendet sich dazu an `SUPPORT_EMAIL`.

Aus Datenschutzgründen sieht der Superadmin keine Gesprächsinhalte, Dokumente oder Daten von
Endkunden.

## 5a. Abrechnung mit Stripe einrichten

Ohne Abrechnung (`BILLING_PROVIDER=none`) sind alle Unternehmen unbegrenzt nutzbar, z. B. wenn
Sie SupportPilot nur für Ihr eigenes Unternehmen betreiben. Für den Verkauf:

1. **Stripe-Konto** anlegen (https://dashboard.stripe.com). Zuerst im **Testmodus** arbeiten.
2. **Produkt und Preise:** Unter *Produktkatalog* ein Produkt „SupportPilot“ mit drei
   **monatlich wiederkehrenden** Preisen (Starter, Business, Pro) anlegen und die Preis-IDs
   (`price_…`) in `.env` eintragen: `STRIPE_PRICE_STARTER`, `STRIPE_PRICE_BUSINESS`,
   `STRIPE_PRICE_PRO`. Die Anzeigepreise und Grenzen der Tarife stehen in
   `backend/app/modules/billing/plans.py` (ADR 0015). Bei Preisänderungen beides anpassen.
3. **API-Schlüssel:** *Entwickler → API-Schlüssel*. Den geheimen Schlüssel als
   `STRIPE_SECRET_KEY` eintragen, idealerweise einen eingeschränkten Schlüssel mit Schreibrechten
   für Customers, Checkout Sessions und Billing Portal.
4. **Webhook:** *Entwickler → Webhooks → Endpunkt hinzufügen*:
   - URL: `https://<DOMAIN>/api/v1/billing/webhook`
   - Ereignisse: `checkout.session.completed`, `customer.subscription.created`,
     `customer.subscription.updated`, `customer.subscription.deleted`
   - Das Signaturgeheimnis (`whsec_…`) als `STRIPE_WEBHOOK_SECRET` eintragen.
5. **Kundenportal:** *Einstellungen → Billing → Kundenportal*: Rechnungen, Zahlungsmethode,
   Tarifwechsel (die drei Preise freigeben) und Kündigung zum Periodenende aktivieren.
6. **Rechnungen und Steuern:** Firmendaten, Rechnungs-Branding und Umsatzsteuer einrichten
   (optional Stripe Tax). Zahlungsmethoden z. B. Karte und SEPA-Lastschrift aktivieren.
   Unter *Einstellungen → Billing → Abonnements* die automatischen Wiederholungsversuche und
   E-Mails bei fehlgeschlagenen Zahlungen aktivieren.
7. `BILLING_PROVIDER=stripe` setzen und neu starten (`sp up -d`). Die Anwendung verweigert den
   Start, wenn ein Schlüssel oder Preis fehlt.
8. Test: Mit einem Testunternehmen einen Tarif buchen (Testkarte `4242 4242 4242 4242`) und
   prüfen, ob die Abrechnungsseite „Aktiv“ zeigt. Danach auf die Live-Schlüssel wechseln.

Verlauf: Neue Unternehmen erhalten automatisch eine **14-tägige Testphase**
(`BILLING_TRIAL_DAYS`). Bei fehlgeschlagener Zahlung läuft der Dienst `BILLING_GRACE_DAYS`
(7 Tage) weiter. Die Plattform-Übersicht zeigt Tarif und Status je Unternehmen sowie den
geschätzten monatlichen Umsatz (MRR).

## 6. Tägliche Wartung

Der Dienst `scheduler` stößt täglich um **03:15 UTC** die Wartung an. Sie läuft im `worker`:

1. Gespräche löschen, deren letzte Nachricht älter ist als die Aufbewahrungsfrist des
   jeweiligen Unternehmens (mit Nachrichten, Tickets, Notizen und Wissenslücken);
2. abgelaufene Anmelde- und Einmal-Tokens entfernen;
3. Unternehmen endgültig löschen, deren 30-tägige Karenzzeit abgelaufen ist (Datenbank und
   Dateien).

Manuell ausführen (z. B. zum Test):

```bash
sp exec backend python -m app.cli run-maintenance
```

Das Ergebnis steht im Log des Workers (`maintenance_finished` mit Anzahlen, ohne
personenbezogene Daten).

## 7. Datensicherung und Wiederherstellung

| Volume | Inhalt | Sicherung |
|---|---|---|
| `postgres-data` | Datenbank | täglich (`backup.sh`) |
| `uploads` | verschlüsselte Dateien | täglich (`backup.sh`) |
| `caddy-data` | TLS-Zertifikate | nicht nötig (werden neu ausgestellt) |
| `embedding-models`, `clamav-db` | Modell, Signaturen | nicht nötig (werden neu geladen) |

**Tägliche Sicherung per Cron** (Benutzer `supportpilot`, `crontab -e`):

```cron
30 2 * * * cd /home/supportpilot/supportpilot && infra/scripts/backup.sh /home/supportpilot/backups >> /home/supportpilot/backup.log 2>&1
```

Das Skript erstellt `db-<Zeit>.dump` und `uploads-<Zeit>.tar.gz` und löscht Sicherungen, die
älter als 14 Tage sind (`BACKUP_KEEP_DAYS`).

**Außer Haus sichern:** Sicherungen auf dem selben Server schützen nicht vor dessen Ausfall.
Kopieren Sie das Verzeichnis zusätzlich **verschlüsselt** an einen zweiten Ort, z. B. mit
`restic` in eine Hetzner Storage Box:

```bash
restic -r sftp:u123456@u123456.your-storagebox.de:/supportpilot backup /home/supportpilot/backups
```

Der `STORAGE_MASTER_KEY` gehört **nicht** in diese Sicherung, sondern getrennt davon
(z. B. Passwort-Manager mit zwei berechtigten Personen).

**Wiederherstellung** (überschreibt die aktuellen Daten, fragt nach Bestätigung):

```bash
infra/scripts/restore.sh ~/backups/db-<Zeit>.dump ~/backups/uploads-<Zeit>.tar.gz
```

Testen Sie die Wiederherstellung **vierteljährlich** auf einem separaten Server: Anmelden,
Dokument öffnen, Testfrage im Widget stellen.

## 8. Updates

```bash
infra/scripts/backup.sh ~/backups   # vorher sichern
git pull
sp up -d --build                     # Migrationen laufen automatisch
sp ps                                # alle Dienste "running"/"healthy"?
```

- Versionen und Änderungen: `CHANGELOG.md`, GitHub-Releases.
- Rückkehr zur vorherigen Version: `git checkout v<alte Version>` und erneut `sp up -d --build`.
  Hat das Update die Datenbank migriert, vorher die Sicherung zurückspielen.
- Betriebssystem-Sicherheitsupdates installiert `unattended-upgrades` automatisch.

## 9. Überwachung

- **Erreichbarkeit:** externe Prüfung (z. B. Uptime-Dienst) auf `https://<DOMAIN>/login` und
  `https://<DOMAIN>/api/v1/auth/csrf` (beide müssen HTTP 200 liefern).
- **Container:** `sp ps` – alle Dienste laufen; `backend` intern mit `GET /healthz`
  (Prozess) und `GET /readyz` (Datenbank erreichbar).
- **Logs:** `sp logs -f backend worker scheduler` (JSON-Format, ohne personenbezogene Daten).
  Wichtige Ereignisse: `unhandled_error`, `readiness_check_failed`, `maintenance_finished`,
  `company_purged`.
- **Ressourcen:** Speicherplatz (`df -h`) und Arbeitsspeicher (`free -h`) regelmäßig prüfen;
  Warnung ab 80 % Belegung.
- **KI-Kosten:** Tokens je Unternehmen in der Plattform-Übersicht; Kostenlimit beim KI-Anbieter.

## 10. Sicherheit im Betrieb

- SSH nur mit Schlüssel, kein Passwort-Login, Root-Login deaktivieren.
- `.env` mit Rechten `600`; Geheimnisse bei Verdacht sofort wechseln:
  - `JWT_SECRET` wechseln → alle Sitzungen enden;
  - DB-Passwörter in Postgres und `.env` gleichzeitig ändern;
  - `STORAGE_MASTER_KEY` **nicht** einfach wechseln (Dateien wären nicht mehr lesbar).
- Abhängigkeiten werden in jedem CI-Lauf auf bekannte Schwachstellen geprüft; Sicherheitsupdates
  zeitnah einspielen (Abschnitt 8).
- Sicherheitslücken melden: siehe `SECURITY.md`.

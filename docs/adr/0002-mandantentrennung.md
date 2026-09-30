# ADR 0002: Mandantentrennung mit Row-Level Security und getrennten DB-Rollen

- **Status:** Angenommen (2026-09-30); RLS-Richtlinien folgen in Phase 2

## Kontext

Alle Unternehmen teilen sich eine Datenbank. Ein einziger fehlender Filter im Code dürfte nie
dazu führen, dass Unternehmen A Daten von Unternehmen B sieht – auch nicht bei der
Vektorsuche.

## Entscheidung

1. Jede mandantenbezogene Tabelle hat `company_id NOT NULL` mit `ON DELETE CASCADE`.
2. Drei Datenbankrollen:
   - `supportpilot_owner` – Eigentümer der Tabellen, nur für Migrationen.
   - `app_user` – Laufzeit der Anwendung, **ohne** `BYPASSRLS`, minimale Rechte
     (z. B. Audit-Log nur `SELECT`/`INSERT`, kein Zugriff auf Plattform-Tabellen).
   - `app_platform` – ausschließlich für den Superadmin-Bereich, mit `BYPASSRLS`.
3. Jede Transaktion der Anwendung setzt `app.company_id` transaktionslokal
   (`set_config(..., true)`), sodass gepoolte Verbindungen den Kontext nie weitergeben.
4. PostgreSQL-Row-Level-Security-Richtlinien (`ENABLE` + `FORCE`) prüfen
   `company_id = current_setting('app.company_id')::uuid` für Lesen **und** Schreiben.
5. Zusätzlich filtert der Anwendungscode immer explizit nach `company_id` (Defense in Depth).
6. Die Vektorsuche filtert im selben SQL-Statement nach `company_id`, bevor Ergebnisse
   verwendet werden.

## Konsequenzen

- Selbst fehlerhafter Anwendungscode kann keine fremden Zeilen lesen oder schreiben.
- Der Login muss vor Kenntnis des Mandanten suchen dürfen: dafür wird in Phase 2 eine eng
  begrenzte `SECURITY DEFINER`-Funktion eingeführt.
- Automatisierte Tests weisen die Trennung für alle Datenarten nach (Pflicht bei jeder neuen
  Tabelle).

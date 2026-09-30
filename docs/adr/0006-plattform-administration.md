# ADR 0006: Getrennte Plattform-Administration

- **Status:** Angenommen (2026-09-30); Login in Phase 1, Funktionen in Phase 6

## Kontext

Der Plattformbetreiber (Superadmin) muss Unternehmen auflisten, Nutzung sehen und Mandanten
sperren können. Er gehört zu keinem Unternehmen.

## Entscheidung

- Superadmins liegen in einer eigenen Tabelle `platform_admins` (nicht in `users`). So bleibt die
  Regel „jede Mandantentabelle hat `company_id NOT NULL`“ ausnahmslos gültig.
- Eigene Anmeldung (`/api/v1/platform/auth/*`), eigene Cookies, Token-Scope `platform`,
  kürzere Sitzungsdauer (1 Tag).
- Datenbankzugriff ausschließlich über die Rolle `app_platform`. Die normale Laufzeitrolle
  `app_user` hat keinerlei Rechte auf Plattform-Tabellen.
- Superadmins werden nur per Kommandozeile angelegt (`python -m app.cli create-superadmin`).
- Alle Plattform-Aktionen werden in `platform_audit_logs` protokolliert.

## Konsequenzen

- Ein Mandanten-Token kann niemals Plattformfunktionen aufrufen und umgekehrt (getestet).
- Es gibt keine Selbstregistrierung für Superadmins.

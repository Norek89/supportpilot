# ADR 0002: Mandantentrennung mit Row-Level Security und getrennten DB-Rollen

- **Status:** Angenommen (2026-09-30); vollständig umgesetzt in Phase 2 (v0.2.0)

## Kontext

Alle Unternehmen teilen sich eine Datenbank. Ein einziger fehlender Filter im Code dürfte nie
dazu führen, dass Unternehmen A Daten von Unternehmen B sieht – auch nicht bei der
Vektorsuche.

## Entscheidung

1. Jede mandantenbezogene Tabelle hat `company_id NOT NULL` mit `ON DELETE CASCADE`.
2. Datenbankrollen:
   - `supportpilot_owner` – Eigentümer der Tabellen, nur für Migrationen.
   - `app_user` – Laufzeit der Anwendung, **ohne** `BYPASSRLS`, minimale Rechte
     (z. B. Audit-Log nur `SELECT`/`INSERT`, kein Zugriff auf Plattform-Tabellen).
   - `app_platform` – ausschließlich für den Superadmin-Bereich, mit `BYPASSRLS`.
   - `app_auth_lookup` – ohne Login; Eigentümer der Nachschlagefunktionen (siehe 6.).
3. Jede Transaktion der Anwendung setzt `app.company_id` transaktionslokal
   (`set_config(..., true)`). Die Sitzung setzt den Wert zu Beginn **jeder** Transaktion neu,
   gepoolte Verbindungen können ihn daher nie weitergeben.
4. Row-Level Security ist auf allen Mandantentabellen und auf `companies` aktiviert **und
   erzwungen** (`ENABLE` + `FORCE`). Eine Richtlinie pro Tabelle prüft
   `company_id = app_current_company_id()` für Lesen (`USING`) **und** Schreiben
   (`WITH CHECK`). Ohne gesetzten Mandanten ist nichts sichtbar (Default Deny).
5. Zusätzlich filtert der Anwendungscode immer explizit nach `company_id` (Defense in Depth).
6. **Nachschlagen vor dem Login.** Einige Abfragen müssen erfolgen, bevor der Mandant bekannt
   ist (Login per E-Mail, Einmal-Token, Refresh-Token, Eindeutigkeit des Kurznamens). Dafür gibt
   es vier `SECURITY DEFINER`-Funktionen:
   `auth_company_for_email`, `auth_company_for_user_token`, `auth_company_for_refresh_token`,
   `company_slug_exists`. Sie
   - gehören der Rolle `app_auth_lookup` (kein Login, nur spaltenweises `SELECT` auf die
     jeweiligen Schlüsselspalten),
   - liefern **nur** eine Unternehmens-ID bzw. einen Wahrheitswert, nie Datenzeilen,
   - haben einen festen `search_path` und sind nur für `app_user` ausführbar.
   Die Anwendung setzt danach den Mandanten und liest die eigentlichen Daten normal unter RLS.
7. Die Vektorsuche (Phase 3) filtert im selben SQL-Statement nach `company_id`, bevor
   Ergebnisse verwendet werden; RLS gilt dort zusätzlich.

## Nachweis

Automatisierte Tests in `backend/tests/isolation/` prüfen mit der Laufzeitrolle und reinem SQL
(ohne Anwendungslogik):

- ohne Mandantenkontext ist keine Zeile sichtbar;
- jeder Mandant sieht ausschließlich eigene Zeilen – in jeder Tabelle;
- Einfügen, Ändern, Löschen und „Verschieben“ fremder Zeilen schlägt fehl bzw. wirkt nicht;
- der Mandantenkontext endet mit der Transaktion;
- die Anwendung isoliert auch dann, wenn im Code der Filter vergessen wird;
- **Katalogprüfungen:** jede Tabelle mit `company_id` hat RLS (aktiv + erzwungen) mit Lese- und
  Schreibrichtlinie, `company_id` ist Pflicht, jede neue Tabelle muss explizit als Mandanten-
  oder Plattformtabelle eingeordnet werden, Rollen und Funktionen sind minimal berechtigt.

Gegenprobe: Mit abgeschalteter RLS schlagen 19 dieser Tests fehl.

## Konsequenzen

- Selbst fehlerhafter Anwendungscode kann keine fremden Zeilen lesen oder schreiben.
- Jede neue Mandantentabelle braucht in ihrer Migration RLS und eine Richtlinie; die
  Katalogtests erzwingen das.
- Migrationen müssen mit einer Rolle laufen, die Rollen mit `BYPASSRLS` anlegen darf
  (Superuser des Datenbank-Containers).
- Die globale Eindeutigkeit von E-Mail-Adressen (ADR 0009) bleibt bestehen: Eine Einladung mit
  einer bereits vergebenen Adresse wird abgelehnt, ohne Daten des anderen Unternehmens zu zeigen.

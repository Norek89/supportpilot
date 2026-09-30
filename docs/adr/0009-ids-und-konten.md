# ADR 0009: UUIDs, E-Mail-Normalisierung, ein Konto pro Adresse

- **Status:** Angenommen (2026-09-30)

## Entscheidung

- **Primärschlüssel:** UUID (v4) für alle Tabellen – nicht erratbar, keine Rückschlüsse auf
  Mengen, problemlos zwischen Systemen übertragbar.
- **E-Mail-Adressen** werden in Kleinbuchstaben gespeichert und sind global eindeutig.
  (Wir verzichten bewusst auf die PostgreSQL-Erweiterung `citext`, um keine zusätzliche
  Abhängigkeit zu haben.)
- **Ein Konto pro E-Mail-Adresse** und damit genau ein Unternehmen pro Benutzer (MVP).
  Mitgliedschaften in mehreren Unternehmen können später über eine Zwischentabelle ergänzt
  werden.
- **Aufzählungswerte** (Rollen, Status) werden als `VARCHAR` mit `CHECK`-Constraint gespeichert
  statt als native PostgreSQL-Enums – das vereinfacht Migrationen.
- **Lizenz:** proprietär („Alle Rechte vorbehalten“), bis die endgültigen Bedingungen feststehen.

## Konsequenzen

- Eine Person, die für zwei Unternehmen arbeitet, benötigt im MVP zwei E-Mail-Adressen.

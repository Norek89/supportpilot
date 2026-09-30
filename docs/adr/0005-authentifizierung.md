# ADR 0005: Kurzlebige JWT und rotierende Refresh-Token in httpOnly-Cookies

- **Status:** Angenommen (2026-09-30); umgesetzt in Phase 1

## Kontext

Die Web-App (Admins, Operatoren) braucht eine sichere, komfortable Anmeldung. Token dürfen von
eingeschleustem JavaScript nicht auslesbar sein; Konten sollen sofort gesperrt werden können.

## Entscheidung

- **Passwörter:** Argon2id, Mindestlänge 12 Zeichen.
- **Access-Token:** signiertes JWT, 10 Minuten gültig, im httpOnly-Cookie (`Path=/`).
  Bei jeder Anfrage wird zusätzlich geprüft, ob Benutzer und Unternehmen noch aktiv sind.
- **Refresh-Token:** zufälliger Wert (256 Bit), nur als SHA-256-Hash gespeichert, 14 Tage gültig,
  httpOnly-Cookie mit `SameSite=Strict`, nur an `/api/v1/auth` gesendet.
  Jede Nutzung rotiert das Token. Wird ein bereits rotiertes Token erneut vorgelegt
  (außerhalb eines Kulanzfensters von 20 s für parallele Tabs), wird die gesamte Token-Familie
  widerrufen (Diebstahlerkennung).
- **CSRF:** Double-Submit-Cookie (`X-CSRF-Token`) plus Prüfung des `Origin`-Headers für alle
  zustandsändernden Anfragen. Mit HTTPS erhalten Cookies die Präfixe `__Host-` bzw. `__Secure-`.
- **Kontenschutz:** identische Antworten für unbekannte und bekannte E-Mail-Adressen
  (Registrierung, Passwort vergessen, Login), Rate-Limits pro IP und pro Konto.
- Passwort zurücksetzen oder ändern meldet alle anderen Sitzungen ab.

## Konsequenzen

- Frontend und API müssen aus Browsersicht denselben Ursprung haben (Caddy bzw. Dev-Proxy).
- Das Chat-Widget (Phase 4) nutzt keine Cookies, sondern ein eigenes, kurzlebiges
  Besucher-Token im Header; seine Endpunkte sind daher von der CSRF-Prüfung ausgenommen.

# ADR 0011: Sicherheits- und Datenschutzmodell des Chat-Widgets

- **Status:** Angenommen und umgesetzt (v0.4.0)

## Kontext

Das Widget läuft auf fremden Websites (den Websites unserer Kunden) und spricht von dort mit
unserer API. Es muss sicher sein, ohne Cookies auskommen, die Website des Kunden nicht
beeinträchtigen und so wenig Daten wie möglich verarbeiten.

## Entscheidung

**Mandant und Zugang**
- Das Widget identifiziert das Unternehmen über einen **öffentlichen Widget-Schlüssel**
  (`wk_…`). Er ist kein Geheimnis; missbräuchliche Nutzung verhindern die folgenden Punkte.
- Nur **freigegebene Websites** (Origins, exakt `https://domain[:port]`) dürfen das Widget
  nutzen. Die API prüft den `Origin`-Header bei jeder Anfrage. Ohne Freigabe bleibt das Widget
  deaktiviert (sicherer Standard).
- Den Mandanten ermitteln zwei eng begrenzte `SECURITY DEFINER`-Funktionen (wie ADR 0002):
  `widget_company_for_key` und `widget_company_for_conversation` (prüft zusätzlich das
  Besucher-Token). Danach gilt Row-Level Security wie überall.

**Besucher-Sitzung**
- Eine Unterhaltung wird **erst beim ersten gesendeten Satz** angelegt – nicht beim Seitenaufruf.
- Der Besucher erhält ein zufälliges Token (256 Bit); gespeichert wird nur dessen Hash.
- Das Token liegt im `sessionStorage` des Browser-Tabs (endet mit dem Tab), **keine Cookies**,
  kein Tracking, keine Anfragen an Dritte.
- Das Token wird als `Authorization`-Header gesendet, nie in URLs (keine Spuren in Logs).

**CORS und CSRF**
- Nur die Widget-API (`/api/v1/widget/*`) erlaubt fremde Origins, **ohne Credentials**.
  Preflights werden allgemein beantwortet; die eigentliche Zulassung erfolgt je Anfrage anhand
  der Freigabeliste. Die übrige API bleibt same-origin mit CSRF-Schutz.

**Darstellung**
- Das Widget läuft in einem **Shadow DOM** (keine Stilkonflikte mit der Website).
- Alle Inhalte werden mit `textContent` dargestellt, **nie als HTML** – eingeschleustes Markup
  wird angezeigt, nicht ausgeführt.
- Hinweis „Antworten werden von einer KI … erstellt“ (Transparenz nach Art. 50 KI-VO) und Link
  zur Datenschutzerklärung des Kunden.

**Echtzeit**
- Server-Sent Events per `fetch` (EventSource kann keinen Authorization-Header senden). Der
  Stream endet nach 5 Minuten und wird neu aufgebaut; die Datenbankverbindung wird vor dem
  Streamen freigegeben.

**Nachvollziehbarkeit**
- Zu jeder KI-Antwort werden die verwendeten Quellen (`message_sources`: Abschnitt, Dokument
  bzw. FAQ, Rang, Übereinstimmung, Titel, Ausschnitt) gespeichert – auch wenn die Quelle später
  gelöscht wird, bleibt der Ausschnitt nachvollziehbar.
- Interne Werte (Scores, Modell, Token) werden der Website nie übermittelt.

**Grenzen**
- Rate-Limits: Start von Unterhaltungen je IP und je Kanal, Nachrichten je Unterhaltung und je IP.
- Nachrichten maximal 2000 Zeichen. Schlüsselrotation macht alte Einbindungscodes ungültig.

## Konsequenzen

- Kunden müssen ihre Website-Adressen in den Widget-Einstellungen eintragen.
- Websites mit strenger Content Security Policy müssen unsere Domain in `script-src` und
  `connect-src` erlauben (siehe `docs/vorlagen/Widget-Einbindung.md`).
- Neue Kanäle (E-Mail, WhatsApp) nutzen dieselbe Gesprächslogik über einen `ChannelAdapter`.

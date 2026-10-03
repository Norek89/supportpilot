# Admin-Anleitung

Diese Anleitung richtet sich an Administratorinnen und Administratoren eines Unternehmens, das
SupportPilot nutzt. Sie wird mit jeder Ausbaustufe erweitert.

> Stand: Version 0.5.0 – Konto, Team, Wissensdatenbank, Website-Chat, Posteingang und Tickets.

## 1. Unternehmen registrieren

1. Öffnen Sie die Registrierungsseite (`/register`).
2. Geben Sie den Namen Ihres Unternehmens, optional Ihren Namen, Ihre geschäftliche
   E-Mail-Adresse und ein Passwort ein.
3. Bestätigen Sie die Nutzungsbedingungen und klicken Sie auf **Konto erstellen**.
4. Sie erhalten eine E-Mail. Klicken Sie auf den Link darin, um Ihre Adresse zu bestätigen
   (gültig 48 Stunden).
5. Danach können Sie sich unter `/login` anmelden. Sie sind automatisch **Administrator**
   Ihres Unternehmens.

**Passwort-Tipp:** Mindestens 12 Zeichen. Ein Satz aus mehreren Wörtern ist sicher und gut zu
merken, z. B. „Unser-Kaffee-ist-um-8-Uhr-fertig“.

Keine E-Mail erhalten? Prüfen Sie den Spam-Ordner. Auf der Anmeldeseite können Sie die
Bestätigungs-E-Mail erneut anfordern.

## 2. Team verwalten

Im Menü **Team** sehen Sie alle Personen Ihres Unternehmens.

### Person einladen

1. Klicken Sie auf **Person einladen**.
2. Geben Sie die E-Mail-Adresse, optional den Namen und die Rolle an.
3. Die Person erhält eine Einladung (72 Stunden gültig) und legt darüber ihr Passwort fest.
   Bis dahin wird sie als **Eingeladen** angezeigt. Bei Bedarf können Sie die Einladung erneut
   senden.

### Rollen

| Rolle | Darf |
|---|---|
| **Administrator** | alles: Team verwalten, Einstellungen, Wissensdatenbank, Gespräche |
| **Operator** | Gespräche im Posteingang und Tickets bearbeiten, Wissensdatenbank lesen und testen |

Ein Unternehmen braucht immer mindestens einen aktiven Administrator. Die Rolle des letzten
Administrators kann daher nicht geändert werden.

### Person deaktivieren

Mit **Deaktivieren** verliert die Person sofort den Zugang – auch bereits angemeldete Geräte
werden abgemeldet. Sie können sie später wieder **aktivieren**.

## 3. Eigenes Konto

Unter **Mein Konto** sehen Sie Ihre Daten und können Ihr Passwort ändern. Nach einer Änderung
werden alle anderen Geräte aus Sicherheitsgründen abgemeldet.

Passwort vergessen? Nutzen Sie auf der Anmeldeseite **Passwort vergessen?**. Der Link in der
E-Mail ist 60 Minuten gültig und nur einmal verwendbar.

## 4. Sprache

Die Oberfläche ist auf Deutsch und Englisch verfügbar. Die Sprache wechseln Sie unten im Menü
bzw. oben rechts auf den Anmeldeseiten.

## 5. Wissensdatenbank

Unter **Wissensdatenbank** legen Sie fest, woraus der Assistent antwortet – und nur daraus.

### Dokumente hochladen

1. Reiter **Dokumente** → Datei auswählen, optional einen Titel vergeben → **Datei hochladen**.
2. Erlaubt sind PDF-Dateien mit Textinhalt und Textdateien (UTF-8), jeweils bis 20 MB.
3. Jede Datei wird auf Viren geprüft und verschlüsselt gespeichert. Anschließend wird sie
   automatisch verarbeitet; der Status wechselt von **Wartet/Wird verarbeitet** zu **Bereit**.

Hinweise:

- **Eingescannte PDFs** ohne Textebene können nicht gelesen werden (Status „Fehler“). Exportieren
  Sie das Dokument aus dem Originalprogramm als PDF oder speichern Sie den Text als `.txt`.
- **Passwortgeschützte PDFs** werden abgelehnt – entfernen Sie den Schutz vorher.
- Dieselbe Datei kann nicht zweimal hochgeladen werden.
- **Neu verarbeiten** ist nur nötig, wenn die Verarbeitung fehlgeschlagen ist.
- **Löschen** entfernt Datei und Inhalte sofort; der Assistent nutzt sie danach nicht mehr.

**Tipp:** Kurze, gut gegliederte Dokumente mit Zwischenüberschriften liefern die besten Antworten.

### Häufige Fragen (FAQ)

Im Reiter **Häufige Fragen** hinterlegen Sie Frage-Antwort-Paare. Sie sind der schnellste Weg,
den Assistenten zu verbessern – besonders für Fragen, die oft gestellt werden. Einträge lassen sich
bearbeiten, vorübergehend **deaktivieren** oder löschen.

### Antworten testen

Im Reiter **Antwort testen** stellen Sie eine Frage wie ein Kunde. Sie sehen:

- die Antwort des Assistenten **oder** den Hinweis „Übergabe an einen Menschen“ mit Begründung,
- die verwendeten **Quellen** mit Übereinstimmung in Prozent.

Der Assistent **rät nie**: Findet er keine ausreichend passende Stelle, übergibt er an Ihr Team.

### KI-Einstellungen (nur Administratoren)

- **Schwellenwert für Antworten:** Mindest-Übereinstimmung, ab der geantwortet wird. Höher =
  seltener, aber sicherer. Testen Sie Änderungen mit typischen Kundenfragen.
- **KI-Modell:** *Claude Haiku 4.5* (schnell, günstig – empfohlen) oder *Claude Sonnet 5.5*
  (ausführlichere Antworten, höhere Kosten).
- **Standard verwenden** setzt beide Werte auf die Plattform-Vorgaben zurück.

## 6. Website-Chat einbinden

Unter **Website-Chat** richten Sie den Chat-Assistenten für Ihre Website ein.

1. **Freigegebene Websites:** Tragen Sie die Adressen Ihrer Website ein, z. B.
   `https://www.ihre-firma.de` – je Zeile eine. Nur dort erscheint der Chat.
2. **Aktiv** anhaken, **Titel**, **Begrüßung**, **Farbe** und **Position** wählen.
   Optional den Link zu Ihrer Datenschutzerklärung eintragen.
3. **Speichern**.
4. Den **Einbindungscode** kopieren und vor dem schließenden `</body>`-Tag Ihrer Website
   einfügen (bei Baukastensystemen meist unter „Eigener Code“ oder „Footer-Code“).

Mit **Vorschau auf dieser Seite** können Sie den Chat sofort in SupportPilot ausprobieren.

**Was Besucher sehen:** einen Chat-Button unten auf der Seite. Der Assistent antwortet nur aus
Ihrer Wissensdatenbank und nennt die Quelle. Weiß er etwas nicht sicher, sagt er das und leitet
die Anfrage an Ihr Team weiter. Besucher können auch jederzeit „Mit einem Menschen sprechen“
wählen. Übergebene Gespräche bearbeitet Ihr Team im **Posteingang** (siehe Benutzerhandbuch).

**Neuen Schlüssel erzeugen:** Macht den bisherigen Einbindungscode ungültig (z. B. wenn er auf
einer fremden Website auftaucht). Danach den neuen Code auf Ihrer Website einsetzen.

**Datenschutz:** Der Chat setzt keine Cookies. Hinweise zur Einbindung, zur Einwilligung und
einen Baustein für Ihre Datenschutzerklärung finden Sie unter `docs/vorlagen/`
(*keine Rechtsberatung*).

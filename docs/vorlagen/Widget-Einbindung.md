# Hinweise zur Einbindung des Chat-Widgets auf Ihrer Website

> **Keine Rechtsberatung.** Diese Hinweise helfen bei der Einordnung, ersetzen aber nicht die
> Prüfung durch Ihre Datenschutzbeauftragte bzw. Ihren Datenschutzbeauftragten oder eine
> Rechtsanwältin bzw. einen Rechtsanwalt. Stand: v0.4.0.

## 1. Einbindung

1. Melden Sie sich in SupportPilot an und öffnen Sie **Website-Chat**.
2. Tragen Sie unter **Freigegebene Websites** die Adressen Ihrer Website ein, z. B.
   `https://www.ihre-firma.de` (je Zeile eine Adresse; `www` und ohne `www` sind verschiedene
   Adressen).
3. Aktivieren Sie den Chat, passen Sie Titel, Begrüßung und Farbe an und speichern Sie.
4. Kopieren Sie den **Einbindungscode** und fügen Sie ihn vor dem schließenden `</body>`-Tag
   Ihrer Website ein:

```html
<script src="https://app.ihr-anbieter.de/widget/v1.js" data-key="wk_…" defer></script>
```

Optional: `data-locale="de"` bzw. `data-locale="en"` erzwingt die Sprache.

### Content Security Policy (falls auf Ihrer Website eingesetzt)

```
script-src  … https://app.ihr-anbieter.de;
connect-src … https://app.ihr-anbieter.de;
style-src   … 'unsafe-inline';
```

## 2. Welche Daten verarbeitet das Widget?

| Zeitpunkt | Was passiert | Personenbezogene Daten |
|---|---|---|
| Seitenaufruf | Das Skript und die Darstellungs-Einstellungen werden geladen | technisch bedingt: IP-Adresse beim Abruf (wird von uns nicht protokolliert) |
| Öffnen des Chats | nur Anzeige, keine Speicherung | keine |
| Erste Nachricht | Eine Unterhaltung wird angelegt; Nachrichten werden gespeichert | Inhalt der Nachrichten (was der Besucher selbst eingibt) |
| KI-Antwort | Frage und passende Abschnitte Ihrer Wissensdatenbank gehen an den KI-Anbieter | Inhalt der Frage |

- **Keine Cookies**, keine Werbe- oder Analyse-Tracker, keine Profilbildung.
- Im Browser wird **erst nach dem Absenden der ersten Nachricht** ein Sitzungsschlüssel im
  `sessionStorage` abgelegt. Er wird beim Schließen des Tabs gelöscht und dient nur dazu, die
  laufende Unterhaltung fortzusetzen.
- Besucher werden im Chat darauf hingewiesen, dass die Antworten von einer KI erstellt werden
  (Transparenzpflicht nach Art. 50 der KI-Verordnung).

## 3. Einwilligung (Cookie-Banner)?

Einordnung (keine Rechtsberatung):

- **§ 25 TDDDG** verlangt eine Einwilligung für das Speichern von Informationen im Endgerät,
  **außer** es ist *unbedingt erforderlich*, damit ein vom Nutzer **ausdrücklich gewünschter**
  Dienst bereitgestellt werden kann.
- Das Widget speichert nichts, solange der Besucher den Chat nicht aktiv nutzt. Erst wenn er eine
  Nachricht absendet – also den Dienst ausdrücklich anfordert –, wird der Sitzungsschlüssel
  abgelegt, und zwar nur zur Fortführung dieser Unterhaltung.
- Daher spricht viel dafür, dass **keine Einwilligung nach § 25 TDDDG** erforderlich ist. Sie
  sollten den Chat aber in Ihrer **Datenschutzerklärung** beschreiben (Baustein:
  `Datenschutzerklaerung-Baustein.md`).
- Wenn Sie ohnehin ein Einwilligungs-Tool einsetzen, können Sie das Widget-Skript auch erst nach
  Zustimmung laden – technisch ist das möglich, aus den oben genannten Gründen aber in der Regel
  nicht nötig.

## 4. Datenschutz-Grundverordnung

- **Rechtsgrundlage** der Verarbeitung der Chat-Inhalte ist in der Regel Art. 6 Abs. 1 lit. b
  DSGVO (Anfrage zu Vertrag/Leistung) bzw. lit. f (berechtigtes Interesse an effizientem
  Kundenservice).
- Mit dem Anbieter von SupportPilot ist ein **Auftragsverarbeitungsvertrag (AVV)** zu schließen.
  Eine Vorlage finden Sie unter `docs/vorlagen/AVV-Vorlage.md`.
- Weisen Sie Besucher darauf hin, **keine sensiblen Daten** (z. B. Gesundheitsdaten,
  Kontonummern) in den Chat einzugeben.
- Die **Aufbewahrungsdauer** der Unterhaltungen stellen Sie unter **Unternehmen** ein (30 Tage
  bis 3 Jahre, Standard 180 Tage). Gespräche ohne Aktivität werden nach Ablauf automatisch und
  endgültig gelöscht; nennen Sie dieselbe Frist in Ihrer Datenschutzerklärung.

# ADR 0016: Designsystem mit Dunkelmodus

- **Status:** Angenommen (2026-11-25), umgesetzt in v1.2.0

## Kontext

Die Oberfläche sollte moderner, klarer und hochwertiger wirken. Die Richtung hat der
Produktverantwortliche vorab anhand eines Entwurfs (Übersicht, Posteingang, Anmeldung)
freigegeben. Gewünscht waren außerdem ein Dunkelmodus und eine einheitliche Sprache für Icons,
Meldungen und Dialoge. Die bestehenden Seiten nutzen die Tailwind-Farbpalette direkt (`slate-*`,
`brand-*` …), über rund 30 Dateien verteilt.

## Entscheidung

- **Farb-Tokens statt `dark:`-Klassen in jeder Komponente:** Tailwind v4 erzeugt Utilities aus
  CSS-Variablen. Im Dunkelmodus werden die Variablen für `slate`, `brand`, `emerald`, `amber`
  und `red` sowie die neue Fläche `surface` umdefiniert (`globals.css`). So wechseln alle Seiten
  das Farbschema, ohne einzeln angepasst zu werden. Zusätzlich gibt es `danger` für rote
  Schaltflächen mit weißer Schrift in beiden Modi.
- **Auswahl Hell / Dunkel / System:**
  - Die Auswahl wird im Cookie `sp_theme` gespeichert, und der Server setzt `data-theme` beim
    Rendern. Dadurch flackert nichts beim Laden, und es braucht kein Inline-Skript, das die
    strenge CSP (ADR 0014) erlauben müsste.
  - Ohne Auswahl gilt die Systemeinstellung (`prefers-color-scheme`).
- **Icons:** `lucide-react`, eine verbreitete Open-Source-Bibliothek mit einheitlichen
  Strichsymbolen. Icons sind dekorativ (`aria-hidden`), die Bedeutung trägt immer der Text.
- **Gemeinsame Bausteine:** `Badge`, `Skeleton` (Ladeplatzhalter statt Spinner bei Listen und
  Übersicht), `ToastProvider` (kurze Bestätigungen, Live-Region für Screenreader) und
  `ConfirmProvider`. Dieser ersetzt `window.confirm` durch einen zugänglichen nativen
  `<dialog>` mit Fokusfalle, Escape-Taste und deutlicher Kennzeichnung gefährlicher Aktionen.
- **Navigation** in Gruppen (Arbeit / Wissen / Verwaltung) mit Icons und einem Zähler für
  wartende Gespräche. Profil, Farbschema und Sprache stehen unten in der Seitenleiste.
- **Keine Attrappen:** Suche und Benachrichtigungsglocke aus dem Entwurf wurden bewusst nicht
  eingebaut, solange es keine Funktion dahinter gibt. Auf der Anmeldeseite stehen Produktvorteile
  statt erfundener Kennzahlen.

## Konsequenzen

- Neue Komponenten erhalten den Dunkelmodus automatisch, wenn sie die Palette und `surface`
  verwenden. `bg-white` ist nicht mehr zu verwenden.
- Overlays nutzen `bg-black/…`, nicht `slate`, weil sich `slate` im Dunkelmodus umkehrt.
- Eine automatische Prüfung (`npm run check:messages`) stellt sicher, dass alle Übersetzungen
  gültig und in beiden Sprachen vorhanden sind.
- Die Oberfläche wurde mit automatisierten Bildschirmfotos aller Kernseiten in beiden Modi und
  auf dem Smartphone geprüft. Dabei liefen keine Konsolenfehler auf.

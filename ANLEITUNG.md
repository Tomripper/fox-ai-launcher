# Fox AI Launcher einrichten (Bazzite / Fedora Atomic)

Oberfläche für Claude Code und Pi Agent (GTK4 + WebKit, Python). Dieses Paket enthält **keine** Zugangsdaten, keinen Namen und keine E-Mail.

## Einrichten oder aktualisieren
1. App schließen, falls sie offen ist.
2. ZIP entpacken. Beim Aktualisieren über den alten Ordner `~/ClaudeUI` entpacken und Dateien ersetzen lassen.
   Schlüssel, Anmeldung und Verläufe liegen woanders und bleiben erhalten.
3. Terminal im Ordner `ClaudeUI`: `bash install.sh` (braucht Internet, kein sudo).
4. App im Startmenü als „Fox AI Launcher“ öffnen.
5. Einstellungen → Allgemein: Name und E-Mail für diesen Rechner eintragen.
6. Einstellungen → Zugänge und Schlüssel: Claude-Abo anmelden oder API-Schlüssel eintragen, für DeepSeek den Venice- oder DeepSeek-Schlüssel, für Groq (gsk_…), Google Gemini (AQ.Ab… aus AI Studio oder AIza… aus der Cloud), Z.ai (GLM) und Kilo.ai (Kilo Auto Free) die kostenlosen Schlüssel.

## Pi Agent (freiwillig)
Voreingestellt ist Claude Code. Für Pi Agent einmal im Terminal: `npm install -g @earendil-works/pi-coding-agent`
(npm kommt mit `brew install node`). Danach im Startfenster neben dem Ordner auf „Claude Code“ klicken und „Pi Agent“ wählen.
Pi arbeitet hier mit DeepSeek, Qwen, Groq (GPT-OSS 120B), Google Gemini (3.5 Flash-Lite), Z.ai (GLM-4.7-Flash) und Kilo.ai (Kilo Auto Free); Groq, Gemini, Z.ai und Kilo.ai nutzen ihre kostenlosen Tarife mit eigenem API-Schlüssel. Claude-Modelle laufen über Claude Code. Eine begonnene Sitzung bleibt bei ihrem Unterbau.

## OpenCode (kostenlose Modelle)
Die kostenlosen OpenCode-Modelle gibt OpenCode nur dem eigenen Client. Die App startet dafür den offiziellen
Client, wenn unten rechts „OpenCode“ bzw. ein Modell aus der Gruppe „OpenCode (kostenlos)“ gewählt ist.
Einmalig: `npm install -g opencode-ai` und in den Einstellungen den OpenCode-Schlüssel (oc_sk_…) eintragen –
er landet in `~/.config/claude-ui/opencode-api-key` und in OpenCodes eigener Anmeldung (nur für dich lesbar).
OpenCode arbeitet mit `--auto`, also ohne Rückfragen vor Werkzeugen; Sitzungen und Verläufe liegen in OpenCodes Speicher.

## Automatik
Im Menü „Nachfragen“ → „Automatik“. Hält vor Löschen und Überschreiben an. Bei Befehlen lässt sich mit „Immer erlauben“ ein Befehl dauerhaft freigeben, bei Dateien die betroffene Datei. Was ein gestartetes Skript selbst löscht, sieht die App nicht.
Zusätzlich gibt es den Schalter „Im Projekt ohne Nachfrage“ (im Modus-Menü unten rechts bzw. in den Einstellungen unter „Berechtigungen“): damit läuft alles durch,
was nachweislich nur im Arbeitsordner arbeitet (auch Löschen und Überschreiben dort; Verweise wie `~/Dokumente` zählen zum Ordner). Sobald ein Pfad außerhalb liegt, ein Wechsel in
einen anderen Ordner passiert oder ein Pfad unklar ist (Variable, nicht auflösbar), wird weiter gefragt. „Immer erlauben“ merkt sich den
Aufruf eines Skripts (z. B. `python3 - <<EOF`) samt Aufrufform, nicht den Inhalt – auch andere Skripte dieser Art laufen danach durch.
Neue Sitzungen beginnen im Ordner, in dem die App gestartet wurde. Über „Projektordner“ unten rechts (oder „Ordner als Projektordner“ im Plus-Menü) gewählte Ordner werden der Projektordner und bleiben es – auch über Neustarts –, bis ein anderer Ordner gewählt wird.
Alte Fassungen geänderter Dateien: `~/.cache/claude-ui/backups/` (Sicherungen und hochgeladene Dateien werden nach 14 Tagen gelöscht).

## Stand sichern und zurückholen
Der Programmordner ist unter Git gestellt. Vor einem Versuch mit einem unbekannten Modell im Ordner `./sichern` (optional mit Beschreibung: `./sichern "vor Test Modell X"`)
und danach `./zurueck`, falls etwas zerlegt wurde. Alles seit der letzten Sicherung geht dabei verloren – gewollt.
Nützlich sonst: `git checkout .` (nur Änderungen an Dateien verwerfen, nichts löschen), `git stash` (Änderungen beiseitelegen statt verwerfen),
`git log --oneline` (Sicherungen ansehen). Entfernte Kopie: privates Repository bei GitHub (`origin`).

## Weitergeben an einen anderen Rechner
Oben rechts auf den Export-Knopf (Pfeil in einen Kasten). Er packt den Programmordner als ZIP und meldet Pfad,
Größe und Prüfsumme. Schlüssel, Anmeldung, Verläufe, Profil und Einstellungen liegen außerhalb des Ordners und sind
nicht dabei – auf dem anderen Rechner also `bash install.sh` und danach die Schlüssel neu eintragen. Im ZIP liegt
`EXPORT-HINWEIS.txt` mit denselben Schritten.

## Wenn etwas klemmt
* Startfehler: `~/.cache/claude-ui/start.log` lesen. Der Start meldet Fehler auch als Fenster.
* Nach einem misslungenen Einrichten liegt die vorige Python-Umgebung als `venv.alt` im Ordner. Zurück:
  `rm -rf venv && mv venv.alt venv`.
* Meldet ein Anbieter die Anmeldung als ungültig, obwohl der Schlüssel stimmt: setzen die betroffenen Aufrufe die
  Variable `FOX_ENV_KEY=1` (in `claude-ui` vor der Python-Zeile `export FOX_ENV_KEY=1` ergänzen). Dann bekommt die
  CLI den Schlüssel wieder über die Umgebung statt über ein Hilfsskript.
* Ein Modell läuft nicht: unten rechts prüfen, ob der richtige Unterbau (Claude Code / Pi Agent / OpenCode) gewählt ist.
  Claude-Modelle laufen nur mit Claude Code, Groq, Gemini, Z.ai und Kilo.ai nur mit Pi Agent.

## Deinstallieren
1. App schließen.
2. Startmenü-Eintrag und Symbol löschen:
   `rm -f ~/.local/share/applications/de.alchemyfox.ClaudeUI.desktop` und
   `rm -f ~/.local/share/icons/hicolor/*/apps/fox-ai-launcher.*`
3. Programmordner löschen (dort liegt auch die Python-Umgebung).
4. Auf Wunsch die Daten: `~/.config/claude-ui/` (Schlüssel, Profil, Freigaben) und `~/.cache/claude-ui/`
   (Sicherungen, Uploads, Protokolle). Verläufe liegen in `~/.claude/projects/` und bleiben bei einer
   Neuinstallation von Claude Code erhalten.

## Kosten
Bei DeepSeek und Venice aus Tokens und Modellpreis geschätzt. Verbindlich ist die Abrechnung beim Anbieter.

Die App selbst ist frei. Wer mag, unterstützt die Weiterentwicklung freiwillig mit 1 CHF oder mehr:
Zahnrad-Menü oben rechts → „Unterstützen“ (Stripe, Karte/Apple Pay/Google Pay). Ohne Gegenleistung, ohne Abo.

## Läuft nur mit Zusatz
Die Qwen-Modelle brauchen den lokalen Strata-Server (`127.0.0.1:8080`).

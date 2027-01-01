# Änderungen

## 2027-01-01

### Neu
* Screenshot im README.
* „Unterstützen“ im Zahnrad-Menü: freiwillige Spende ab 1 CHF über einen Stripe-Zahlungslink.
* `sichern` und `zurueck` im Programmordner: Stand vor einem Versuch mit einem unbekannten Modell festschreiben bzw. auf
  die letzte Sicherung zurückgehen. Das Projekt liegt dafür unter Git, mit privater Kopie bei GitHub.
* Papierkorb-Knopf an jedem Eintrag der Seitenleiste: löscht die Sitzung sofort, ohne Rückfrage. Geht es nicht
  (Sitzung arbeitet oder ist im Terminal offen), kommt der Eintrag zurück und eine kurze Meldung erscheint.
* Export-Knopf oben rechts: packt den Programmordner als ZIP für einen anderen Rechner – ohne Schlüssel, Anmeldung,
  Verläufe und Einstellungen. Meldet Pfad, Größe und Prüfsumme und warnt, falls eine Datei nach Schlüssel aussieht.
* `README.md`, `LICENSE` (MIT), Abschnitte „Weitergeben“ und „Deinstallieren“ in der Anleitung, Testlauf in CI.

### Sicherheit
* Der API-Schlüssel steht bei Claude Code nicht mehr in der Umgebung der Sitzung (Befehle erbten ihn bisher und
  zeigten ihn z. B. mit `env`). Er kommt jetzt über `apiKeyHelper` aus einer Datei mit Rechten `600`.
  Rückfall: `FOX_ENV_KEY=1`.
* Nur Dateien aus dem Programmordner dürfen in der Webansicht geladen werden (vorher genügte ein gleicher
  Pfadanfang, etwa `web2/…`).
* Anmeldung im Terminal läuft auch ohne KDE (`konsole` war fest verdrahtet).

### Behoben
* Gelöschte OpenCode-Sitzungen kamen beim nächsten Start wieder: die Datenbank wurde auch zum Schreiben nur-lesend
  geöffnet, der Fehler blieb unbemerkt. Jetzt wird mit Schreibrecht gelöscht (samt Unterhaltung, Aufgaben und
  Unteragenten), Umbenennen schreibt ebenfalls, und ein misslungenes Löschen wird gemeldet statt verschluckt –
  die Sitzung bleibt dann sichtbar. Pi-Sitzungen melden eine fehlende Datei genauso.
* Der eigene Titel einer OpenCode-Sitzung wurde in der Liste nie angezeigt (der erste Nachrichtentext gewann immer).
* „Im Projekt ohne Nachfrage“ ließ Schreibvorgänge nach außerhalb durch, wenn das Ziel noch nicht existierte
  (`mkdir ../../x`, `echo … > ../neu.txt`, `dd of=…`, `pip --target=…`).
* Einrichten tauscht die Python-Umgebung erst, wenn die neue vollständig ist (vorher `rm -rf venv` am Anfang);
  bei Abbruch bleibt `venv.alt` zum Zurückgehen.
* Der Verlauf wird beim Öffnen einer Sitzung nicht mehr doppelt geladen, Sitzungsliste und Verlauf laufen im Thread,
  statt die Backend-Schleife zu blockieren.

### Aufgeräumt
* „Free zuerst“ (alter Free-Router) samt totem Code entfernt.
* Schlüsselbefehle der Oberfläche in einer Tabelle statt neun fast gleicher Zweige.
* Berechtigungsregeln nur noch an einer Stelle (`guard.auto_reason` / `guard.pre_reason`), von Claude Code und
  Pi Agent gemeinsam genutzt. Lesen gilt dabei überall als unbedenklich – wie in Claude Code selbst.
* Claude-CLI wird auch im Suchpfad gefunden, nicht nur unter `~/.local/bin`.
* Sicherungen und hochgeladene Dateien verfallen nach 14 Tagen; eigene Schreibzeiten werden vergessen.
* Projekt unter Versionsverwaltung, `.bak`-Dateien und Testreste entfernt, Testabhängigkeiten in
  `requirements-dev.txt` getrennt.

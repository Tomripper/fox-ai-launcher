# Fox AI Launcher

Oberfläche für Claude Code, Pi Agent und OpenCode auf Linux (GTK4 + libadwaita + WebKit, Python).
Gedacht für Bazzite/Fedora Atomic: alles im Benutzerordner, kein `sudo`.

![Fox AI Launcher: Sitzungen links, Verlauf mit Werkzeugen in der Mitte, Rückfrage vor einem Befehl](docs/bild.png)

Einrichtung: `bash install.sh`, danach die App im Startmenü öffnen.
Ausführliche Schritte, Modellauswahl, Berechtigungen und Kosten stehen in [ANLEITUNG.md](ANLEITUNG.md).

## Was die App macht

* Sitzungen von Claude Code und Pi Agent in einem Fenster, mit Verlauf und Anhängen (Dateien, Bilder, Ordner)
* Rückfrage vor jedem Werkzeug, das etwas ändert — Automatikmodus hält vor Löschen und Überschreiben an
* Eigene Schlüssel für DeepSeek (Venice/direkt), Qwen (lokal), Groq, Gemini, Z.ai, Kilo.ai; Schlüssel liegen mit
  Rechten `600` in `~/.config/claude-ui/` und stehen bei Claude Code nicht in der Umgebung der Befehle
* Export-Knopf oben rechts: packt den Ordner ohne Schlüssel als ZIP für einen anderen Rechner

Zugangsdaten, Verläufe und Einstellungen liegen außerhalb dieses Ordners (`~/.config/claude-ui/`, `~/.claude/`) und
sind deshalb nie Teil eines Exports oder einer Sicherung des Ordners.

## Entwicklung

```bash
python3 -m venv --system-site-packages venv
venv/bin/pip install -r requirements-dev.txt
venv/bin/python -m pytest -q          # Tests
venv/bin/python -m claude_ui.app --demo   # Oberfläche mit Beispieldaten, ohne Backend
```

Module: `app.py` (Fenster), `bridge.py` (Befehle der Oberfläche), `runner.py` (Sitzungen und Rückfragen),
`guard.py` (was ohne Nachfrage laufen darf), `provider.py` (Anbieter und Schlüssel), `export.py` (Paket für andere Rechner).

## Unterstützen

Freiwillig und ohne Gegenleistung. Wenn dir die App hilft, freue ich mich über 1 CHF – oder mehr, wenn es dir
mehr wert ist (Menge erhöhen = Betrag erhöhen): **[Spende über Stripe](https://buy.stripe.com/3cI14p0lUfvDf6OgYygw000)** (Karte, Apple Pay, Google Pay).

In der App steht der Weg unter dem Zahnrad-Menü → „Unterstützen“.

## Mitmachen

Wünsche, Fehler und Tipps sind willkommen:

* [Fehler melden](https://github.com/Tomripper/fox-ai-launcher/issues/new?template=fehler.yml) – mit Stand, System und Modell, damit es nachvollziehbar bleibt
* [Wunsch äußern](https://github.com/Tomripper/fox-ai-launcher/issues/new?template=wunsch.yml) – was fehlt, und wofür du es brauchst
* [Tipp geben](https://github.com/Tomripper/fox-ai-launcher/issues/new?template=tipp.yml) – Abläufe, Texte, Einrichtung
* [Diskussion](https://github.com/Tomripper/fox-ai-launcher/discussions) – für alles, was kein Formular braucht

Gern vorher in die [Anleitung](ANLEITUNG.md) sehen: die meisten Startprobleme stehen dort.

## Lizenz

MIT, siehe [LICENSE](LICENSE).

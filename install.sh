#!/bin/bash
# Richtet den Fox AI Launcher auf diesem Rechner ein (Bazzite/Fedora Atomic, alles im Benutzerordner, kein sudo).
# Die neue Python-Umgebung entsteht neben der alten und ersetzt sie erst, wenn sie vollständig ist.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
cd "$DIR"

echo "== 1/6 Systemvoraussetzungen prüfen"
python3 - <<'PY' || { echo "FEHLER: Python braucht PyGObject, GTK4, libadwaita und WebKitGTK 6.0 (auf Bazzite normalerweise vorhanden)."; exit 1; }
import sys
assert sys.version_info >= (3, 10), "Python 3.10 oder neuer nötig, gefunden: %s" % sys.version.split()[0]
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1"); gi.require_version("WebKit", "6.0")
print("Python %s, GTK4 / libadwaita / WebKitGTK ok" % sys.version.split()[0])
PY

echo "== 2/6 Python-Umgebung anlegen (neben der alten, sie bleibt bis zum Schluss)"
chmod +x claude-ui
rm -rf venv.neu
python3 -m venv --system-site-packages venv.neu
venv.neu/bin/pip install --quiet --upgrade pip
venv.neu/bin/pip install --quiet -r requirements.txt
venv.neu/bin/python -c "import gi, claude_agent_sdk"   # erst wenn das klappt, wird getauscht

echo "== 3/6 Python-Umgebung tauschen"
rm -rf venv.alt
[ -d venv ] && mv venv venv.alt
mv venv.neu venv
echo "   alte Umgebung liegt als venv.alt daneben (wird beim nächsten Einrichten ersetzt)"

echo "== 4/6 Claude-Code-CLI prüfen"
CLI="$(command -v claude || true)"
if [ -z "$CLI" ] && [ ! -x "$HOME/.local/bin/claude" ]; then
  echo "Die Claude-Code-CLI fehlt (~/.local/bin/claude)."
  a=""
  read -r -p "Jetzt mit dem offiziellen Installer von claude.ai installieren? [j/N] " a || true
  if [[ "$a" =~ ^[jJyY] ]]; then curl -fsSL https://claude.ai/install.sh | bash
  else echo "Übersprungen. Ohne die CLI startet die App nicht: curl -fsSL https://claude.ai/install.sh | bash"; fi
fi

echo "== 5/6 Startmenü-Eintrag und Symbol"
ICONS="$HOME/.local/share/icons/hicolor"
mkdir -p "$HOME/.local/share/applications" "$ICONS/scalable/apps"
for n in 16 32 48 64 128 256 512; do
  mkdir -p "$ICONS/${n}x$n/apps"
  cp "data/fox-ai-launcher-$n.png" "$ICONS/${n}x$n/apps/fox-ai-launcher.png"
done
cp data/fox-ai-launcher.svg "$ICONS/scalable/apps/fox-ai-launcher.svg"
sed "s|^Exec=.*|Exec=\"$DIR/claude-ui\"|" data/de.alchemyfox.ClaudeUI.desktop > "$HOME/.local/share/applications/de.alchemyfox.ClaudeUI.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

echo "== 6/6 Fertig"
cat <<TXT

Start: im Startmenü "Fox AI Launcher" oder  $DIR/claude-ui

Anmeldung (Abo): Abo-Konto in der App unter Einstellungen, Zugänge und Schlüssel, oder im Terminal:  claude auth login
API-Schlüssel:   in der App unter Einstellungen, Zugänge und Schlüssel eintragen (landet in ~/.config/claude-ui/, nur für dich lesbar).

Weitergeben: in der App oben auf den Export-Knopf – er packt den Ordner ohne Schlüssel als ZIP.
Entfernen: siehe ANLEITUNG.md, Abschnitt "Deinstallieren".
TXT

"""Ausgabe für einen anderen Rechner: der Programmordner als ZIP – ohne Schlüssel, Anmeldung, Verläufe und Laufzeitkram.

Zugangsdaten liegen bewusst außerhalb des Ordners (~/.config/claude-ui, ~/.claude); damit hier nichts mitkommt,
wird vor dem Packen geprüft und im Hinweis benannt. Verläufe, Profil und Einstellungen bleiben auf dem alten Rechner.
"""
import hashlib
import os
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Ordner und Dateien, die auf dem Zielrechner neu entstehen bzw. nur hier gelten
UEBERSPRINGEN = {".git", "venv", "venv.neu", "venv.alt", "__pycache__", ".pytest_cache", ".superpowers", "node_modules", ".mypy_cache"}
MUSTER = ("*.bak-*", "*.pyc", "*.pyo", "*.log", "*.tmp", "*.swp", "fox-ai-launcher-*.zip", ".env")
ORDNER = "fox-ai-launcher"
HINWEIS = "EXPORT-HINWEIS.txt"
VERDAECHTIG = ("key", "secret", "token", "credential", "passw", ".env")


def vorschlag(now: float | None = None) -> str:
    """Dateiname für den Speichern-Dialog."""
    return f"{ORDNER}-{time.strftime('%Y-%m-%d', time.localtime(now))}.zip"


def dateien(root: Path = ROOT):
    """Alle Dateien, die ins Paket gehören (relativ zum Ordner)."""
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root)
        if p.is_dir() or any(t in UEBERSPRINGEN for t in rel.parts):
            continue
        if any(p.match(m) for m in MUSTER):
            continue
        yield p, rel


def verdaechtig(root: Path = ROOT) -> list[str]:
    """Dateien im Paket, die nach Schlüssel aussehen (sollten sie nicht, sonst ist der Ordner nicht sauber)."""
    return [str(rel) for p, rel in dateien(root) if any(w in p.name.lower() for w in VERDAECHTIG)]


def hinweis(now: float | None = None) -> str:
    return f"""Fox AI Launcher – Ausgabe vom {time.strftime('%d.%m.%Y %H:%M', time.localtime(now))}

Enthalten ist nur das Programm. Was hier absichtlich NICHT dabei ist:
  * API-Schlüssel und Anmeldungen (~/.config/claude-ui/, ~/.claude/)
  * Sitzungen und Verläufe, Anzeigename und E-Mail, Einstellungen des Rechners

Einrichten auf dem anderen Rechner:
  1. ZIP entpacken (z. B. nach ~/ClaudeUI, beim Aktualisieren über den alten Ordner).
  2. Im Ordner: bash install.sh
  3. App über das Startmenü öffnen.
  4. Einstellungen → Allgemein: Name und E-Mail eintragen.
  5. Einstellungen → Zugänge und Schlüssel: Claude-Abo anmelden oder die gewünschten Schlüssel eintragen.

Schlüssel werden nie mitgeliefert und müssen auf jedem Rechner neu eingetragen werden.
"""


def write_zip(ziel: str | os.PathLike, root: Path | None = None, now: float | None = None) -> dict:
    """Schreibt das Paket und meldet Pfad, Anzahl, Größe und Prüfsumme."""
    root = ROOT if root is None else Path(root)
    p = Path(ziel).expanduser()
    if p.suffix.lower() != ".zip":
        p = p.with_suffix(".zip")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    anzahl = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{ORDNER}/{HINWEIS}", hinweis(now))
        for quelle, rel in dateien(root):
            z.write(quelle, f"{ORDNER}/{rel}")
            anzahl += 1
    os.replace(tmp, p)
    summe = hashlib.sha256(p.read_bytes()).hexdigest()
    return {"path": str(p), "files": anzahl, "size": p.stat().st_size, "sha256": summe,
            "verdaechtig": verdaechtig(root)}

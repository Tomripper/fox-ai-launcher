"""Anzeigename und E-Mail in der Oberfläche. Liegt je Rechner in ~/.config/claude-ui/profile.json, nichts davon wird verschickt."""
import json
from pathlib import Path

FILE = Path.home() / ".config" / "claude-ui" / "profile.json"


def load() -> dict:
    try:
        d = json.loads(FILE.read_text())
        return {"name": str(d.get("name") or ""), "email": str(d.get("email") or "")}
    except (OSError, ValueError, AttributeError):
        return {"name": "", "email": ""}


def save(name: str, email: str) -> dict:
    d = {"name": " ".join(str(name or "").split())[:60], "email": " ".join(str(email or "").split())[:120]}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(d, ensure_ascii=False))
    return d

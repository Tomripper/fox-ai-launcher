"""Nutzung (5 Stunden / Woche) direkt bei Anthropic abfragen, mit der Anmeldung von Claude Code.
Der Schlüssel wird nur aus der Anmeldedatei gelesen und nur an api.anthropic.com geschickt, nie gespeichert oder geloggt."""
import json
import urllib.request
from datetime import datetime
from pathlib import Path

CREDENTIALS = Path.home() / ".claude" / ".credentials.json"
URL = "https://api.anthropic.com/api/oauth/usage"


def _epoch(iso):
    try:
        return int(datetime.fromisoformat(str(iso)).timestamp())
    except (TypeError, ValueError):
        return None


def parse_usage(d: dict) -> dict:
    out = {}
    for name in ("five_hour", "seven_day"):
        w = (d or {}).get(name)
        if isinstance(w, dict) and isinstance(w.get("utilization"), (int, float)):
            out[name] = {"pct": round(w["utilization"]), "resets_at": _epoch(w.get("resets_at")), "status": "allowed"}
        else:
            out[name] = {"pct": None, "resets_at": None, "status": "none"}
    return out


def fetch() -> dict | None:
    try:
        tok = json.loads(CREDENTIALS.read_text())["claudeAiOauth"]["accessToken"]
        req = urllib.request.Request(URL, headers={"Authorization": "Bearer " + tok,
                                                   "anthropic-beta": "oauth-2025-04-20", "User-Agent": "claude-ui"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return parse_usage(json.loads(r.read().decode()))
    except Exception:
        return None

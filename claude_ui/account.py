"""Anmeldestatus über `claude auth status`, An-/Abmelden, Einstellungsdatei öffnen."""
import json
import os
import shutil
import subprocess

from .runner import CLI_PATH

PLANS = {"max_5x": "Max (5x)", "max_20x": "Max (20x)"}


def parse_status(text: str) -> dict:
    try:
        d = json.loads(text)
        if not isinstance(d, dict):
            raise ValueError
    except Exception:
        return {"logged_in": False, "email": None, "plan": None, "expires": None}
    sub = d.get("subscriptionType")
    plan = PLANS.get(d.get("planTier")) or (str(sub).capitalize() if sub else None)
    return {"logged_in": bool(d.get("loggedIn")), "email": d.get("email"), "plan": plan,
            "expires": d.get("loginExpiresAt")}


def status() -> dict:
    try:
        r = subprocess.run([CLI_PATH, "auth", "status", "--json"], capture_output=True, text=True, timeout=20)
        return parse_status(r.stdout)
    except Exception:
        return parse_status("")


def action(what: str) -> None:
    if what == "logout":
        subprocess.run([CLI_PATH, "auth", "logout"], capture_output=True, timeout=30)
    elif what == "login":
        # Anmeldung braucht Browser und evtl. Code-Eingabe: in einem Terminal starten
        befehl = terminal([CLI_PATH, "auth", "login"])
        if befehl:
            subprocess.Popen(befehl, start_new_session=True)
    elif what == "settings":
        path = os.path.expanduser("~/.claude/settings.json")
        subprocess.Popen(["xdg-open", path], start_new_session=True)


# Terminal für die Anmeldung: (Programm, Aufrufform). Fenster bleibt offen, damit die Ausgabe lesbar ist.
TERMINALS = (("x-terminal-emulator", ["-e"]), ("kgx", ["--"]), ("ptyxis", ["--"]),
             ("gnome-terminal", ["--"]), ("konsole", ["--hold", "-e"]), ("xfce4-terminal", ["--hold", "-x"]),
             ("foot", ["--hold"]), ("alacritty", ["-e"]), ("kitty", ["--hold"]), ("xterm", ["-hold", "-e"]))


def terminal(befehl: list[str]) -> list[str]:
    """Aufruf in einem vorhandenen Terminal (leer, wenn keins gefunden wird)."""
    for programm, form in TERMINALS:
        if shutil.which(programm):
            return [programm, *form, *befehl]
    return []

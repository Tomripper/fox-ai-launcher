"""Woher die Antworten kommen: Claude-Abo, eigener API-Schlüssel, lokales Qwen (Strata über den Proxy)
DeepSeek über Venice.ai (übersetzt von venice.py), DeepSeek direkt mit eigenem Schlüssel
oder die kostenlosen Tarife von Groq, Google Gemini und Z.ai (GLM, nur über Pi Agent).

Der API-Schlüssel liegt nur in ~/.config/claude-ui/anthropic-api-key (Rechte 600). Er geht nur als Umgebungsvariable an
die Claude-CLI und wird nie an die Oberfläche zurückgegeben (nur die letzten 4 Zeichen).
"""
import json
import os
import shlex
import subprocess
from pathlib import Path

from . import venice

KEY_FILE = Path.home() / ".config" / "claude-ui" / "anthropic-api-key"
STRATA_KEY = Path.home() / ".local" / "share" / "qwen-widget" / "key"
QWEN_CTL = Path.home() / ".local" / "share" / "qwen-widget" / "qwen_ctl.py"
QWEN_URL = "http://127.0.0.1:8080"
QWEN_MODELS = {"qwen4": 65536, "qwen4-128k": 131072, "qwen4-uncensored-xs": 65536, "qwen4-uncensored-xs-128k": 131072,
               "qwen4-uncensored-m": 65536, "qwen4-uncensored-m-128k": 131072}


# DeepSeek über Venice.ai. Venice spricht nur OpenAI-Format, darum läuft ein Übersetzer im App-Prozess (venice.py).
# Der Schlüssel liegt in ~/.config/claude-ui/venice-api-key (600); das Qwen-Chat-Widget liest dieselbe Datei.
VENICE_KEY_FILE = KEY_FILE.parent / "venice-api-key"
VENICE_MODELS = {"deepseek-v4-1-flash-1214", "deepseek-v4-1-flash-uncensored"}   # alle 1M Kontext
VENICE_DEFAULT = "deepseek-v4-1-flash-1214"

# DeepSeek direkt (eigener Schlüssel von platform.deepseek.com): DeepSeek spricht das Anthropic-Format selbst,
# die CLI geht also ohne Übersetzer direkt hin. Schlüssel in ~/.config/claude-ui/deepseek-api-key (600).
DEEPSEEK_KEY_FILE = KEY_FILE.parent / "deepseek-api-key"
DEEPSEEK_URL = "https://api.deepseek.com/anthropic"
DEEPSEEK_MODELS = {"deepseek-flash", "deepseek-v4-pro"}   # beide 1M Kontext
DEEPSEEK_SMALL = "deepseek-flash"                          # für Hilfsanfragen der CLI (Titel …)

# Weitere kostenlose Optionen, die Pi direkt über die eigene API anspricht (fox_gate.js):
# Groq (OpenAI-Format), Google Gemini (Google-GenAI-Format) und Z.ai (OpenAI-Format, GLM-4.7-Flash).
# Schlüssel jeweils mit Rechten 600.
GROQ_KEY_FILE = KEY_FILE.parent / "groq-api-key"
GROQ_URL = "https://api.groq.com/openai/v1"
GROQ_MODELS = {"openai/gpt-oss-120b": 131072}
GEMINI_KEY_FILE = KEY_FILE.parent / "gemini-api-key"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_MODELS = {"gemini-3.5-flash-lite": 60000}   # 60K statt 1M: der kostenlose Tarif zählt jedes Mal gegen 250K/Minute
# Z.ai (GLM). GLM-4.7-Flash ist im kostenlosen Tarif; Schlüssel in zai-api-key (600). Pi erkennt am
# Basisnamen api.z.ai selbst das Z.ai-Format (Denken, kein store).
ZAI_KEY_FILE = KEY_FILE.parent / "zai-api-key"
ZAI_URL = "https://api.z.ai/api/paas/v4"
ZAI_MODELS = {"glm-4.7-flash": 131072}

# Kilo.ai (Kilo Auto Free). Schlüssel in kilo-api-key (600). Kilo spricht das OpenRouter-Format; Pi hängt
# "chat/completions" an die Basis-URL, darum muss der Pfad /api/openrouter/v1 bereits enthalten sein.
# api.kilo.ai/api/paas/v4 gibt es nicht (liefert eine Vercel-404-HTML-Seite).
KILO_KEY_FILE = KEY_FILE.parent / "kilo-api-key"
KILO_URL = "https://kilo.ai/api/openrouter/v1"
KILO_MODELS = {"kilo-auto/free": 256000}
PI_API_MODELS = {
    **{m: {"name": "Groq", "url": GROQ_URL, "api": "openai-completions", "file": GROQ_KEY_FILE,
           "ctx": ctx, "image": False} for m, ctx in GROQ_MODELS.items()},
    **{m: {"name": "Gemini", "url": GEMINI_URL, "api": "google-generative-ai", "file": GEMINI_KEY_FILE,
           "ctx": ctx, "image": True} for m, ctx in GEMINI_MODELS.items()},
    **{m: {"name": "Z.ai", "url": ZAI_URL, "api": "openai-completions", "file": ZAI_KEY_FILE,
           "ctx": ctx, "image": False} for m, ctx in ZAI_MODELS.items()},
    **{m: {"name": "Kilo.ai", "url": KILO_URL, "api": "openai-completions", "file": KILO_KEY_FILE,
           "ctx": ctx, "image": False} for m, ctx in KILO_MODELS.items()},
}

# OpenCode (offizieller Client, nur er bekommt den kostenlosen Tarif). Schlüssel in opencode-api-key,
# zusätzlich in OpenCodes eigener Anmeldung (~/.local/share/opencode/auth.json), sonst findet die CLI ihn nicht.
OPENCODE_KEY_FILE = KEY_FILE.parent / "opencode-api-key"
OPENCODE_AUTH = Path.home() / ".local" / "share" / "opencode" / "auth.json"
OC_MODELS = {"deepseek-v4.1-flash-free": 200000, "big-pickle": 200000, "mimo-v2.6-flash-free": 200000,
             "iceman-free": 262144, "flint-v1.1-free": 262144, "nemotron-3.5-lightning-free": 262144,
             "hy4-flash-free": 1048576, "muse-ember-1.1-free": 1048576, "nemotron-3.5-super-vl-free": 1048576,
             "crux-alpha-free": 1048576}
OC_DEFAULT = "deepseek-v4.1-flash-free"


def _venice_model(name: str) -> str:
    """Was die CLI schickt -> Venice-Modell (CLI-Hilfsanfragen mit fremden Namen landen beim Standardmodell)."""
    name = venice.strip_suffix(name)
    return name if name in VENICE_MODELS else VENICE_DEFAULT


_proxy: "venice.VeniceProxy | None" = None


def venice_proxy() -> "venice.VeniceProxy":
    global _proxy
    if _proxy is None:
        _proxy = venice.VeniceProxy(read_venice_key, _venice_model)
    return _proxy


def is_qwen(model: str | None) -> bool:
    return bool(model) and model in QWEN_MODELS


def is_venice(model: str | None) -> bool:
    return bool(model) and model in VENICE_MODELS


def is_deepseek(model: str | None) -> bool:
    return bool(model) and model in DEEPSEEK_MODELS


def is_groq(model: str | None) -> bool:
    return bool(model) and model in GROQ_MODELS


def is_gemini(model: str | None) -> bool:
    return bool(model) and model in GEMINI_MODELS


def is_zai(model: str | None) -> bool:
    return bool(model) and model in ZAI_MODELS


def is_kilo(model: str | None) -> bool:
    return bool(model) and model in KILO_MODELS


def pi_api(model: str | None) -> dict | None:
    """Anbieter, den Pi über eine eigene API statt Anthropic-Messages erreicht."""
    return PI_API_MODELS.get(model or "")


def read_pi_api_key(model: str | None) -> str:
    api = pi_api(model)
    return _read(api["file"]) if api else ""


def is_oc(model: str | None) -> bool:
    return bool(model) and model in OC_MODELS


def oc_context(model: str | None) -> int:
    return OC_MODELS.get(model or "", 200000)


def oc_auth() -> bool:
    """Ist OpenCode angemeldet? Maßgeblich ist OpenCodes eigene Anmeldung, nicht unsere Datei."""
    try:
        return bool(json.loads(OPENCODE_AUTH.read_text()).get("opencode", {}).get("key"))
    except (OSError, ValueError, AttributeError):
        return False


def oc_key_info() -> dict:
    return {"has_key": oc_auth()}


def save_oc_key(key: str) -> dict:
    key = "".join(str(key).split())
    if not key.startswith("oc_sk_"):
        return {**oc_key_info(), "error": "Das sieht nicht nach einem OpenCode-Schlüssel aus (beginnt mit oc_sk_)."}
    _write(OPENCODE_KEY_FILE, key)
    try:
        data = json.loads(OPENCODE_AUTH.read_text())
    except (OSError, ValueError):
        data = {}
    data["opencode"] = {"type": "api", "key": key}
    OPENCODE_AUTH.parent.mkdir(parents=True, exist_ok=True)
    OPENCODE_AUTH.write_text(json.dumps(data, indent=2))
    os.chmod(OPENCODE_AUTH, 0o600)
    return oc_key_info()


def delete_oc_key() -> dict:
    _unlink(OPENCODE_KEY_FILE)
    try:
        data = json.loads(OPENCODE_AUTH.read_text())
        data.pop("opencode", None)
        OPENCODE_AUTH.write_text(json.dumps(data, indent=2))
    except (OSError, ValueError):
        pass
    return oc_key_info()


def cli_model(model: str | None) -> str | None:
    """Modellname, wie ihn die Claude-CLI bekommt ([1m] = 1M Kontext; der Übersetzer schneidet es wieder ab)."""
    return model + "[1m]" if is_venice(model) else model


def _read(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def _info(path: Path) -> dict:
    k = _read(path)
    return {"has_key": bool(k), "hint": ("…" + k[-4:]) if len(k) >= 8 else ""}


def _write(path: Path, key: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key + "\n")
    os.replace(tmp, path)


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def read_key() -> str:
    return _read(KEY_FILE)


def key_info() -> dict:
    return _info(KEY_FILE)


def save_key(key: str) -> dict:
    key = "".join(str(key).split())
    if not key.startswith("sk-ant-") or len(key) < 30:
        return {**key_info(), "error": "Das sieht nicht nach einem Anthropic-API-Schlüssel aus (beginnt mit sk-ant-)."}
    _write(KEY_FILE, key)
    return key_info()


def delete_key() -> dict:
    _unlink(KEY_FILE)
    return key_info()


def read_venice_key() -> str:
    return _read(VENICE_KEY_FILE)


def venice_key_info() -> dict:
    return _info(VENICE_KEY_FILE)


def save_venice_key(key: str) -> dict:
    key = "".join(str(key).split())
    if key.startswith("sk-ant-"):
        return {**venice_key_info(), "error": "Das ist ein Anthropic-Schlüssel – der gehört oben zu „Claude-Zugang“."}
    if len(key) < 20 or not key.isascii():
        return {**venice_key_info(), "error": "Das sieht nicht nach einem Venice-API-Schlüssel aus (VENICE_INFERENCE_KEY_…)."}
    _write(VENICE_KEY_FILE, key)
    return venice_key_info()


def delete_venice_key() -> dict:
    _unlink(VENICE_KEY_FILE)
    return venice_key_info()


def read_deepseek_key() -> str:
    return _read(DEEPSEEK_KEY_FILE)


def deepseek_key_info() -> dict:
    return _info(DEEPSEEK_KEY_FILE)


def save_deepseek_key(key: str) -> dict:
    key = "".join(str(key).split())
    if key.startswith("sk-ant-"):
        return {**deepseek_key_info(), "error": "Das ist ein Anthropic-Schlüssel – der gehört oben zu „Claude-Zugang“."}
    if key.upper().startswith("VENICE"):
        return {**deepseek_key_info(), "error": "Das ist ein Venice-Schlüssel – der gehört zu „DeepSeek (Venice)“."}
    if not key.startswith("sk-") or len(key) < 20 or not key.isascii():
        return {**deepseek_key_info(), "error": "Das sieht nicht nach einem DeepSeek-API-Schlüssel aus (beginnt mit sk-)."}
    _write(DEEPSEEK_KEY_FILE, key)
    return deepseek_key_info()


def delete_deepseek_key() -> dict:
    _unlink(DEEPSEEK_KEY_FILE)
    return deepseek_key_info()


def read_groq_key() -> str:
    return _read(GROQ_KEY_FILE)


def groq_key_info() -> dict:
    return _info(GROQ_KEY_FILE)


def save_groq_key(key: str) -> dict:
    key = "".join(str(key).split())
    if key.startswith("sk-ant-"):
        return {**groq_key_info(), "error": "Das ist ein Anthropic-Schlüssel – der gehört oben zu „Claude-Zugang“."}
    if not key.startswith("gsk_") or len(key) < 20 or not key.isascii():
        return {**groq_key_info(), "error": "Das sieht nicht nach einem Groq-API-Schlüssel aus (beginnt mit gsk_)."}
    _write(GROQ_KEY_FILE, key)
    return groq_key_info()


def delete_groq_key() -> dict:
    _unlink(GROQ_KEY_FILE)
    return groq_key_info()


# Zwei Schlüsselformen von Google: die alten Cloud-Schlüssel (AIza…) und die in AI Studio erzeugten
# (AQ.Ab…). Beide gehen als x-goog-api-key an generativelanguage.googleapis.com.
def _gemini_key_ok(key: str) -> bool:
    return key.startswith(("AIza", "AQ.")) and len(key) >= 20 and key.isascii()


def read_gemini_key() -> str:
    return _read(GEMINI_KEY_FILE)


def gemini_key_info() -> dict:
    return _info(GEMINI_KEY_FILE)


def save_gemini_key(key: str) -> dict:
    key = "".join(str(key).split())
    if key.startswith("sk-ant-"):
        return {**gemini_key_info(), "error": "Das ist ein Anthropic-Schlüssel – der gehört oben zu „Claude-Zugang“."}
    if not _gemini_key_ok(key):
        return {**gemini_key_info(), "error": "Das sieht nicht nach einem Gemini-API-Schlüssel aus (beginnt mit AIza oder AQ.Ab)."}
    _write(GEMINI_KEY_FILE, key)
    return gemini_key_info()


def delete_gemini_key() -> dict:
    _unlink(GEMINI_KEY_FILE)
    return gemini_key_info()


# Z.ai-Schlüssel haben die Form <32 Hexzeichen>.<16 Zeichen>.
def _zai_key_ok(key: str) -> bool:
    a, _, b = key.partition(".")
    return len(a) >= 16 and len(b) >= 8 and key.isascii() and key.isprintable()


def read_zai_key() -> str:
    return _read(ZAI_KEY_FILE)


def zai_key_info() -> dict:
    return _info(ZAI_KEY_FILE)


def save_zai_key(key: str) -> dict:
    key = "".join(str(key).split())
    if key.startswith("sk-ant-"):
        return {**zai_key_info(), "error": "Das ist ein Anthropic-Schlüssel – der gehört oben zu „Claude-Zugang“."}
    if not _zai_key_ok(key):
        return {**zai_key_info(), "error": "Das sieht nicht nach einem Z.ai-Schlüssel aus (zwei Teile mit Punkt, z. B. 1a2b….x3y4…)."}
    _write(ZAI_KEY_FILE, key)
    return zai_key_info()


def delete_zai_key() -> dict:
    _unlink(ZAI_KEY_FILE)
    return zai_key_info()


def read_kilo_key() -> str:
    return _read(KILO_KEY_FILE)


def kilo_key_info() -> dict:
    return _info(KILO_KEY_FILE)


def save_kilo_key(key: str) -> dict:
    key = "".join(str(key).split())
    if key.startswith("sk-ant-"):
        return {**kilo_key_info(), "error": "Das ist ein Anthropic-Schlüssel – der gehört oben zu „Claude-Zugang“."}
    if len(key) < 20 or not key.isascii() or not key.isprintable():
        return {**kilo_key_info(), "error": "Das sieht nicht nach einem Kilo-API-Schlüssel aus (langer Buchstaben-Zahlen-String)."}
    _write(KILO_KEY_FILE, key)
    return kilo_key_info()


def delete_kilo_key() -> dict:
    _unlink(KILO_KEY_FILE)
    return kilo_key_info()


def missing_key(model: str | None, auth: str) -> str:
    """Fehlermeldung, wenn für die gewählte Art kein Schlüssel da ist, sonst ''."""
    api = pi_api(model)
    if api:
        return "" if _read(api["file"]) else f"Kein {api['name']}-API-Schlüssel gespeichert – in den Einstellungen unter „{api['name']}“ eintragen"
    if is_oc(model):
        return "" if oc_auth() else "Kein OpenCode-Schlüssel gespeichert – in den Einstellungen unter „OpenCode“ eintragen"
    if is_venice(model):
        return "" if read_venice_key() else "Kein Venice-API-Schlüssel gespeichert – in den Einstellungen unter „DeepSeek (Venice)“ eintragen"
    if is_deepseek(model):
        return "" if read_deepseek_key() else "Kein DeepSeek-API-Schlüssel gespeichert – in den Einstellungen unter „DeepSeek (direkt)“ eintragen"
    if is_kilo(model):
        return "" if read_kilo_key() else "Kein Kilo-API-Schlüssel gespeichert – in den Einstellungen unter „Kilo.ai“ eintragen"
    if auth == "api" and not is_qwen(model) and not read_key():
        return "Kein API-Schlüssel gespeichert – in den Einstellungen eintragen oder auf „Abo“ stellen"
    return ""


def env_for(model: str | None, auth: str) -> dict:
    """Umgebung für die Claude-CLI. Leere Werte heben geerbte Variablen auf.

    Der Schlüssel steht nur dann hier, wenn ``FOX_ENV_KEY=1`` gesetzt ist; sonst kommt er über
    ``cli_settings`` (apiKeyHelper) und Befehle, die eine Sitzung startet, erben ihn nicht."""
    if is_venice(model):
        full = cli_model(model)
        px = venice_proxy()
        env = {"ANTHROPIC_BASE_URL": px.base_url, "ANTHROPIC_MODEL": full,
               "CLAUDE_CODE_SUBAGENT_MODEL": full, "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "786432",
               "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
        for size in ("OPUS", "SONNET", "HAIKU", "FABLE"):
            env[f"ANTHROPIC_DEFAULT_{size}_MODEL"] = full
    elif pi_api(model):   # Groq, Gemini und Z.ai laufen nur über Pi (pi_client.fox_env)
        env = {}
    elif is_deepseek(model):
        env = {"ANTHROPIC_BASE_URL": DEEPSEEK_URL,
               "CLAUDE_CODE_SUBAGENT_MODEL": model, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
               "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "1000000", "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "786432"}
        for size in ("OPUS", "SONNET", "FABLE"):
            env[f"ANTHROPIC_DEFAULT_{size}_MODEL"] = model
        env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = DEEPSEEK_SMALL
    elif is_qwen(model):
        ctx = QWEN_MODELS[model]
        env = {"ANTHROPIC_BASE_URL": QWEN_URL,
               "CLAUDE_CODE_SUBAGENT_MODEL": model, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
               "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(ctx), "CLAUDE_CODE_AUTO_COMPACT_WINDOW": str(ctx),
               "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "16384"}
        for size in ("OPUS", "SONNET", "HAIKU", "FABLE"):
            env[f"ANTHROPIC_DEFAULT_{size}_MODEL"] = model
    else:
        # Claude: nichts Leeres setzen (leere Werte könnten als „gesetzt“ gelten); die App erbt keine ANTHROPIC_*-Variablen
        env = {}
    if not cli_settings(model, auth):   # Schlüssel doch über die Umgebung (Rückfall)
        keyvar = "ANTHROPIC_API_KEY" if (is_deepseek(model) or auth == "api") else "ANTHROPIC_AUTH_TOKEN"
        wert = auth_value(model, auth)
        if wert and (is_venice(model) or is_deepseek(model) or is_qwen(model) or not (pi_api(model) or is_oc(model))):
            env[keyvar] = wert
    return env


def _secret_file(model: str | None, auth: str) -> Path | None:
    """Datei mit dem Schlüssel, der für diese Wahl gebraucht wird (None: kein Geheimnis nötig)."""
    if is_venice(model):
        venice_proxy().ensure()        # legt das Token ab
        return venice.TOKEN_FILE
    if is_deepseek(model):
        return DEEPSEEK_KEY_FILE
    if is_qwen(model):
        return STRATA_KEY
    if pi_api(model) or is_oc(model):
        return None                   # läuft nicht über die Claude-CLI
    return KEY_FILE if auth == "api" else None


def cli_settings(model: str | None, auth: str) -> str | None:
    """--settings-JSON, das den Schlüssel per apiKeyHelper liefert (höchste Priorität, nicht in der Umgebung).

    Befehle, die eine Sitzung startet, erben die Umgebung des Clients; so sehen sie den Schlüssel nicht.
    ``FOX_ENV_KEY=1`` schaltet auf die alte Weitergabe über die Umgebung zurück."""
    if os.environ.get("FOX_ENV_KEY"):
        return None
    datei = _secret_file(model, auth)
    if datei is None or not _read(datei):
        return None
    return json.dumps({"apiKeyHelper": "cat " + shlex.quote(str(datei))})


def secret_for(model: str | None, auth: str) -> str:
    """Schlusswert für den Pi-Unterbau: dort geht er über die Umgebung, fox_gate.js räumt sie für Befehle auf."""
    datei = _secret_file(model, auth)
    return _read(datei) if datei else ""


def auth_value(model: str | None, auth: str) -> str:
    """Was der Client als Anmeldung mitschickt: bei Venice das Proxy-Token, sonst der Schlüssel selbst."""
    if is_venice(model):
        return venice_proxy().token
    return secret_for(model, auth)


def signature(model: str | None, auth: str) -> str:
    """Ändert sich, wenn eine offene Verbindung neu aufgebaut werden muss."""
    if is_oc(model):
        return "oc:" + str(model)
    if is_qwen(model):
        return "qwen:" + model
    if is_venice(model):
        return "venice"
    if is_deepseek(model):
        return "deepseek:" + model
    if pi_api(model):
        return "fox:" + str(model)
    return "claude:" + auth


def qwen_status() -> dict:
    try:
        r = subprocess.run(["python3", "-I", str(QWEN_CTL), "status"], capture_output=True, text=True, timeout=10)
        d = json.loads(r.stdout or "{}")
    except Exception:
        d = {}
    return {"preset": d.get("preset", ""), "state": d.get("state", ""), "vision": bool(d.get("vision", True))}


def set_vision(on: bool) -> int:
    """Merkt die Wahl und startet das laufende Qwen-Modell neu (~30 s)."""
    r = subprocess.run(["python3", "-I", str(QWEN_CTL), "vision", "on" if on else "off"], capture_output=True, timeout=900)
    return r.returncode

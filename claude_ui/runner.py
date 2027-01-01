"""Hält pro offener Sitzung einen ClaudeSDKClient; Rückfragen, Stopp, Modell und Modus."""
import asyncio
import base64
import binascii
import dataclasses
import json
import os
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Callable

from claude_agent_sdk import ClaudeSDKClient
from claude_agent_sdk.types import (AssistantMessage, ClaudeAgentOptions, PermissionResultAllow,
                                    PermissionResultDeny, PermissionRuleValue, PermissionUpdate, ResultMessage,
                                    StreamEvent, UserMessage)

from .events import to_events, tool_summary
from .limits import LimitTracker, context_state
from . import costs, guard, opencode_client, pi_client, provider

CLI_PATH = os.path.expanduser("~/.local/bin/claude")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
CLI_SEARCH = [str(Path.home() / ".local/bin"), str(Path.home() / ".npm-global/bin"), "/home/linuxbrew/.linuxbrew/bin",
              "/usr/local/bin", "/usr/bin"]
UPLOADS = Path.home() / ".cache" / "claude-ui" / "uploads"
IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
BACKUPS = Path.home() / ".cache" / "claude-ui" / "backups"   # Fassungen vor Änderungen im Automatikmodus
AUFBEWAHRUNG = 14                # Tage, so lange bleiben Sicherungen und hochgeladene Dateien
ALLOW_FILE = Path.home() / ".config" / "claude-ui" / "always-allow.json"   # dauerhaft freigegebene Befehle und Dateien
FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
MAX_INLINE_IMAGE = 3_700_000  # Bytes; größere Bilder liest Claude über den Pfad


def find_cli() -> str:
    """Claude-Code-CLI: fester Ort zuerst, dann im Suchpfad (auch per npm installiert)."""
    if os.access(CLI_PATH, os.X_OK):
        return CLI_PATH
    return shutil.which("claude", path=os.pathsep.join([os.environ.get("PATH", "")] + CLI_SEARCH)) or CLI_PATH


def aufraeumen(now: float | None = None, tage: int = AUFBEWAHRUNG) -> int:
    """Alte Sicherungen und Uploads löschen (älter als ``tage``); liefert die Zahl der entfernten Einträge."""
    jetzt, weg = (time.time() if now is None else now), 0
    for ordner in (BACKUPS, UPLOADS):
        try:
            eintraege = list(ordner.rglob("*"))
        except OSError:
            continue
        for p in eintraege:
            try:
                if p.is_file() and jetzt - p.stat().st_mtime > tage * 86400:
                    p.unlink()
                    weg += 1
            except OSError:
                continue
    for ordner in (BACKUPS, UPLOADS):   # leer gewordene Unterordner mitnehmen
        try:
            for d in sorted((p for p in ordner.rglob("*") if p.is_dir()), reverse=True):
                if not any(d.iterdir()):
                    d.rmdir()
        except OSError:
            pass
    return weg


def _allowed() -> dict:
    try:
        d = json.loads(ALLOW_FILE.read_text())
        return {str(k): [str(x) for x in v] for k, v in d.items() if isinstance(v, list)}
    except (OSError, ValueError, AttributeError):
        return {}


def _norm(cmd: str) -> str:
    return re.sub(r"\s+", " ", cmd).strip()


def _file_of(inp: dict) -> str:
    """Pfad einer Datei-Bearbeitung, einheitlich geschrieben."""
    inp = inp if isinstance(inp, dict) else {}
    p = str(inp.get("file_path") or inp.get("notebook_path") or "").strip()
    return os.path.normpath(os.path.expanduser(p)) if p else ""


def _head(cmd: str) -> str:
    """Kopfteil eines Skriptbefehls bis zum Heredoc-Marker (leer, wenn kein Skript)."""
    m = re.search(r"<<-?\s*['\"]?\w+['\"]?", cmd)
    return _norm(cmd[:m.end()]) if m else ""


def is_allowed(tool: str, inp: dict) -> bool:
    """In der Automatik dauerhaft freigegeben (Befehl oder Datei)?"""
    if tool == "Bash":
        cmd = _norm(str((inp or {}).get("command", "")))
        if not cmd:
            return False
        fest = _allowed().get("Bash", [])
        if cmd in [_norm(c) for c in fest]:
            return True
        kopf = _head(cmd)                # Skripte: gleicher Aufruf, anderer Inhalt
        return bool(kopf) and kopf != cmd and kopf in [_head(_norm(c)) for c in fest]
    if tool in FILE_TOOLS:
        p = _file_of(inp)
        return bool(p) and p in _allowed().get("Datei", [])
    return False


def remember_allowed(tool: str, inp: dict) -> None:
    """Dauerhaft freigeben (überlebt Neustarts und neue Sitzungen): Befehl oder Datei."""
    if tool == "Bash":
        eintrag, art = _norm(str((inp or {}).get("command", ""))), "Bash"
    elif tool in FILE_TOOLS:
        eintrag, art = _file_of(inp), "Datei"
    else:
        return
    if not eintrag:
        return
    d = _allowed()
    liste = d.setdefault(art, [])
    if eintrag in liste:
        return
    liste.append(eintrag)
    try:
        ALLOW_FILE.parent.mkdir(parents=True, exist_ok=True)
        ALLOW_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=2))
    except OSError:
        pass


def build_message(text: str, attachments: list[dict]) -> dict:
    """Nutzer-Nachricht mit Anhängen: Bilder direkt als Bild, alles wird außerdem gespeichert und der Pfad genannt."""
    folder = UPLOADS / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    blocks, notes = [], []
    for a in attachments:
        if a.get("path"):   # gewählt oder hineingezogen: liegt schon auf dem Rechner, nur den Pfad nennen
            path = Path(str(a["path"]))
            if path.is_dir():
                notes.append(f"- Ordner {path.name or path}: {path}")
                continue
            mime = str(a.get("mime") or "")
            try:
                if mime in IMAGE_TYPES and path.stat().st_size <= MAX_INLINE_IMAGE:
                    blocks.append({"type": "image", "source": {"type": "base64", "media_type": mime,
                                                               "data": base64.b64encode(path.read_bytes()).decode()}})
                    notes.append(f"- Bild {path.name}: {path}")
                else:
                    path.stat()
                    notes.append(f"- Datei {path.name}: {path}")
            except OSError:
                notes.append(f"- Datei {path.name}: nicht lesbar ({path})")
            continue
        try:
            raw = base64.b64decode(str(a.get("data", "")), validate=True)
        except (binascii.Error, ValueError):
            continue
        name = Path(str(a.get("name") or "datei")).name.strip() or "datei"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_bytes(raw)
        mime = str(a.get("mime") or "")
        if mime in IMAGE_TYPES and len(raw) <= MAX_INLINE_IMAGE:
            blocks.append({"type": "image", "source": {"type": "base64", "media_type": mime,
                                                       "data": base64.b64encode(raw).decode()}})
            notes.append(f"- Bild {name}: {path}")
        else:
            notes.append(f"- Datei {name}: {path}")
    body = text
    if notes:
        body = (text + "\n\n" if text else "") + "Angehängt (liegt unter):\n" + "\n".join(notes)
    blocks.append({"type": "text", "text": body})
    return {"type": "user", "message": {"role": "user", "content": blocks}, "parent_tool_use_id": None}


def ask_answer_input(inp: dict, answers: dict | None) -> dict:
    """Eingabe für AskUserQuestion mit den gewählten Antworten (Frage-Text -> Antwort-Text)."""
    return {**inp, "answers": dict(answers or {})}


def backup(path: str, cwd: str) -> bool:
    """Kopie einer Datei, bevor der Automatikmodus sie ändern lässt; False, wenn das nicht ging."""
    src = Path(os.path.expanduser(path))
    src = src if src.is_absolute() else Path(cwd or Path.home()) / src
    if not src.exists():
        return True
    try:
        ziel = BACKUPS / time.strftime("%Y-%m-%d")
        ziel.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, ziel / f"{time.strftime('%H%M%S')}-{uuid.uuid4().hex[:4]}-{src.name}")
        return True
    except OSError:
        return False


def session_rules(tool: str, suggestions) -> list:
    """Nur Regeln, nur für diese Sitzung: nichts wird dauerhaft gespeichert, kein Moduswechsel."""
    out = [dataclasses.replace(u, destination="session") for u in (suggestions or [])
           if isinstance(u, PermissionUpdate) and u.type == "addRules"]
    if not out:
        out = [PermissionUpdate(type="addRules", rules=[PermissionRuleValue(tool_name=tool)], behavior="allow",
                                destination="session")]
    return out


class Runner:
    def __init__(self, emit: Callable[[dict], None], client_factory=ClaudeSDKClient, cli_path: str = CLI_PATH,
                 pi_factory=pi_client.PiClient, oc_factory=opencode_client.OpencodeClient):
        self.pi_factory = pi_factory
        self.oc_factory = oc_factory
        self.harness = "claude"                   # für neue Sitzungen: "claude", "pi" oder "oc" (OpenCode)
        self.harness_of: dict[str, str] = {}      # Sitzung -> womit sie läuft; bleibt fest
        self.emit = emit
        self.factory = client_factory
        self.cli_path = cli_path
        self.clients: dict[str, object] = {}
        self.readers: dict[str, asyncio.Task] = {}
        self.pending: dict[str, dict[str, tuple]] = {}
        self.states: dict[str, str] = {}
        self.model: str | None = None
        self.mode: str = "default"
        self.project_free = False                 # in der Automatik: im Projekt ohne Nachfrage
        self.effort: str | None = None
        self.auth: str = "abo"            # "abo" (claude.ai-Anmeldung) oder "api" (eigener Schlüssel)
        self.sigs: dict[str, str] = {}    # Schlüssel -> Verbindungsart, mit der der Client gestartet wurde
        self.limits = LimitTracker()
        self.cwds: dict[str, str] = {}
        self.moved: set[str] = set()              # Sitzungen, in denen der Arbeitsordner gewechselt wurde
        self.used: dict[str, dict | None] = {}    # letzter Tokenstand der CLI je Sitzung
        self.last_msg: dict[str, str] = {}        # letzte Antwort (uuid), daran hängt die Kostenzeile

    def signature(self, key: str | None = None) -> str:
        if key and self.harness_of.get(key) == "pi":
            return "pi:" + str(self.model or "")
        if key and self.harness_of.get(key) == "oc":
            return "oc:" + str(self.model or "")
        return provider.signature(self.model, self.auth)

    def stale(self, key: str) -> bool:
        """Offene Verbindung passt nicht mehr zur gewählten Art (Claude/Qwen, Abo/API)."""
        return key in self.clients and self.sigs.get(key) != self.signature(key)

    def _status(self, key, state):
        self.states[key] = state
        self.emit({"type": "status", "key": key, "state": state})

    def _callback(self, key):
        async def can_use_tool(tool, inp, context):
            reason = ""
            if self.mode == "auto":
                cwd = self.cwds.get(key, "")
                reason = "" if is_allowed(tool, inp) else guard.auto_reason(tool, inp, cwd, self.project_free, key in self.moved)
                ziel = inp.get("file_path") or inp.get("notebook_path")
                if not reason and tool != "Read" and ziel and not await asyncio.to_thread(backup, str(ziel), cwd):
                    reason = "vorherige Fassung ließ sich nicht sichern"
                if not reason:
                    return PermissionResultAllow()
            rid = uuid.uuid4().hex
            fut = asyncio.get_running_loop().create_future()
            self.pending.setdefault(key, {})[rid] = (fut, tool, inp, context)
            self._status(key, "waiting")
            self.emit({"type": "permission_request", "key": key, "request_id": rid, "tool": tool,
                       "input": inp, "summary": tool_summary(tool, inp), "reason": reason})
            try:
                return await fut
            finally:
                self.pending.get(key, {}).pop(rid, None)
                if self.states.get(key) == "waiting" and not self.pending.get(key):
                    self._status(key, "working")
        return can_use_tool

    async def open(self, key: str, session_id: str | None, cwd: str) -> bool:
        sid_ = str(session_id or "")
        harness = self.harness_of.setdefault(key, "pi" if sid_.startswith("pi-") else "oc" if sid_.startswith("oc-") else "claude" if session_id else self.harness)
        cli = self.cli_path if os.access(self.cli_path, os.X_OK) else find_cli()   # auch per npm installierte CLI finden
        opts = ClaudeAgentOptions(resume=session_id, cwd=cwd, cli_path=cli,
                                  setting_sources=["user", "project", "local"], include_partial_messages=True,
                                  can_use_tool=self._callback(key), model=provider.cli_model(self.model) if harness == "claude" else self.model, permission_mode=self.cli_mode(),
                                  effort=self.effort, env=provider.env_for(self.model, self.auth) if harness == "claude" else {},
                                  settings=provider.cli_settings(self.model, self.auth) if harness == "claude" else None,
                                  max_buffer_size=64 * 1024 * 1024)   # Bilder/Screenshots als Werkzeug-Ergebnis sind schnell > 1 MB
        own = (pi_client.missing(self.model) if harness == "pi" else
               opencode_client.missing(self.model) if harness == "oc" else
               "Dieses Modell läuft nur mit Pi Agent – bitte unten rechts „Pi Agent“ wählen" if provider.pi_api(self.model) else "")
        missing = own or provider.missing_key(self.model, self.auth)
        if missing:
            self.emit({"type": "error", "key": key, "message": missing})
            return False
        client = (self.pi_factory if harness == "pi" else self.oc_factory if harness == "oc" else self.factory)(options=opts)
        try:
            await client.connect()
        except Exception as e:
            self.emit({"type": "error", "key": key, "message": str(e)})
            self._status(key, "idle")
            return False
        self.clients[key] = client
        self.sigs[key] = self.signature(key)
        self.cwds[key] = cwd
        self.moved.discard(key)
        # Bei fortgesetzten Sitzungen kann der erste Stand alte Runden enthalten: dann zählt nur die gemeldete Runde
        self.used[key] = None if session_id else {}
        self._status(key, "idle")
        # Ab jetzt wird alles gelesen, was die CLI schickt – auch Runden, die sie selbst startet
        # (z. B. Meldungen von Hintergrundbefehlen). Sonst bleiben deren Nachrichten im SDK-Puffer
        # liegen, beenden die nächste Antwort vorzeitig, und ist der Puffer voll, kommen auch
        # keine Rückfragen mehr an.
        self.readers[key] = asyncio.get_running_loop().create_task(self._read(key, client))
        try:  # Kontextgröße gleich zeigen, nicht erst nach der nächsten Antwort
            self.emit({"type": "context", "key": key, **context_state(await client.get_context_usage())})
        except Exception:
            pass
        return True

    async def _read(self, key: str, client) -> None:
        """Liest dauerhaft; der Status folgt dem, was wirklich ankommt."""
        try:
            async for msg in client.receive_messages():
                if isinstance(msg, (AssistantMessage, UserMessage, StreamEvent)) and self.states.get(key) == "idle":
                    self._status(key, "working")
                if isinstance(msg, AssistantMessage):
                    if msg.uuid and not msg.parent_tool_use_id:
                        self.last_msg[key] = msg.uuid
                    if any(guard.changes_dir(str((getattr(b, "input", None) or {}).get("command", ""))) for b in msg.content):
                        self.moved.add(key)
                for ev in to_events(msg, key):
                    self.emit(ev)
                    if ev["type"] == "rate_limit":
                        self.emit({"type": "limits", **self.limits.update(ev["info"])})
                if isinstance(msg, ResultMessage):
                    self._turn_tokens(key, msg)
                    try:
                        self.emit({"type": "context", "key": key, **context_state(await client.get_context_usage())})
                    except Exception:
                        pass
                    self._status(key, "idle")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.emit({"type": "error", "key": key, "message": str(e)})
        if self.clients.get(key) is client:  # Verbindung ist weg: beim nächsten Senden neu verbinden
            self.clients.pop(key, None)
            self.readers.pop(key, None)
            for fut, *_ in list(self.pending.get(key, {}).values()):
                if not fut.done():
                    fut.set_result(PermissionResultDeny(message="Verbindung beendet", interrupt=True))
            self._status(key, "idle")
            self.emit({"type": "disconnected", "key": key})

    def _turn_tokens(self, key: str, msg) -> None:
        """Verbrauch dieser Runde melden, nur bei DeepSeek und Venice (dort wird nach Tokens bezahlt)."""
        if not (provider.is_venice(self.model) or provider.is_deepseek(self.model)):
            return
        now, before = msg.model_usage, self.used.get(key)
        if now and before is not None:
            tokens = costs.turn_tokens(now, before)
        else:
            tokens = costs.turn_tokens(costs.from_usage(self.model, msg.usage), {})
        self.used[key] = now or before
        if tokens:
            self.emit({"type": "turn_tokens", "key": key, "msg": self.last_msg.get(key, ""), "tokens": tokens})

    async def send(self, key: str, text: str, attachments: list[dict] | None = None) -> None:
        """Schickt nur ab; die Antwort kommt über den Dauer-Leser."""
        client = self.clients.get(key)
        if client is None:
            self.emit({"type": "error", "key": key, "message": "Sitzung ist nicht verbunden"})
            return
        if self.states.get(key) in ("working", "waiting"):
            self.emit({"type": "error", "key": key, "message": "Claude arbeitet noch – bitte warten oder stoppen"})
            return
        self._status(key, "working")
        try:
            if attachments:
                msg = await asyncio.to_thread(build_message, text, attachments)

                async def one():
                    yield msg
                await client.query(one())
            else:
                await client.query(text)
        except Exception as e:
            self.emit({"type": "error", "key": key, "message": str(e)})
            self._status(key, "idle")

    async def answer(self, key: str, request_id: str, decision: str, answers: dict | None = None) -> None:
        entry = self.pending.get(key, {}).get(request_id)
        if not entry:
            return
        fut, tool, inp, context = entry
        if fut.done():
            return
        if decision == "deny":
            fut.set_result(PermissionResultDeny(message="Vom Nutzer abgelehnt"))
        elif tool == "AskUserQuestion":
            fut.set_result(PermissionResultAllow(updated_input=ask_answer_input(inp, answers)))
        elif decision == "allow_always":
            remember_allowed(tool, inp)
            fut.set_result(PermissionResultAllow())
        elif decision == "allow_session":
            fut.set_result(PermissionResultAllow(updated_permissions=session_rules(tool, context.suggestions)))
        else:
            fut.set_result(PermissionResultAllow())

    async def stop(self, key: str) -> None:
        for fut, *_ in list(self.pending.get(key, {}).values()):
            if not fut.done():
                fut.set_result(PermissionResultDeny(message="Vom Nutzer gestoppt", interrupt=True))
        client = self.clients.get(key)
        if client is not None:
            try:
                await client.interrupt()
            except Exception:
                pass

    async def stop_all(self, timeout: float = 5.0) -> None:
        keys = [k for k, s in self.states.items() if s in ("working", "waiting")]
        try:
            await asyncio.wait_for(asyncio.gather(*(self.stop(k) for k in keys)), timeout)
        except asyncio.TimeoutError:
            pass
        for c in list(self.clients.values()):
            try:
                await asyncio.wait_for(c.disconnect(), 2)
            except Exception:
                pass

    async def close(self, key: str) -> None:
        c = self.clients.pop(key, None)
        self.sigs.pop(key, None)
        reader = self.readers.pop(key, None)
        if c is not None:
            try:
                await c.disconnect()
            except Exception:
                pass
        if reader is not None:
            reader.cancel()

    async def set_model(self, model: str) -> None:
        before = self.signature()
        self.model = model or None
        if self.signature() != before:
            return   # Wechsel Claude <-> Qwen: neue Umgebung nötig, die Brücke verbindet neu
        for c in list(self.clients.values()):
            try:
                await c.set_model(provider.cli_model(self.model))
            except Exception:
                pass

    def cli_mode(self) -> str:
        """Den Automatikmodus kennt nur die App: die CLI fragt weiter, beantwortet wird hier."""
        return "default" if self.mode == "auto" else self.mode

    async def set_mode(self, mode: str) -> None:
        if mode not in ("default", "acceptEdits", "plan", "auto"):
            return
        self.mode = mode
        for c in list(self.clients.values()):
            try:
                await c.set_permission_mode(self.cli_mode())
            except Exception:
                pass

    async def set_project_free(self, on: bool) -> None:
        """Nur im Automatikmodus wirksam: Befehle, die nachweislich im Arbeitsordner bleiben, laufen ohne Nachfrage."""
        self.project_free = bool(on)

    async def set_effort(self, effort: str) -> None:
        """Gilt ab der nächsten Verbindung (die CLI kennt keinen Wechsel im laufenden Betrieb)."""
        if not effort:
            self.effort = None
        elif effort in EFFORTS:
            self.effort = effort

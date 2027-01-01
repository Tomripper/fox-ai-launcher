"""OpenCode als dritter Unterbau: je Nachricht ein `opencode run --format json`.

OpenCode spricht seine eigene API, die Oberfläche erwartet Nachrichten wie vom Claude Agent SDK.
Diese Brücke startet den offiziellen Client (nur er bekommt den kostenlosen Tarif), liest seine
JSON-Ereignisse und übersetzt sie in Text-, Denk-, Werkzeug- und Ergebnis-Nachrichten.

Grenzen dieser Fassung: Werkzeuge werden mit `--auto` freigegeben (keine Rückfragen), Sitzungen
liegen in OpenCodes eigenem Speicher und werden über `-s` fortgesetzt.
"""
import asyncio
import json
import os
import shutil
import sqlite3
import uuid
from pathlib import Path

from claude_agent_sdk.types import (AssistantMessage, ResultMessage, StreamEvent, SystemMessage,
                                    TextBlock, ThinkingBlock, ToolResultBlock, ToolUseBlock, UserMessage)

from . import provider
from .events import tool_result_event, tool_summary

DB = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
SEARCH = [str(Path.home() / ".local/bin"), str(Path.home() / ".npm-global/bin"),
          str(Path.home() / ".local/share/pi-node" / "current" / "bin"), "/usr/local/bin"]

# OpenCode-Werkzeug -> Name in der Oberfläche, samt Eingabe-Umschlüsselung
TOOLS = {"read": "Read", "write": "Write", "edit": "Edit", "patch": "Edit", "bash": "Bash", "grep": "Grep",
         "glob": "Glob", "list": "LS", "webfetch": "WebFetch", "todo": "TodoWrite", "task": "Task"}
KEYS = {"filePath": "file_path", "path": "file_path", "newString": "new_string", "oldString": "old_string",
        "contents": "content"}


def search_path() -> str:
    return os_path() + ":" + ":".join(SEARCH)


def os_path() -> str:
    import os
    return os.environ.get("PATH", "")


def find_opencode() -> str | None:
    return shutil.which("opencode", path=search_path())


def tool(name: str, args) -> tuple[str, dict]:
    inp = dict(args) if isinstance(args, dict) else {}
    for old, new in KEYS.items():
        if old in inp:
            inp[new] = inp.pop(old)
    return TOOLS.get(name, name), inp


def blocks_of(text: str | None = None, thinking: str | None = None, call: tuple | None = None) -> list:
    out = []
    if thinking:
        out.append(ThinkingBlock(thinking=thinking, signature=""))
    if text:
        out.append(TextBlock(text=text))
    if call:
        ident, name, inp = call
        out.append(ToolUseBlock(id=ident, name=name, input=inp))
    return out


class OpencodeClient:
    """Gleiche Schnittstelle wie PiClient, dahinter `opencode run --format json`."""

    def __init__(self, options):
        self.o = options
        self.model = options.model or ""
        self.sid = options.resume or "oc-" + uuid.uuid4().hex
        self.proc = None
        self.out: asyncio.Queue = asyncio.Queue()
        self.tasks: set[asyncio.Task] = set()
        self.texts: dict[str, str] = {}
        self.thoughts: dict[str, str] = {}
        self.calls: dict[str, tuple] = {}
        self.total: dict[str, dict] = {}
        self.turn = self._new_turn()
        self.err = ""
        self.tokens = 0
        self.fresh = not options.resume     # neue Sitzung: echte Kennung kommt erst vom Client
        self.announced = False

    @staticmethod
    def _new_turn() -> dict:
        return {"u": {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
                "err": "", "n": 0}

    # --- Verbindung --------------------------------------------------------------------
    def command(self, text: str, files: list[str]) -> list[str]:
        bin_ = find_opencode() or "opencode"
        cmd = [bin_, "run", "--format", "json", "--auto", "-m", "opencode/" + self.model]
        if not self.fresh:
            cmd += ["-s", self.sid[3:]]
        if self.o.effort:
            cmd += ["--variant", self.o.effort]
        for f in files:
            cmd += ["-f", f]
        cmd.append(text)
        return cmd

    async def connect(self):
        if not find_opencode():
            raise RuntimeError("OpenCode ist nicht installiert (npm install -g opencode-ai)")
        if not provider.oc_auth():
            raise RuntimeError("OpenCode hat keine Anmeldung – „opencode auth login“ oder Schlüssel in den Einstellungen eintragen")
        self.out.put_nowait(SystemMessage(subtype="init", data={"session_id": self.sid, "model": self.model}))

    def _spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)

    # --- Ereignisse ---------------------------------------------------------------------
    def _messages(self, d: dict) -> list:
        t = d.get("type")
        part = d.get("part") or {}
        mid = str(part.get("messageID") or "")
        if self.fresh and not self.announced and d.get("sessionID"):
            self.sid, self.announced, self.fresh = "oc-" + str(d["sessionID"]), True, False
            return [SystemMessage(subtype="init", data={"session_id": self.sid, "model": self.model})]
        if t == "text":
            piece = str(part.get("text") or "")
            self.texts[mid] = self.texts.get(mid, "") + piece
            return [StreamEvent(uuid="", session_id=self.sid, event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": piece}})]
        if t == "reasoning":
            self.thoughts[mid] = self.thoughts.get(mid, "") + str(part.get("text") or "")
            return []
        if t == "tool_use":
            state = part.get("state") or {}
            name, inp = tool(str(part.get("tool") or "?"), state.get("input"))
            ident = str(part.get("callID") or "")
            if state.get("status") == "completed":
                self.calls.pop(ident, None)
                return [AssistantMessage(content=blocks_of(call=(ident, name, inp)), model=self.model),
                        UserMessage(content=[ToolResultBlock(tool_use_id=ident, content=str(state.get("output") or ""),
                                                             is_error=bool(state.get("status") == "error"))])]
            if ident not in self.calls:   # laufend: einmal melden, Ergebnis folgt als eigener Block
                self.calls[ident] = (ident, name, inp)
                return [AssistantMessage(content=blocks_of(call=(ident, name, inp)), model=self.model)]
            return []
        if t == "step_finish":
            u = part.get("tokens") or {}
            turn = self.turn
            tot = self.total.setdefault(self.model, dict.fromkeys(("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"), 0))
            cache = u.get("cache") or {}
            for key, out_key in (("input", "input_tokens"), ("output", "output_tokens"), ("reasoning", "output_tokens")):
                turn["u"][out_key] = turn["u"].get(out_key, 0) + int(u.get(key) or 0)
            turn["u"]["cache_read_input_tokens"] += int(cache.get("read") or 0)
            turn["u"]["cache_creation_input_tokens"] += int(cache.get("write") or 0)
            for a, b in (("input_tokens", "inputTokens"), ("output_tokens", "outputTokens"),
                         ("cache_read_input_tokens", "cacheReadInputTokens"), ("cache_creation_input_tokens", "cacheCreationInputTokens")):
                tot[b] += turn["u"].get(a, 0)
            self.tokens = int(u.get("total") or 0) or self.tokens
            turn["n"] += 1
            c = blocks_of(text=self.texts.pop(mid, None) or None, thinking=self.thoughts.pop(mid, None) or None)
            return [AssistantMessage(content=c, model=self.model)] if c else []
        if t == "error":
            self.err = str(d.get("error") or part.get("error") or "Fehler von OpenCode")[-500:]
            return []
        return []

    async def _read(self, proc, cwd: str) -> None:
        try:
            async for raw in proc.stdout:
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                for m in self._messages(d):
                    self.out.put_nowait(m)
            code = await proc.wait()
            turn = self.turn
            err = "" if code in (0, -15) else self.err or f"OpenCode endete mit Code {code}"
            self.out.put_nowait(ResultMessage(subtype="error" if err else "success", duration_ms=0, duration_api_ms=0,
                                              is_error=bool(err), num_turns=turn.get("n", 0), session_id=self.sid,
                                              usage=turn.get("u", {}), result=err or None,
                                              model_usage={k: dict(v) for k, v in self.total.items()}))
        finally:
            self.proc = None

    async def _stderr(self, proc) -> None:
        async for line in proc.stderr:
            self.err = (self.err + line.decode("utf-8", "replace"))[-2000:]

    # --- wie ClaudeSDKClient --------------------------------------------------------------
    async def receive_messages(self):
        """Läuft weiter, auch zwischen zwei Nachrichten (je Nachricht ein eigener Prozess)."""
        while True:
            m = await self.out.get()
            if m is not None:
                yield m

    async def query(self, prompt) -> None:
        text, files = "", []
        if isinstance(prompt, str):
            text = prompt
        else:
            parts = [p async for p in prompt] if hasattr(prompt, "__aiter__") else list(prompt)
            for msg in parts:
                for b in (msg.get("message") or {}).get("content") or []:
                    if b.get("type") == "text":
                        text += str(b.get("text") or "")
                    elif b.get("type") == "image":
                        path = Path.home() / ".cache" / "claude-ui" / "uploads" / (uuid.uuid4().hex + ".png")
                        path.parent.mkdir(parents=True, exist_ok=True)
                        import base64
                        path.write_bytes(base64.b64decode(str(b["source"]["data"])))
                        files.append(str(path))
        self.err = ""
        self.turn = self._new_turn()
        env = {**os.environ, "PATH": search_path()}
        proc = await asyncio.create_subprocess_exec(*self.command(text, files), cwd=self.o.cwd, env=env,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                                                    limit=64 * 1024 * 1024)
        self.proc = proc
        self._spawn(self._read(proc, self.o.cwd))
        self._spawn(self._stderr(proc))

    async def get_context_usage(self):
        ctx = provider.oc_context(self.model)
        return {"totalTokens": self.tokens, "maxTokens": ctx, "percentage": round(100 * self.tokens / ctx) if ctx else 0}

    async def interrupt(self):
        if self.proc and self.proc.returncode is None:
            self.proc.terminate()

    async def disconnect(self):
        await self.interrupt()
        for t in list(self.tasks):
            t.cancel()


def missing(model: str | None) -> str:
    if not find_opencode():
        return "OpenCode ist nicht installiert (npm install -g opencode-ai)"
    if not provider.is_oc(model):
        return "Der OpenCode-Unterbau nimmt nur die kostenlosen OpenCode-Modelle"
    if not provider.oc_auth():
        return "OpenCode hat keine Anmeldung – in den Einstellungen „OpenCode-Schlüssel“ eintragen"
    return ""


def tool_use_event(key: str, ident: str, name: str, inp: dict) -> dict:   # für Ereignis-Dicts der Oberfläche
    return {"type": "tool_use", "key": key, "id": ident, "name": name, "input": inp, "summary": tool_summary(name, inp)}


# --- Sitzungsliste und Verlauf (lesend aus OpenCodes Datenbank) ---------------------------

def _db(writable: bool = False) -> sqlite3.Connection | None:
    """Datenbank öffnen: zum Lesen nur-lesend, zum Schreiben mit Schreibrecht."""
    try:
        con = sqlite3.connect(f"file:{DB}?mode={'rw' if writable else 'ro'}", uri=True, timeout=10)
    except sqlite3.Error:
        return None
    if writable:   # laufendes OpenCode darf kurz sperren
        try:
            con.execute("pragma busy_timeout = 10000")
        except sqlite3.Error:
            pass
    return con


def list_sessions(limit: int = 200) -> list[dict]:
    con = _db()
    if con is None:
        return []
    try:
        rows = con.execute("select id, title, directory, time_created, time_updated from session"
                           " where parent_id is null order by time_updated desc limit ?", (limit,)).fetchall()
        out = []
        for sid, title, directory, created, updated in rows:
            sid = "oc-" + str(sid)
            first = con.execute("select data from part where session_id = ? order by time_created limit 1",
                                (str(sid)[3:],)).fetchone()
            text = ""
            if first:
                try:
                    text = str((json.loads(first[0]) or {}).get("text") or "")
                except ValueError:
                    text = ""
            # Eigener Titel vorziehen; "New session - …" ist nur ein Platzhalter von OpenCode
            eigen = str(title or "").strip()
            if not eigen or eigen.startswith("New session"):
                eigen = text[:80]
            out.append({"id": sid, "title": eigen or "OpenCode-Sitzung", "cwd": str(directory or ""),
                        "modified": int((updated or created or 0) / 1000), "path": None})
        return out
    except sqlite3.Error:
        return []
    finally:
        con.close()


def history(sid: str) -> list[dict]:
    con = _db()
    if con is None:
        return []
    real = sid[3:]
    out: list[dict] = []
    try:
        rows = con.execute("select m.id, m.data, p.data from part p join message m on m.id = p.message_id"
                           " where p.session_id = ? order by m.time_created, p.time_created", (real,)).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()
    for mid, mdata, pdata in rows:
        try:
            msg, part = json.loads(mdata) or {}, json.loads(pdata) or {}
        except ValueError:
            continue
        role, kind = msg.get("role"), part.get("type")
        if role == "user" and kind == "text" and part.get("text"):
            out.append({"type": "user_text", "text": str(part["text"])})
        elif role == "assistant" and kind == "text" and part.get("text"):
            out.append({"type": "assistant_text", "text": str(part["text"]), "uuid": str(mid)})
        elif role == "assistant" and kind == "reasoning" and part.get("text"):
            out.append({"type": "thinking", "text": str(part["text"])})
        elif role == "assistant" and kind == "tool":
            state = part.get("state") or {}
            name, inp = tool(str(part.get("tool") or "?"), state.get("input"))
            ev = tool_use_event("", str(part.get("callID") or ""), name, inp)
            ev.pop("key")
            out.append(ev)
            if state.get("status") == "completed":
                res = tool_result_event("", str(part.get("callID") or ""), state.get("output"), False)
                res.pop("key")
                out.append(res)
    return out


def rename(sid: str, title: str) -> None:
    con = _db(writable=True)
    if con is None:
        return
    try:
        con.execute("update session set title = ? where id = ?", (title, sid[3:]))
        con.commit()
    except sqlite3.Error:
        _rollback(con)
    finally:
        con.close()


def _rollback(con: sqlite3.Connection) -> None:
    try:
        con.rollback()
    except sqlite3.Error:
        pass


# Tabellen, die zu einer Sitzung gehören (Unterhaltung, Eingaben, Aufgaben, Freigaben)
SESSION_TABELLEN = ("part", "message", "session_message", "session_input", "todo", "session_share",
                    "session_context_epoch")


def delete(sid: str) -> bool:
    """Sitzung samt Unterhaltung löschen, Unteragenten mit. Falsch, wenn es nicht ging."""
    con = _db(writable=True)
    if con is None:
        return False
    try:
        ids = [sid[3:]] + [r[0] for r in con.execute("select id from session where parent_id = ?", (sid[3:],))]
        for k in ids:
            for t in SESSION_TABELLEN:
                try:   # ältere Datenbanken kennen nicht jede Tabelle
                    con.execute(f"delete from {t} where session_id = ?", (k,))
                except sqlite3.Error:
                    pass
            con.execute("delete from session where id = ?", (k,))
        con.commit()
        return True
    except sqlite3.Error:
        _rollback(con)
        return False
    finally:
        con.close()

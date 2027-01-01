"""Pi Agent als zweiter Unterbau: gleiche Schnittstelle wie ClaudeSDKClient, dahinter `pi --mode rpc`.

Sitzungen liegen in ~/.config/claude-ui/pi/sessions und heißen in der App "pi-<uuid>"."""
import asyncio
import json
import os
import shutil
import uuid
from pathlib import Path

from claude_agent_sdk.types import (AssistantMessage, ResultMessage, StreamEvent, SystemMessage, TextBlock, ThinkingBlock,
                                    ToolPermissionContext, ToolResultBlock, ToolUseBlock, UserMessage)

from . import guard, provider
from .events import result_text, tool_result_event, tool_use_event

HOME_DIR = Path.home() / ".config" / "claude-ui" / "pi"
SESSIONS = HOME_DIR / "sessions"
GATE = Path(__file__).resolve().parent / "fox_gate.js"
SEARCH = [str(Path.home() / ".local/bin"), str(Path.home() / ".npm-global/bin"), "/home/linuxbrew/.linuxbrew/bin", "/usr/local/bin"]
NAMES = {"bash": "Bash", "read": "Read", "write": "Write", "edit": "Edit", "grep": "Grep", "find": "Glob", "ls": "LS"}
READONLY = {"Read", "Grep", "Glob", "LS"}


def search_path() -> str:
    return os.pathsep.join([os.environ.get("PATH", "")] + SEARCH)


def find_pi() -> str | None:
    return shutil.which("pi", path=search_path())


def tool(name: str, args) -> tuple[str, dict]:
    """Pi-Werkzeug in die Namen übersetzen, die Oberfläche und Automatikmodus kennen."""
    inp = dict(args) if isinstance(args, dict) else {}
    if name in ("read", "write", "edit") and "path" in inp:
        inp["file_path"] = inp.pop("path")
    return NAMES.get(name, name), inp


def missing(model: str | None) -> str:
    if not find_pi():
        return "Pi Agent ist auf diesem Rechner nicht installiert (npm install -g @earendil-works/pi-coding-agent)"
    if not (provider.is_venice(model) or provider.is_deepseek(model) or provider.is_qwen(model) or provider.pi_api(model)):
        return "Pi Agent läuft hier mit DeepSeek, Qwen, Groq, Gemini, Z.ai oder Kilo.ai – bitte unten rechts eines dieser Modelle wählen. Claude-Modelle laufen über Claude Code."
    return ""


def fox_env(model: str) -> dict:
    api = provider.pi_api(model)
    if api:
        return {"FOX_BASE_URL": api["url"], "FOX_KEY": provider.read_pi_api_key(model), "FOX_API": api["api"],
                "FOX_MODEL": model, "FOX_CONTEXT": str(api["ctx"]), "FOX_IMAGE": "1" if api["image"] else "0"}
    e = provider.env_for(model, "abo")
    ctx = provider.QWEN_MODELS.get(model, 1_000_000)
    return {"FOX_BASE_URL": e["ANTHROPIC_BASE_URL"], "FOX_KEY": provider.auth_value(model, "abo"),
            "FOX_API": "anthropic-messages", "FOX_MODEL": model, "FOX_CONTEXT": str(ctx),
            "FOX_IMAGE": "0" if model == "deepseek-v4-pro" else "1"}


def blocks(content) -> list:
    out = []
    for b in [{"type": "text", "text": content}] if isinstance(content, str) else content or []:
        t = b.get("type")
        if t == "text" and b.get("text"):
            out.append(TextBlock(text=b["text"]))
        elif t == "thinking" and b.get("thinking"):
            out.append(ThinkingBlock(thinking=b["thinking"], signature=""))
        elif t == "toolCall":
            n, inp = tool(b.get("name", "?"), b.get("arguments"))
            out.append(ToolUseBlock(id=b.get("id", ""), name=n, input=inp))
    return out


def msg_id(msg: dict) -> str:
    """Kennung einer Antwort; der Zeitstempel steht im Ereignis und in der Sitzungsdatei."""
    return f"pi{msg.get('timestamp')}" if msg.get("timestamp") else ""


class PiClient:
    def __init__(self, options):
        self.o = options
        self.model = options.model or ""
        self.sid = (options.resume or "pi-" + str(uuid.uuid4()))
        self.proc = None
        self.out: asyncio.Queue = asyncio.Queue()
        self.waiting: dict[str, asyncio.Future] = {}
        self.tasks: set[asyncio.Task] = set()
        self.allowed: set[str] = set()     # "für diese Sitzung immer erlauben"
        self.mode = options.permission_mode or "default"
        self.total: dict[str, dict] = {}
        self.turn = {}
        self.thought = False               # Gedanken dieser Antwort schon gemeldet
        self.spoken = False                # Text dieser Antwort schon als Strom geschickt
        self.err = ""

    # --- Verbindung --------------------------------------------------------------------
    async def connect(self):
        self.model = self.o.model
        SESSIONS.mkdir(parents=True, exist_ok=True)
        cmd = [find_pi() or "pi", "--mode", "rpc", "--session-id", self.sid[3:], "--agent-dir", str(HOME_DIR), "--session-dir", str(SESSIONS),
               "--offline", "--no-approve", "--no-extensions", "-e", str(GATE)]
        cmd += ["--model", "fox/" + self.model]
        if self.o.effort:
            cmd += ["--thinking", self.o.effort]
        env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}
        env |= {"PATH": search_path(), **fox_env(self.model)}
        self.proc = await asyncio.create_subprocess_exec(*cmd, cwd=self.o.cwd, env=env, limit=64 * 1024 * 1024, stdin=asyncio.subprocess.PIPE,
                                                         stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        self._spawn(self._read())
        self._spawn(self._stderr())
        await self._call("get_state", timeout=40)
        self.out.put_nowait(SystemMessage(subtype="init", data={"session_id": self.sid, "model": self.model}))

    def _spawn(self, coro):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)

    async def _write(self, obj):
        self.proc.stdin.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())
        await self.proc.stdin.drain()

    async def _call(self, kind, timeout=20, **kw):
        rid = uuid.uuid4().hex
        fut = self.waiting[rid] = asyncio.get_running_loop().create_future()
        try:
            await self._write({"id": rid, "type": kind, **kw})
            r = await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            raise RuntimeError("Pi Agent antwortet nicht" + (": " + self.err[-300:] if self.err else ""))
        finally:
            self.waiting.pop(rid, None)
        if not r.get("success"):
            raise RuntimeError(str(r.get("error") or "Pi Agent hat den Befehl abgelehnt"))
        return r.get("data") or {}

    async def _stderr(self):
        async for line in self.proc.stderr:
            self.err = (self.err + line.decode("utf-8", "replace"))[-2000:]

    async def _read(self):
        try:
            async for line in self.proc.stdout:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("type") == "response":
                    f = self.waiting.get(d.get("id"))
                    if f and not f.done():
                        f.set_result(d)
                elif d.get("type") == "extension_ui_request":
                    if d.get("method") in ("confirm", "select", "input", "editor"):
                        self._spawn(self._ask(d))
                else:
                    for m in self._messages(d):
                        self.out.put_nowait(m)
        finally:
            for f in self.waiting.values():
                if not f.done():
                    f.set_exception(RuntimeError("Pi Agent wurde beendet" + (": " + self.err[-300:] if self.err else "")))
            self.out.put_nowait(None)

    # --- Rückfragen ---------------------------------------------------------------------
    def _free(self, name, inp) -> bool:
        """Geht es ohne Nachfrage? Regeln stehen gemeinsam in guard.pre_reason."""
        frei = (name + ":" + str(inp.get("command", ""))) in self.allowed
        return not guard.pre_reason(name, inp, self.mode, frei)

    async def _ask(self, d):
        ok = False
        try:
            q = json.loads(d.get("message") or "{}") if d.get("title") == "fox-gate" else None
            if q:
                name, inp = tool(q.get("tool", "?"), q.get("input"))
                if self.mode == "plan" and name in ("Edit", "Write"):
                    ok = False
                elif self._free(name, inp):
                    ok = True
                else:
                    r = await self.o.can_use_tool(name, inp, ToolPermissionContext(suggestions=[]))
                    ok = r.behavior == "allow"
                    if ok and r.updated_permissions:
                        self.allowed.add(name + ":" + str(inp.get("command", "")))
        except Exception:
            ok = False
        await self._write({"type": "extension_ui_response", "id": d["id"], **({"confirmed": True} if ok else {"confirmed": False} if d.get("method") == "confirm" else {"cancelled": True})})

    # --- Ereignisse ---------------------------------------------------------------------
    def _messages(self, d) -> list:
        t = d.get("type")
        if t == "agent_start" and not self.turn:
            self.turn = {"u": {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}, "err": "", "n": 0}
        if t == "message_update":
            e = d.get("assistantMessageEvent") or {}
            if e.get("type") == "text_delta":
                self.spoken = True
                return [StreamEvent(uuid="", session_id=self.sid, event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": e.get("delta", "")}})]
            if e.get("type") == "thinking_end" and e.get("content"):   # gleich melden, sonst landet er hinter dem schon gezeigten Text
                self.thought = True
                return [AssistantMessage(content=[ThinkingBlock(thinking=e["content"], signature="")], model=self.model)]
        elif t == "message_end":
            m = d.get("message") or {}
            if m.get("role") == "assistant":
                u, turn = m.get("usage") or {}, self.turn or {"u": {}, "n": 0}
                tot = self.total.setdefault(self.model, dict.fromkeys(("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"), 0))
                for a, b, c in (("input", "input_tokens", "inputTokens"), ("output", "output_tokens", "outputTokens"),
                                ("cacheRead", "cache_read_input_tokens", "cacheReadInputTokens"), ("cacheWrite", "cache_creation_input_tokens", "cacheCreationInputTokens")):
                    n = int(u.get(a) or 0)
                    turn["u"][b] = turn["u"].get(b, 0) + n
                    tot[c] += n
                turn["n"] += 1
                turn["err"] = str(m.get("errorMessage") or "Fehler vom Modell") if m.get("stopReason") == "error" else ""
                self.turn = turn
                # Schon gestreamten Text nicht noch einmal schicken (er steht bereits in der Oberfläche).
                spoken, thought = self.spoken, self.thought
                c = [b for b in blocks(m.get("content")) if not ((thought and isinstance(b, ThinkingBlock)) or
                                                                 (spoken and isinstance(b, TextBlock)))]
                self.thought = self.spoken = False
                return [AssistantMessage(content=c, model=self.model, uuid=msg_id(m))]
        elif t == "tool_execution_end":
            r = d.get("result")
            return [UserMessage(content=[ToolResultBlock(tool_use_id=d.get("toolCallId", ""), content=r.get("content") if isinstance(r, dict) else str(r), is_error=bool(d.get("isError")))])]
        elif t == "agent_settled":
            turn, self.turn = self.turn or {"u": {}, "err": "", "n": 0}, {}
            err = "" if d.get("aborted") else turn.get("err", "")
            return [ResultMessage(subtype="error" if err else "success", duration_ms=0, duration_api_ms=0, is_error=bool(err), num_turns=turn["n"],
                                  session_id=self.sid, usage=turn["u"], result=err or None, model_usage={k: dict(v) for k, v in self.total.items()})]
        return []

    # --- wie ClaudeSDKClient --------------------------------------------------------------
    async def receive_messages(self):
        while (m := await self.out.get()) is not None:
            yield m
        raise RuntimeError("Pi Agent wurde beendet" + (": " + self.err[-300:] if self.err.strip() else ""))

    async def query(self, prompt):
        text, images = prompt, []
        if not isinstance(prompt, str):
            text = ""
            async for m in prompt:
                for b in m["message"]["content"]:
                    if b["type"] == "text":
                        text += b["text"]
                    elif b["type"] == "image":
                        images.append({"type": "image", "data": b["source"]["data"], "mimeType": b["source"]["media_type"]})
        if self.mode == "plan":
            text += "\n\n(Plan-Modus: nur lesen und einen Plan vorschlagen, nichts ändern.)"
        await self._call("prompt", timeout=60, message=text, **({"images": images} if images else {}))

    async def interrupt(self):
        await self._call("abort", timeout=15)

    async def set_model(self, model):
        pass   # ein Modellwechsel verbindet die Sitzung neu (runner.signature)

    async def set_permission_mode(self, mode):
        self.mode = mode

    async def get_context_usage(self):
        c = (await self._call("get_session_stats")).get("contextUsage") or {}
        return {"totalTokens": c.get("tokens") or 0, "maxTokens": c.get("contextWindow") or 0, "percentage": c.get("percent") or 0}

    async def disconnect(self):
        if self.proc and self.proc.returncode is None:
            self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(), 3)
            except asyncio.TimeoutError:
                self.proc.kill()
        for t in list(self.tasks):
            t.cancel()


# --- Sitzungen auf der Platte ----------------------------------------------------------------
def path_of(sid: str) -> Path | None:
    u = sid[3:]
    return next((p for p in SESSIONS.rglob("*.jsonl") if p.stem.endswith(u)), None) if len(u) >= 32 else None


def _records(p: Path):
    with p.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict):
                yield d


def list_sessions() -> list[dict]:
    out = []
    for p in SESSIONS.rglob("*.jsonl"):
        try:
            head, name, first = {}, "", ""
            for d in _records(p):
                if d.get("type") == "session":
                    head = d
                elif d.get("type") == "session_info":
                    name = d.get("name") or name
                elif d.get("type") == "message" and not first and (d.get("message") or {}).get("role") == "user":
                    first = result_text(d["message"].get("content"))
            if head.get("id") and first:
                out.append({"id": "pi-" + head["id"], "title": " ".join((name or first).split())[:80], "cwd": head.get("cwd") or "",
                            "modified": int(p.stat().st_mtime * 1000), "busy_elsewhere": False, "harness": "pi"})
        except OSError:
            continue
    return out


def history(sid: str) -> list[dict]:
    p, out = path_of(sid), []
    for d in _records(p) if p else []:
        m = d.get("message") or {}
        if d.get("type") != "message":
            continue
        if m.get("role") == "user":
            out.append({"type": "user_text", "text": result_text(m.get("content"))})
        elif m.get("role") == "toolResult":
            ev = tool_result_event(None, m.get("toolCallId"), m.get("content"), m.get("isError"))
            ev.pop("key")
            out.append(ev)
        elif m.get("role") == "assistant":
            for b in blocks(m.get("content")):
                if isinstance(b, TextBlock):
                    out.append({"type": "assistant_text", "text": b.text, "uuid": msg_id(m)})
                elif isinstance(b, ThinkingBlock):
                    out.append({"type": "thinking", "text": b.thinking})
                else:
                    ev = tool_use_event(None, b.id, b.name, b.input)
                    ev.pop("key")
                    out.append(ev)
    return out


def rename(sid: str, title: str) -> None:
    p = path_of(sid)
    if p:
        last = None
        for d in _records(p):
            last = d.get("id") if d.get("type") != "session" else last
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session_info", "id": uuid.uuid4().hex[:8], "parentId": last, "name": title}, ensure_ascii=False) + "\n")


def delete(sid: str) -> bool:
    """Sitzungsdatei löschen. Falsch, wenn sie nicht (mehr) gefunden wurde."""
    p = path_of(sid)
    if p is None:
        return False
    try:
        p.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        return False
    return True

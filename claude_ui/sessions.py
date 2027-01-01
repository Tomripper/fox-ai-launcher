"""Sitzungsliste, Verlauf und Erkennung 'gerade woanders in Benutzung'."""
import json
import time
from pathlib import Path

from claude_agent_sdk import get_session_messages
from claude_agent_sdk import list_sessions as sdk_list_sessions

from . import opencode_client, pi_client
from .events import tool_result_event, tool_use_event

PROJECTS_DIR = Path.home() / ".claude" / "projects"
BUSY_WINDOW = 60  # Sekunden


def is_busy_elsewhere(path: Path, own_writes: dict[str, float], now: float) -> bool:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return False
    if now - mtime >= BUSY_WINDOW:
        return False
    own = own_writes.get(path.stem)
    return not (own is not None and own >= mtime - 2)


def _title(custom_title, summary, first_prompt) -> str:
    t = custom_title or summary or first_prompt or "(ohne Titel)"
    t = " ".join(str(t).split())
    return t[:80]


def _first_prompt_from_file(path: Path):
    """Liest Kopfzeilen einer .jsonl; liefert (cwd, erste Nutzerzeile) oder None, wenn unlesbar/leer."""
    cwd, prompt, ok = None, None, False
    with path.open("rb") as f:
        for i, raw in enumerate(f):
            if i > 200:
                break
            try:
                d = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(d, dict):
                continue
            ok = True
            cwd = cwd or d.get("cwd")
            msg = d.get("message") or {}
            if d.get("type") == "user" and prompt is None:
                c = msg.get("content")
                if isinstance(c, str) and not c.startswith("<"):
                    prompt = c
                elif isinstance(c, list):
                    for b in c:
                        if isinstance(b, dict) and b.get("type") == "text" and not str(b.get("text", "")).startswith("<"):
                            prompt = b["text"]
                            break
    return (cwd, prompt) if ok else None


def _scan(projects_dir: Path):
    out = []
    for p in projects_dir.glob("*/*.jsonl"):
        try:
            head = _first_prompt_from_file(p)
        except OSError:
            continue
        if head is None:
            continue
        cwd, prompt = head
        out.append({"id": p.stem, "title": _title(None, None, prompt), "cwd": cwd or "",
                    "modified": int(p.stat().st_mtime * 1000), "path": p})
    return out


def list_ui_sessions(projects_dir: Path = PROJECTS_DIR, own_writes: dict[str, float] | None = None,
                     now: float | None = None) -> list[dict]:
    own_writes = own_writes or {}
    now = time.time() if now is None else now
    try:
        infos = sdk_list_sessions()
        items = [{"id": s.session_id, "title": _title(s.custom_title, s.summary, s.first_prompt),
                  "cwd": s.cwd or "", "modified": int(s.last_modified or 0), "path": None} for s in infos]
    except Exception:
        items = _scan(projects_dir)
    for it in items:
        path = it.pop("path") or next(projects_dir.glob(f"*/{it['id']}.jsonl"), None)
        it["busy_elsewhere"] = bool(path) and is_busy_elsewhere(path, own_writes, now)
    if projects_dir == PROJECTS_DIR:
        items += pi_client.list_sessions() + opencode_client.list_sessions()
    items.sort(key=lambda i: i["modified"], reverse=True)
    return items


def session_path(session_id: str, projects_dir: Path = PROJECTS_DIR):
    return next(projects_dir.glob(f"*/{session_id}.jsonl"), None)


def _skip_text(t: str) -> bool:
    return not t.strip() or t.lstrip().startswith(("<system-reminder", "<local-command", "<command-", "<task-notification"))


def history_items(raw_messages) -> list[dict]:
    """Wandelt SessionMessage-Objekte (type, message) in Ereignis-Dicts ohne key."""
    out = []
    for m in raw_messages:
        msg = m.message if isinstance(m.message, dict) else {}
        content = msg.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])
        for b in blocks:
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if m.type == "user" and t == "text" and not _skip_text(str(b.get("text", ""))):
                out.append({"type": "user_text", "text": b["text"]})
            elif m.type == "user" and t == "tool_result":
                ev = tool_result_event(None, b.get("tool_use_id"), b.get("content"), b.get("is_error"))
                ev.pop("key")
                out.append(ev)
            elif m.type == "assistant" and t == "text":
                ev = {"type": "assistant_text", "text": b.get("text", "")}
                if getattr(m, "uuid", None):
                    ev["uuid"] = m.uuid
                out.append(ev)
            elif m.type == "assistant" and t == "thinking":
                out.append({"type": "thinking", "text": b.get("thinking", "")})
            elif m.type == "assistant" and t == "tool_use":
                ev = tool_use_event(None, b.get("id"), b.get("name", "?"), b.get("input") or {})
                ev.pop("key")
                out.append(ev)
    return out


def load_history(session_id: str, cwd: str | None) -> list[dict]:
    if session_id.startswith("pi-"):
        return pi_client.history(session_id)
    if session_id.startswith("oc-"):
        return opencode_client.history(session_id)
    try:
        msgs = get_session_messages(session_id, directory=cwd or None)
    except Exception:
        msgs = get_session_messages(session_id)
    return history_items(msgs)

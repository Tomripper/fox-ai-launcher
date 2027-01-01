"""Übersetzer Anthropic-Messages-API -> Venice (OpenAI-kompatibel), damit die Claude-CLI Venice-Modelle nutzen kann.

Venice hat nur /api/v1/chat/completions (OpenAI-Format), die Claude-CLI spricht nur /v1/messages (Anthropic-Format).
Dieser kleine Server läuft im Prozess der ClaudeUI auf 127.0.0.1 (zufälliger Port) und übersetzt in beide Richtungen,
inklusive Streaming, Werkzeugen, Bildern und Denkschritten (reasoning_content <-> thinking).

Zugang: die CLI schickt ein Einmal-Token (pro App-Start zufällig); der Venice-Schlüssel wird bei jeder Anfrage frisch
aus der Schlüsseldatei gelesen und verlässt den Prozess nur Richtung api.venice.ai.
Nur Standardbibliothek."""
import json
import os
import re
import secrets
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

VENICE_URL = "https://api.venice.ai/api/v1/chat/completions"
TOKEN_FILE = Path.home() / ".cache" / "claude-ui" / "venice-proxy-token"   # damit die CLI das Token per Datei bekommt
EFFORT = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}
STOP = {"stop": "end_turn", "tool_calls": "tool_use", "function_call": "tool_use", "length": "max_tokens",
        "content_filter": "refusal"}
ERR_TYPE = {400: "invalid_request_error", 401: "authentication_error", 402: "billing_error", 403: "permission_error",
            404: "not_found_error", 413: "request_too_large", 429: "rate_limit_error", 503: "overloaded_error",
            529: "overloaded_error"}


# ---------------------------------------------------------------- Anfrage: Anthropic -> OpenAI

def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    out = []
    for b in content or []:
        if isinstance(b, dict) and b.get("type") == "text":
            out.append(b.get("text", ""))
    return "\n".join(out)


def _image_part(block: dict) -> dict | None:
    src = block.get("source") or {}
    if src.get("type") == "base64" and src.get("data"):
        return {"type": "image_url", "image_url": {"url": f"data:{src.get('media_type') or 'image/png'};base64,{src['data']}"}}
    if src.get("type") == "url" and src.get("url"):
        return {"type": "image_url", "image_url": {"url": src["url"]}}
    return None


def _document_text(block: dict) -> str:
    src = block.get("source") or {}
    title = block.get("title") or "Dokument"
    if src.get("type") == "text":
        return f"--- {title} ---\n{src.get('data', '')}\n--- Ende {title} ---"
    if src.get("type") == "content":
        return f"--- {title} ---\n{_text_of(src.get('content'))}\n--- Ende {title} ---"
    return f"[{title}: dieses Dokumentformat kann das Modell nicht lesen]"


def _user_parts(blocks) -> list:
    parts = []
    for b in blocks:
        t = b.get("type")
        if t == "text" and b.get("text"):
            parts.append({"type": "text", "text": b["text"]})
        elif t == "image":
            p = _image_part(b)
            if p:
                parts.append(p)
        elif t == "document":
            parts.append({"type": "text", "text": _document_text(b)})
    return parts


def _simplify(parts: list):
    """Nur Text -> einfacher String (verträgt jeder Anbieter)."""
    if all(p["type"] == "text" for p in parts):
        return "\n\n".join(p["text"] for p in parts)
    return parts


def convert_messages(system, messages) -> list:
    out = []
    sys_text = _text_of(system) if system else ""
    if sys_text.strip():
        out.append({"role": "system", "content": sys_text})
    for m in messages or []:
        role, content = m.get("role"), m.get("content")
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        blocks = [b for b in content or [] if isinstance(b, dict)]
        if role == "assistant":
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            think = "".join(b.get("thinking", "") for b in blocks if b.get("type") == "thinking")
            calls = [{"id": b.get("id") or "call_" + secrets.token_hex(8), "type": "function",
                      "function": {"name": b.get("name", ""), "arguments": json.dumps(b.get("input") or {}, ensure_ascii=False)}}
                     for b in blocks if b.get("type") == "tool_use"]
            msg = {"role": "assistant", "content": text}
            if think:
                msg["reasoning_content"] = think
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
            continue
        # user: erst die Werkzeug-Ergebnisse (müssen direkt auf den Aufruf folgen), dann der Rest
        extra_images = []
        for b in blocks:
            if b.get("type") != "tool_result":
                continue
            c = b.get("content")
            sub = [x for x in c if isinstance(x, dict)] if isinstance(c, list) else []
            txt = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in sub if x.get("type") == "text")
            imgs = [p for p in (_image_part(x) for x in sub if x.get("type") == "image") if p]
            if imgs:
                txt += f"\n[{len(imgs)} Bild(er) im Ergebnis, siehe nächste Nachricht]"
                extra_images += imgs
            if b.get("is_error"):
                txt = "FEHLER: " + txt
            out.append({"role": "tool", "tool_call_id": b.get("tool_use_id", ""), "content": txt or "(leer)"})
        parts = _user_parts([b for b in blocks if b.get("type") != "tool_result"])
        if extra_images:
            parts = [{"type": "text", "text": "Bilder aus dem Werkzeug-Ergebnis:"}] + extra_images + parts
        if parts:
            out.append({"role": "user", "content": _simplify(parts)})
    return out


def convert_request(body: dict, model_for: Callable[[str], str]) -> dict:
    req = {"model": model_for(str(body.get("model") or "")),
           "messages": convert_messages(body.get("system"), body.get("messages")),
           "venice_parameters": {"include_venice_system_prompt": False}}
    if body.get("max_tokens"):
        req["max_tokens"] = int(body["max_tokens"])
    for k in ("temperature", "top_p"):
        if body.get(k) is not None:
            req[k] = body[k]
    if body.get("stop_sequences"):
        req["stop"] = body["stop_sequences"][:4]
    tools = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                               "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}}
             for t in body.get("tools") or [] if isinstance(t, dict) and t.get("name") and "input_schema" in t]
    if tools:
        req["tools"] = tools
        tc = body.get("tool_choice") or {}
        kind = tc.get("type")
        if kind == "any":
            req["tool_choice"] = "required"
        elif kind == "tool" and tc.get("name"):
            req["tool_choice"] = {"type": "function", "function": {"name": tc["name"]}}
        elif kind == "none":
            req["tool_choice"] = "none"
        if tc.get("disable_parallel_tool_use"):
            req["parallel_tool_calls"] = False
    effort = ((body.get("output_config") or {}).get("effort") or "").lower()
    if effort in EFFORT:
        req["reasoning_effort"] = EFFORT[effort]
    if body.get("stream"):
        req["stream"] = True
        req["stream_options"] = {"include_usage": True}
    return req


# ---------------------------------------------------------------- Antwort: OpenAI -> Anthropic

def _usage(u: dict | None) -> dict:
    u = u or {}
    cached = ((u.get("prompt_tokens_details") or {}).get("cached_tokens")) or u.get("cache_read_input_tokens") or 0
    return {"input_tokens": max(0, int(u.get("prompt_tokens") or 0) - int(cached)),
            "cache_read_input_tokens": int(cached), "cache_creation_input_tokens": 0,
            "output_tokens": int(u.get("completion_tokens") or 0)}


def _parse_args(s: str) -> dict:
    try:
        v = json.loads(s or "{}")
        return v if isinstance(v, dict) else {"value": v}
    except ValueError:
        return {"_unparsed_arguments": s}


def convert_response(r: dict, model: str) -> dict:
    ch = (r.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    content = []
    think = msg.get("reasoning_content") or msg.get("reasoning") or ""
    if think:
        content.append({"type": "thinking", "thinking": think, "signature": "venice"})
    if msg.get("content"):
        content.append({"type": "text", "text": msg["content"]})
    for t in msg.get("tool_calls") or []:
        f = t.get("function") or {}
        content.append({"type": "tool_use", "id": t.get("id") or "toolu_" + secrets.token_hex(8),
                        "name": f.get("name", ""), "input": _parse_args(f.get("arguments", ""))})
    stop = STOP.get(ch.get("finish_reason") or "stop", "end_turn")
    if any(b["type"] == "tool_use" for b in content):
        stop = "tool_use"
    return {"id": "msg_" + (r.get("id") or secrets.token_hex(12)), "type": "message", "role": "assistant",
            "model": model, "content": content, "stop_reason": stop, "stop_sequence": None, "usage": _usage(r.get("usage"))}


class StreamTranslator:
    """Bekommt OpenAI-Stream-Stücke, liefert Anthropic-SSE-Ereignisse (event, data)."""

    def __init__(self, model: str):
        self.model = model
        self.idx = -1
        self.kind = None          # "thinking" | "text" | "tool" | None
        self.tool_key = None      # OpenAI-index des offenen Werkzeugblocks
        self.saw_tool = False
        self.finish = None
        self.usage = None

    def start(self):
        return [("message_start", {"type": "message_start", "message": {
            "id": "msg_" + secrets.token_hex(12), "type": "message", "role": "assistant", "model": self.model,
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0}}})]

    def _close(self):
        ev = []
        if self.kind == "thinking":
            ev.append(("content_block_delta", {"type": "content_block_delta", "index": self.idx,
                                               "delta": {"type": "signature_delta", "signature": "venice"}}))
        if self.kind is not None:
            ev.append(("content_block_stop", {"type": "content_block_stop", "index": self.idx}))
        self.kind, self.tool_key = None, None
        return ev

    def _open(self, kind, block):
        ev = self._close()
        self.idx += 1
        self.kind = kind
        ev.append(("content_block_start", {"type": "content_block_start", "index": self.idx, "content_block": block}))
        return ev

    def feed(self, chunk: dict):
        ev = []
        if chunk.get("usage"):
            self.usage = chunk["usage"]
        for ch in chunk.get("choices") or []:
            d = ch.get("delta") or {}
            think = d.get("reasoning_content") or d.get("reasoning") or ""
            if think:
                if self.kind != "thinking":
                    ev += self._open("thinking", {"type": "thinking", "thinking": "", "signature": ""})
                ev.append(("content_block_delta", {"type": "content_block_delta", "index": self.idx,
                                                   "delta": {"type": "thinking_delta", "thinking": think}}))
            if d.get("content"):
                if self.kind != "text":
                    ev += self._open("text", {"type": "text", "text": ""})
                ev.append(("content_block_delta", {"type": "content_block_delta", "index": self.idx,
                                                   "delta": {"type": "text_delta", "text": d["content"]}}))
            for t in d.get("tool_calls") or []:
                key = t.get("index", 0)
                f = t.get("function") or {}
                if self.kind != "tool" or self.tool_key != key:
                    ev += self._open("tool", {"type": "tool_use", "id": t.get("id") or "toolu_" + secrets.token_hex(8),
                                              "name": f.get("name") or "", "input": {}})
                    self.tool_key = key
                    self.saw_tool = True
                if f.get("arguments"):
                    ev.append(("content_block_delta", {"type": "content_block_delta", "index": self.idx,
                                                       "delta": {"type": "input_json_delta", "partial_json": f["arguments"]}}))
            if ch.get("finish_reason"):
                self.finish = ch["finish_reason"]
        return ev

    def end(self):
        ev = self._close()
        stop = "tool_use" if self.saw_tool else STOP.get(self.finish or "stop", "end_turn")
        u = _usage(self.usage)
        ev.append(("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                                     "usage": u}))
        ev.append(("message_stop", {"type": "message_stop"}))
        return ev


# ---------------------------------------------------------------- Server

def _error(status: int, message: str) -> dict:
    return {"type": "error", "error": {"type": ERR_TYPE.get(status, "api_error"), "message": message}}


class VeniceProxy:
    def __init__(self, read_key: Callable[[], str], model_for: Callable[[str], str], url: str = VENICE_URL):
        self.read_key = read_key
        self.model_for = model_for
        self.venice_url = url
        self.token = secrets.token_urlsafe(24)
        self.server = None
        self.lock = threading.Lock()

    @property
    def base_url(self) -> str:
        self.ensure()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def ensure(self):
        with self.lock:
            if self.server is None:
                proxy = self

                class H(_Handler):
                    owner = proxy
                self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
                self.server.daemon_threads = True
                threading.Thread(target=self.server.serve_forever, daemon=True, name="venice-proxy").start()
                try:   # Token ablegen: die CLI holt es per apiKeyHelper, statt es in der Umgebung zu tragen
                    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
                    fd = os.open(TOKEN_FILE.with_suffix(".tmp"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                    with os.fdopen(fd, "w") as f:
                        f.write(self.token + "\n")
                    os.replace(TOKEN_FILE.with_suffix(".tmp"), TOKEN_FILE)
                except OSError:
                    pass

    def stop(self):
        with self.lock:
            if self.server is not None:
                self.server.shutdown()
                self.server.server_close()
                self.server = None


class _Handler(BaseHTTPRequestHandler):
    owner: VeniceProxy
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, status, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        tok = self.headers.get("x-api-key") or ""
        auth = self.headers.get("authorization") or ""
        if auth.lower().startswith("bearer "):
            tok = tok or auth[7:].strip()
        return secrets.compare_digest(tok.encode(), self.owner.token.encode())

    def do_GET(self):
        self._json(404, _error(404, "nicht vorhanden"))

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        path = self.path.split("?", 1)[0].rstrip("/")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, OSError):
            return self._json(400, _error(400, "ungültiges JSON"))
        if not self._authorized():
            return self._json(401, _error(401, "falsches Token für den lokalen Venice-Übersetzer"))
        if path == "/v1/messages/count_tokens":
            # grobe Schätzung (~3,5 Zeichen je Token); Venice hat keinen Zähl-Endpunkt
            n = len(json.dumps([body.get("system"), body.get("messages"), body.get("tools")], ensure_ascii=False))
            return self._json(200, {"input_tokens": max(1, int(n / 3.5))})
        if path != "/v1/messages":
            return self._json(404, _error(404, "nicht vorhanden: " + path))
        key = self.owner.read_key()
        if not key:
            return self._json(401, _error(401, "Kein Venice-API-Schlüssel gespeichert – in den Einstellungen eintragen"))
        req = convert_request(body, self.owner.model_for)
        model = req["model"]
        up = urllib.request.Request(self.owner.venice_url, data=json.dumps(req, ensure_ascii=False).encode(), method="POST",
                                    headers={"Content-Type": "application/json", "Authorization": "Bearer " + key,
                                             "Accept": "text/event-stream" if req.get("stream") else "application/json"})
        try:
            resp = urllib.request.urlopen(up, timeout=900)
        except urllib.error.HTTPError as e:
            raw = e.read()[:2000].decode("utf-8", "replace")
            try:
                d = json.loads(raw)
                msg = d.get("error") if isinstance(d.get("error"), str) else (d.get("error") or {}).get("message") or d.get("message") or raw
                if isinstance(d.get("details"), (dict, list)):
                    msg += " " + json.dumps(d["details"], ensure_ascii=False)[:500]
            except ValueError:
                msg = raw
            return self._json(e.code if e.code >= 400 else 502, _error(e.code, f"Venice: {msg}"))
        except (urllib.error.URLError, OSError) as e:
            return self._json(529, _error(529, f"Venice nicht erreichbar: {e}"))
        with resp:
            if not req.get("stream"):
                try:
                    return self._json(200, convert_response(json.load(resp), model))
                except ValueError:
                    return self._json(502, _error(502, "Venice lieferte kein JSON"))
            self._stream(resp, model)

    def _sse(self, event, data):
        self.wfile.write(f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())

    def _stream(self, resp, model):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        tr = StreamTranslator(model)
        try:
            for ev in tr.start():
                self._sse(*ev)
            self.wfile.flush()
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    chunk = json.loads(payload)
                except ValueError:
                    continue
                if chunk.get("error"):
                    e = chunk["error"]
                    self._sse("error", _error(500, "Venice: " + (e if isinstance(e, str) else e.get("message", str(e)))))
                    self.wfile.flush()
                    return
                evs = tr.feed(chunk)
                for ev in evs:
                    self._sse(*ev)
                if evs:
                    self.wfile.flush()
            for ev in tr.end():
                self._sse(*ev)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass   # CLI hat abgebrochen (Stopp) – Venice-Verbindung schließt das with oben
        except OSError as e:
            try:
                self._sse("error", _error(529, f"Venice-Verbindung abgerissen: {e}"))
                self.wfile.flush()
            except OSError:
                pass


def strip_suffix(model: str) -> str:
    return re.sub(r"\[[^\]]*\]$", "", model or "")

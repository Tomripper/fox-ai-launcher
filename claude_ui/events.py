"""Übersetzt Nachrichten des Claude Agent SDK in schlichte Ereignis-Dicts für die Oberfläche."""
from claude_agent_sdk.types import (AssistantMessage, RateLimitEvent, ResultMessage, StreamEvent, SystemMessage,
                                    TextBlock, ThinkingBlock, ToolResultBlock, ToolUseBlock, UserMessage)

CLIP_LIMIT = 20000
SUMMARY_KEYS = {"Bash": "command", "Read": "file_path", "Edit": "file_path", "Write": "file_path",
                "NotebookEdit": "notebook_path", "Grep": "pattern", "Glob": "pattern", "WebFetch": "url",
                "WebSearch": "query"}


def clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n… (gekürzt)"


def tool_summary(name: str, inp: dict) -> str:
    key = SUMMARY_KEYS.get(name)
    val = inp.get(key, "") if key and isinstance(inp, dict) else ""
    return str(val)[:120]


def result_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text", "")))
        elif isinstance(item, dict) and item.get("type") == "image":
            parts.append("[Bild]")
        else:
            parts.append(str(item))
    return "\n".join(parts)


def tool_use_event(key, block_id, name, inp):
    return {"type": "tool_use", "key": key, "id": block_id, "name": name, "input": inp,
            "summary": tool_summary(name, inp)}


def tool_result_event(key, tool_use_id, content, is_error):
    return {"type": "tool_result", "key": key, "tool_use_id": tool_use_id,
            "content": clip(result_text(content), CLIP_LIMIT), "is_error": bool(is_error)}


def to_events(msg, key: str) -> list[dict]:
    if isinstance(msg, StreamEvent):
        ev = msg.event or {}
        delta = ev.get("delta") or {}
        if ev.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
            return [{"type": "text_delta", "key": key, "text": delta.get("text", "")}]
        return []
    if isinstance(msg, AssistantMessage):
        out = []
        for b in msg.content:
            if isinstance(b, TextBlock):
                out.append({"type": "assistant_text", "key": key, "text": b.text})
            elif isinstance(b, ThinkingBlock):
                out.append({"type": "thinking", "key": key, "text": b.thinking})
            elif isinstance(b, ToolUseBlock):
                out.append(tool_use_event(key, b.id, b.name, b.input))
        if msg.error:
            out.append({"type": "error", "key": key, "message": str(msg.error)})
        return out
    if isinstance(msg, UserMessage):
        if isinstance(msg.content, str):
            return []
        return [tool_result_event(key, b.tool_use_id, b.content, b.is_error)
                for b in msg.content if isinstance(b, ToolResultBlock)]
    if isinstance(msg, SystemMessage):
        if msg.subtype == "init" and "session_id" in (msg.data or {}):
            return [{"type": "session_id", "key": key, "session_id": msg.data["session_id"],
                     "model": msg.data.get("model")}]
        return []
    if isinstance(msg, ResultMessage):
        return [{"type": "turn_done", "key": key, "is_error": msg.is_error, "result": msg.result,
                 "usage": msg.usage}]
    if isinstance(msg, RateLimitEvent):
        i = msg.rate_limit_info
        return [{"type": "rate_limit", "key": key,
                 "info": {"status": i.status, "rate_limit_type": i.rate_limit_type,
                          "utilization": i.utilization, "resets_at": i.resets_at,
                          "windows": dict((i.raw or {}).get("unifiedWindows") or {})}}]
    return []

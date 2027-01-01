from claude_agent_sdk.types import (StreamEvent, AssistantMessage, UserMessage, SystemMessage,
                                    ToolUseBlock, ToolResultBlock, RateLimitEvent, RateLimitInfo)
from claude_ui.events import to_events, clip


def test_text_delta():
    ev = StreamEvent(uuid="u", session_id="s",
                     event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hal"}})
    assert to_events(ev, "k") == [{"type": "text_delta", "key": "k", "text": "Hal"}]


def test_tool_use_summary_bash():
    msg = AssistantMessage(content=[ToolUseBlock(id="t1", name="Bash", input={"command": "ls -la"})], model="m")
    (ev,) = to_events(msg, "k")
    assert ev["type"] == "tool_use" and ev["id"] == "t1" and ev["name"] == "Bash" and ev["summary"] == "ls -la"


def test_tool_result_list_content():
    msg = UserMessage(content=[ToolResultBlock(tool_use_id="t1", content=[{"type": "text", "text": "a"}, {"type": "image"}])])
    (ev,) = to_events(msg, "k")
    assert ev["type"] == "tool_result" and ev["tool_use_id"] == "t1" and ev["content"] == "a\n[Bild]"


def test_tool_result_clipped():
    msg = UserMessage(content=[ToolResultBlock(tool_use_id="t1", content="x" * 30000)])
    (ev,) = to_events(msg, "k")
    assert len(ev["content"]) == 20000 + len("\n… (gekürzt)")
    assert ev["content"].endswith("(gekürzt)")


def test_init_gives_session_id():
    msg = SystemMessage(subtype="init", data={"session_id": "abc"})
    assert to_events(msg, "k") == [{"type": "session_id", "key": "k", "session_id": "abc", "model": None}]


def test_rate_limit():
    info = RateLimitInfo(status="allowed", rate_limit_type="five_hour", utilization=0.42, resets_at=1797100000)
    (ev,) = to_events(RateLimitEvent(rate_limit_info=info, uuid="u", session_id="s"), "k")
    assert ev["type"] == "rate_limit"
    assert ev["info"] == {"status": "allowed", "rate_limit_type": "five_hour", "utilization": 0.42, "resets_at": 1797100000, "windows": {}}


def test_unknown_returns_empty():
    assert to_events(object(), "k") == []


def test_clip_short_unchanged():
    assert clip("abc", 10) == "abc"


def test_rate_limit_event_carries_unified_windows():
    from claude_agent_sdk.types import RateLimitEvent, RateLimitInfo
    raw = {"unifiedWindows": {"seven_day": {"utilization": 0.17, "resetsAt": 9, "status": "allowed"}}}
    ev = to_events(RateLimitEvent(rate_limit_info=RateLimitInfo(status="allowed", rate_limit_type="seven_day", raw=raw),
                                  uuid="u", session_id="s"), "k")[0]
    assert ev["info"]["windows"]["seven_day"]["utilization"] == 0.17


def test_init_carries_model():
    msg = SystemMessage(subtype="init", data={"session_id": "abc", "model": "claude-opus-5-5"})
    assert to_events(msg, "k")[0]["model"] == "claude-opus-5-5"

import json
from types import SimpleNamespace as NS
from claude_agent_sdk.types import AssistantMessage, PermissionResultAllow, PermissionResultDeny, ResultMessage
from claude_ui import pi_client as P, runner as R


def mk(tmp_path, mode="default", ask=None):
    return P.PiClient(NS(resume=None, permission_mode=mode, model="deepseek-flash", cwd=str(tmp_path), can_use_tool=ask, effort=None))


async def frage(c, name, inp):
    got = []
    async def w(o): got.append(o)
    c._write = w
    await c._ask({"id": "1", "method": "confirm", "title": "fox-gate", "message": json.dumps({"tool": name, "input": inp})})
    return got[0].get("confirmed")


async def test_rueckfragen(tmp_path):
    gefragt = []
    async def ask(n, i, _c):
        gefragt.append((n, i)); return PermissionResultAllow(updated_permissions=["x"]) if i.get("command") == "ls" else PermissionResultDeny()
    c = mk(tmp_path, ask=ask)
    assert await frage(c, "read", {"path": "a.txt"}) is True and gefragt == []
    # Lesen gilt überall als unbedenklich (wie bei Claude Code), Werkzeuge mit Wirkung fragen
    assert await frage(c, "read", {"path": "/etc/hostname"}) is True and gefragt == []
    assert await frage(c, "bash", {"command": "rm x"}) is False
    assert await frage(c, "bash", {"command": "ls"}) and await frage(c, "bash", {"command": "ls"}) and len(gefragt) == 2   # Freigabe gilt nur für genau diesen Befehl
    c.mode = "plan"; assert await frage(c, "write", {"path": "a"}) is False
    c.mode = "acceptEdits"; assert await frage(c, "write", {"path": "a"}) is True
    async def kaputt(*a): raise RuntimeError
    c.o.can_use_tool = kaputt; assert await frage(c, "bash", {"command": "x"}) is False


def test_ereignisse_und_verbrauch(tmp_path):
    c = mk(tmp_path); c._messages({"type": "agent_start"})
    m = {"role": "assistant", "timestamp": 5, "content": [{"type": "text", "text": "hi"}], "usage": {"input": 3, "output": 2, "cacheRead": 9}}
    a = c._messages({"type": "message_end", "message": m})[0]
    r = c._messages({"type": "agent_settled"})[0]
    assert isinstance(a, AssistantMessage) and a.uuid == "pi5" and isinstance(r, ResultMessage) and not r.is_error
    assert r.usage["input_tokens"] == 3 and r.model_usage["deepseek-flash"]["cacheReadInputTokens"] == 9
    c._messages({"type": "agent_start"}); c._messages({"type": "message_end", "message": {**m, "content": [], "stopReason": "error", "errorMessage": "weg"}})
    r = c._messages({"type": "agent_settled"})[0]; assert r.is_error and r.result == "weg"


def test_sitzungen(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "SESSIONS", tmp_path)
    u = "0" * 8 + "-1111-2222-3333-" + "4" * 12; f = tmp_path / "x" / f"2026_{u}.jsonl"; f.parent.mkdir()
    f.write_text("\n".join(json.dumps(x) for x in [{"type": "session", "id": u, "cwd": "/tmp"}, {"type": "message", "id": "a", "message": {"role": "user", "content": "Hallo Pi"}},
                 {"type": "message", "id": "b", "message": {"role": "assistant", "timestamp": 7, "content": [{"type": "text", "text": "ja"}]}}]) + "\n")
    s = P.list_sessions()[0]; assert s["id"] == "pi-" + u and s["title"] == "Hallo Pi"
    P.rename(s["id"], "Neu"); assert P.list_sessions()[0]["title"] == "Neu" and [i["type"] for i in P.history(s["id"])] == ["user_text", "assistant_text"]
    P.delete("pi-kurz"); assert f.exists()
    P.delete(s["id"]); assert not f.exists()


async def test_harness_bleibt_je_sitzung(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "find_pi", lambda: "/x/pi"); monkeypatch.setattr(R.provider, "missing_key", lambda *a: "")
    evs, art = [], []
    class C:
        def __init__(s, options): art.append((s.__class__.__name__, options.model))
        async def connect(s): raise RuntimeError("Test")
    class Pi(C): pass
    r = R.Runner(evs.append, client_factory=C, pi_factory=Pi)
    r.harness = "pi"; r.model = "opus"; assert not await r.open("a", None, "/tmp") and art == [] and "Claude Code" in evs[-1]["message"]
    r.model = "deepseek-flash"; await r.open("a", None, "/tmp"); r.harness = "claude"; await r.open("a", None, "/tmp"); await r.open("b", None, "/tmp"); await r.open("c", "pi-1", "/tmp")
    assert [x[0] for x in art] == ["Pi", "Pi", "C", "Pi"]
    assert r.signature("a") == "pi:deepseek-flash" and r.signature("b") == "deepseek:deepseek-flash"


async def test_oc_factory_wird_benutzt(tmp_path, monkeypatch):
    monkeypatch.setattr(R.opencode_client, "missing", lambda *a: "")
    evs, art = [], []
    class C:
        def __init__(s, options): art.append((s.__class__.__name__, options.model))
        async def connect(s): raise RuntimeError("Test")
    class Oc(C): pass
    r = R.Runner(evs.append, client_factory=C, oc_factory=Oc)
    r.harness = "oc"; r.model = "opencode/deepseek-v4-flash-free"
    assert not await r.open("a", None, "/tmp")
    assert art == [("Oc", "opencode/deepseek-v4-flash-free")]


def test_fox_env_fuer_groq_und_gemini(tmp_path, monkeypatch):
    monkeypatch.setattr(P.provider, "GROQ_KEY_FILE", tmp_path / "groq-api-key")
    monkeypatch.setattr(P.provider, "GEMINI_KEY_FILE", tmp_path / "gemini-api-key")
    monkeypatch.setitem(P.provider.PI_API_MODELS, "openai/gpt-oss-120b",
                        {**P.provider.PI_API_MODELS["openai/gpt-oss-120b"], "file": tmp_path / "groq-api-key"})
    monkeypatch.setitem(P.provider.PI_API_MODELS, "gemini-3.5-flash-lite",
                        {**P.provider.PI_API_MODELS["gemini-3.5-flash-lite"], "file": tmp_path / "gemini-api-key"})
    (tmp_path / "groq-api-key").write_text("gsk_1234567890abcdef")
    (tmp_path / "gemini-api-key").write_text("AIzaSy1234567890abcdef")
    g = P.fox_env("openai/gpt-oss-120b")
    assert g["FOX_API"] == "openai-completions" and g["FOX_BASE_URL"] == "https://api.groq.com/openai/v1"
    assert g["FOX_MODEL"] == "openai/gpt-oss-120b" and g["FOX_KEY"] == "gsk_1234567890abcdef"
    assert g["FOX_CONTEXT"] == "131072" and g["FOX_IMAGE"] == "0"
    m = P.fox_env("gemini-3.5-flash-lite")
    assert m["FOX_API"] == "google-generative-ai" and m["FOX_BASE_URL"] == "https://generativelanguage.googleapis.com/v1beta"
    assert m["FOX_MODEL"] == "gemini-3.5-flash-lite" and m["FOX_KEY"] == "AIzaSy1234567890abcdef"
    assert m["FOX_CONTEXT"] == "60000" and m["FOX_IMAGE"] == "1"
    assert P.fox_env("deepseek-flash")["FOX_API"] == "anthropic-messages"


def test_fox_env_fuer_zai(tmp_path, monkeypatch):
    monkeypatch.setattr(P.provider, "ZAI_KEY_FILE", tmp_path / "zai-api-key")
    monkeypatch.setitem(P.provider.PI_API_MODELS, "glm-4.7-flash",
                        {**P.provider.PI_API_MODELS["glm-4.7-flash"], "file": tmp_path / "zai-api-key"})
    (tmp_path / "zai-api-key").write_text("0123456789abcdef0123456789abcdef.wxyz0123")
    z = P.fox_env("glm-4.7-flash")
    assert z["FOX_API"] == "openai-completions" and z["FOX_BASE_URL"] == "https://api.z.ai/api/paas/v4"
    assert z["FOX_MODEL"] == "glm-4.7-flash" and z["FOX_IMAGE"] == "0"
    assert z["FOX_KEY"] == "0123456789abcdef0123456789abcdef.wxyz0123"
    assert P.provider.pi_api("glm-4.7-flash")["name"] == "Z.ai"


def test_pi_laesst_groq_und_gemini_zu(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "find_pi", lambda: "/x/pi")
    assert P.missing("openai/gpt-oss-120b") == ""
    assert P.missing("gemini-3.5-flash-lite") == ""
    assert P.missing("glm-4.7-flash") == ""
    assert "Pi Agent" in P.missing("opus")


def test_gedanken_kommen_vor_dem_text_und_nur_einmal(tmp_path):
    c = mk(tmp_path)
    upd = lambda **e: c._messages({"type": "message_update", "assistantMessageEvent": e})
    end = lambda: c._messages({"type": "message_end", "message": {"role": "assistant", "timestamp": 1, "content": [{"type": "thinking", "thinking": "hm"}, {"type": "text", "text": "ja"}]}})
    assert [type(b).__name__ for b in upd(type="thinking_end", contentIndex=0, content="hm")[0].content] == ["ThinkingBlock"]
    upd(type="text_delta", delta="ja")
    # Text kam schon als Strom: beim Ende nicht noch einmal schicken, aber die Kennung der Antwort behalten
    e = end()[0]
    assert e.content == []
    assert e.uuid == "pi1"
    # ohne thinking_end und ohne Strom kommt alles aus der fertigen Antwort
    assert [type(b).__name__ for b in end()[0].content] == ["ThinkingBlock", "TextBlock"]


def test_delete_meldet_fehlen(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "SESSIONS", tmp_path)
    assert P.delete("pi-" + "a" * 36) is False
    p = tmp_path / ("x_" + "a" * 36 + ".jsonl")
    p.write_text("{}\n")
    assert P.delete("pi-" + "a" * 36) is True and not p.exists()

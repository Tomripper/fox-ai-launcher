import asyncio
import pytest_asyncio
from claude_ui import bridge as bridge_mod
from claude_ui.bridge import Bridge


class FakeRunner:
    def __init__(self):
        self.opened = []
        self.sent = []
        self.states = {}

    async def open(self, key, sid, cwd):
        self.opened.append((key, sid, cwd))
        return True

    async def send(self, key, text, attachments=None):
        self.sent.append((key, text) if not attachments else (key, text, attachments))

    async def answer(self, *a): pass
    async def stop(self, key): pass
    async def set_model(self, m): pass
    async def set_mode(self, m): pass
    async def close(self, key): pass

    async def set_effort(self, e):
        self.effort = e


@pytest_asyncio.fixture
async def b(monkeypatch):
    posts, notes = [], []
    monkeypatch.setattr(bridge_mod, "load_history", lambda sid, cwd: [{"type": "user_text", "text": "hi"}])
    monkeypatch.setattr(bridge_mod, "list_ui_sessions", lambda **k: [{"id": "s1", "title": "T", "cwd": "/tmp", "modified": 1, "busy_elsewhere": False}])
    br = Bridge(posts.append, lambda *a: notes.append(a), FakeRunner(), asyncio.get_running_loop())
    br.fetch_usage = lambda: None  # Tests fragen nie bei Anthropic nach
    br.account_status = lambda: {"logged_in": False, "email": None, "plan": None, "expires": None}
    return br, posts, notes


async def test_permission_in_hidden_session_notifies(b):
    br, posts, notes = b
    await br.dispatch({"cmd": "show", "key": "a"})
    br.on_runner_event({"type": "permission_request", "key": "b", "request_id": "r", "tool": "Bash", "input": {}, "summary": "date"})
    assert len(notes) == 1 and notes[0][0] == "b"
    assert {"type": "badge", "key": "b", "state": "waiting"} in posts


async def test_permission_in_visible_session_no_notify(b):
    br, posts, notes = b
    await br.dispatch({"cmd": "show", "key": "a"})
    br.on_runner_event({"type": "permission_request", "key": "a", "request_id": "r", "tool": "Bash", "input": {}, "summary": "x"})
    assert notes == []


async def test_open_busy_session_is_readonly(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: True)
    await br.dispatch({"cmd": "open", "id": "s1"})
    assert {"type": "readonly", "key": "s1", "value": True} in posts
    assert br.runner.opened == []


async def test_open_free_session_opens_client(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    await br.dispatch({"cmd": "open", "id": "s1"})
    assert ("s1", "s1", "/tmp") in br.runner.opened
    assert any(p["type"] == "history" and p["key"] == "s1" for p in posts)


async def test_invalid_json_posts_error(b):
    br, posts, notes = b
    br.handle("{kaputt")
    assert {"type": "error", "key": None, "message": "Ungültiger Befehl"} in posts


async def test_busy_reflects_states(b):
    br, posts, notes = b
    assert br.busy() is False
    br.on_runner_event({"type": "status", "key": "a", "state": "working"})
    assert br.busy() is True
    br.on_runner_event({"type": "status", "key": "a", "state": "idle"})
    assert br.busy() is False


async def test_new_session_gets_key_and_maps_session_id(b):
    br, posts, notes = b
    await br.dispatch({"cmd": "new", "cwd": "/tmp"})
    key = br.runner.opened[0][0]
    assert key.startswith("new-") and br.runner.opened[0][1] is None
    br.on_runner_event({"type": "session_id", "key": key, "session_id": "real"})
    assert br.session_ids[key] == "real"


async def test_link_opens_only_web_urls(b):
    br, posts, notes = b
    opened = []
    br.open_url = opened.append
    await br.dispatch({"cmd": "link", "url": "https://example.org/x"})
    await br.dispatch({"cmd": "link", "url": "javascript:alert(1)"})
    await br.dispatch({"cmd": "link", "url": "file:///etc/passwd"})
    assert opened == ["https://example.org/x"]


async def test_reopening_new_session_by_real_id_reuses_key(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    await br.dispatch({"cmd": "new", "cwd": "/tmp"})
    key = br.runner.opened[0][0]
    br.on_runner_event({"type": "session_id", "key": key, "session_id": "s1"})
    await br.dispatch({"cmd": "open", "id": "s1"})
    assert len(br.runner.opened) == 1
    assert posts[-1]["type"] == "opened" and posts[-1]["key"] == key


async def test_session_list_carries_key_alias(b):
    br, posts, notes = b
    await br.dispatch({"cmd": "new", "cwd": "/tmp"})
    key = br.runner.opened[0][0]
    br.on_runner_event({"type": "session_id", "key": key, "session_id": "s1"})
    await br.dispatch({"cmd": "list"})
    items = [p for p in posts if p["type"] == "sessions"][-1]["items"]
    assert items[0]["key"] == key


async def test_failed_open_is_retried_on_send(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    results = [False, True]
    async def open_(key, sid, cwd):
        br.runner.opened.append((key, sid, cwd))
        return results.pop(0)
    br.runner.open = open_
    await br.dispatch({"cmd": "open", "id": "s1"})
    assert "s1" not in br.opened
    await br.dispatch({"cmd": "send", "key": "s1", "text": "hi"})
    assert len(br.runner.opened) == 2 and ("s1", "hi") in br.runner.sent


async def test_idle_hidden_clients_are_closed_on_switch(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    closed = []
    async def close(key):
        closed.append(key)
    br.runner.close = close
    monkeypatch.setattr(bridge_mod, "list_ui_sessions", lambda **k: [
        {"id": "s1", "title": "A", "cwd": "/tmp", "modified": 1, "busy_elsewhere": False},
        {"id": "s2", "title": "B", "cwd": "/tmp", "modified": 1, "busy_elsewhere": False}])
    await br.dispatch({"cmd": "open", "id": "s1"})
    br.states["s1"] = "idle"
    await br.dispatch({"cmd": "open", "id": "s2"})
    assert closed == ["s1"] and "s1" not in br.opened


async def test_working_hidden_client_is_kept(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    closed = []
    async def close(key):
        closed.append(key)
    br.runner.close = close
    await br.dispatch({"cmd": "open", "id": "s1"})
    br.states["s1"] = "working"
    await br.dispatch({"cmd": "show", "key": "other"})
    assert closed == []


async def test_notification_withdrawn_when_session_resumes(b):
    br, posts, notes = b
    gone = []
    br.withdraw = gone.append
    await br.dispatch({"cmd": "show", "key": "a"})
    br.on_runner_event({"type": "permission_request", "key": "b", "request_id": "r", "tool": "Bash", "input": {}, "summary": "x"})
    br.on_runner_event({"type": "status", "key": "b", "state": "working"})
    assert gone == ["b"]


async def test_effort_change_restarts_idle_clients_only(b, monkeypatch):
    br, posts, notes = b
    closed = []
    async def close(key):
        closed.append(key)
    br.runner.close = close
    br.opened |= {"a", "w"}
    br.states.update({"a": "idle", "w": "working"})
    await br.dispatch({"cmd": "effort", "value": "low"})
    assert br.runner.effort == "low"
    assert closed == ["a"] and br.opened == {"w"}


async def test_account_command_posts_status(b):
    br, posts, notes = b
    br.account_status = lambda: {"logged_in": True, "email": "x", "plan": "Pro", "expires": None}
    await br.dispatch({"cmd": "account"})
    assert posts[-1] == {"type": "account", "logged_in": True, "email": "x", "plan": "Pro", "expires": None}


async def test_logout_runs_and_refreshes(b):
    br, posts, notes = b
    calls = []
    br.account_action = lambda what: calls.append(what)
    br.account_status = lambda: {"logged_in": False, "email": None, "plan": None, "expires": None}
    await br.dispatch({"cmd": "logout"})
    assert calls == ["logout"] and posts[-1]["type"] == "account" and posts[-1]["logged_in"] is False


async def test_rename_uses_real_session_id(b, monkeypatch):
    br, posts, notes = b
    calls = []
    monkeypatch.setattr(bridge_mod, "rename_session", lambda sid, title: calls.append((sid, title)))
    br.session_ids["new-1"] = "real-sid"
    await br.dispatch({"cmd": "rename", "key": "new-1", "title": "  Neuer Name "})
    assert calls == [("real-sid", "Neuer Name")]
    assert {"type": "renamed", "key": "new-1", "title": "Neuer Name"} in posts


async def test_delete_closes_client_and_removes_file(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    deleted, closed = [], []
    monkeypatch.setattr(bridge_mod, "delete_session", lambda sid: deleted.append(sid))
    async def close(key):
        closed.append(key)
    br.runner.close = close
    br.opened.add("s1"); br.states["s1"] = "idle"
    await br.dispatch({"cmd": "delete", "key": "s1"})
    assert deleted == ["s1"] and closed == ["s1"] and "s1" not in br.opened
    assert {"type": "deleted", "key": "s1"} in posts


async def test_delete_refused_while_busy_elsewhere_or_working(b, monkeypatch):
    br, posts, notes = b
    deleted = []
    monkeypatch.setattr(bridge_mod, "delete_session", lambda sid: deleted.append(sid))
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: True)
    await br.dispatch({"cmd": "delete", "key": "s1"})
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    br.states["s2"] = "working"
    await br.dispatch({"cmd": "delete", "key": "s2"})
    assert deleted == [] and [p["type"] for p in posts].count("error") == 2


async def test_delete_reports_failure_and_keeps_session(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    monkeypatch.setattr(bridge_mod, "delete_session", lambda sid: False)   # z. B. Datei schon weg
    await br.dispatch({"cmd": "delete", "key": "s1"})
    assert [p["type"] for p in posts].count("error") == 1
    assert {"type": "deleted", "key": "s1"} not in posts
    assert ("s1", "s1", br.start_cwd) in br.runner.opened   # wieder geöffnet


async def test_delete_treats_exception_as_failure(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    def kaputt(sid):
        raise OSError("gesperrt")
    monkeypatch.setattr(bridge_mod, "delete_session", kaputt)
    await br.dispatch({"cmd": "delete", "key": "s1"})
    assert [p["type"] for p in posts].count("error") == 1


async def test_limits_are_cached_and_replayed(b, tmp_path, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "LIMITS_CACHE", tmp_path / "limits.json")
    ev = {"type": "limits", "five_hour": {"pct": None, "resets_at": None, "status": None},
          "seven_day": {"pct": 18, "resets_at": 5, "status": "allowed"}}
    br.on_runner_event(ev)
    posts.clear()
    await br.dispatch({"cmd": "limits"})
    assert posts[-1]["type"] == "limits" and posts[-1]["seven_day"]["pct"] == 18 and "at" in posts[-1]


async def test_send_with_attachments_passes_them_and_shows_names(b, monkeypatch):
    br, posts, notes = b
    br.opened.add("s1")
    att = [{"name": "a.png", "mime": "image/png", "data": "AAAA"}]
    await br.dispatch({"cmd": "send", "key": "s1", "text": "schau", "attachments": att})
    assert br.runner.sent[-1] == ("s1", "schau", att)
    assert {"type": "user_text", "key": "s1", "text": "schau", "files": ["a.png"]} in posts


async def test_limits_command_fetches_fresh_usage(b, tmp_path, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "LIMITS_CACHE", tmp_path / "limits.json")
    fresh = {"five_hour": {"pct": 30, "resets_at": 9, "status": "allowed"},
             "seven_day": {"pct": 19, "resets_at": 7, "status": "allowed"}}
    br.fetch_usage = lambda: fresh
    await br.dispatch({"cmd": "limits"})
    assert posts[-1]["five_hour"]["pct"] == 30 and posts[-1]["seven_day"]["pct"] == 19


async def test_runner_limits_keep_known_five_hour(b, tmp_path, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "LIMITS_CACHE", tmp_path / "limits.json")
    br.fetch_usage = lambda: {"five_hour": {"pct": 30, "resets_at": 9, "status": "allowed"},
                              "seven_day": {"pct": 19, "resets_at": 7, "status": "allowed"}}
    await br.dispatch({"cmd": "limits"})
    br.on_runner_event({"type": "limits", "five_hour": {"pct": None, "resets_at": None, "status": None},
                        "seven_day": {"pct": 20, "resets_at": 7, "status": "allowed"}})
    assert posts[-1]["five_hour"]["pct"] == 30 and posts[-1]["seven_day"]["pct"] == 20


async def test_disconnected_session_reconnects_on_next_send(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod, "session_busy", lambda sid, own: False)
    await br.dispatch({"cmd": "open", "id": "s1"})
    assert "s1" in br.opened
    br.on_runner_event({"type": "disconnected", "key": "s1"})
    assert "s1" not in br.opened
    await br.dispatch({"cmd": "send", "key": "s1", "text": "hi"})
    assert len(br.runner.opened) == 2 and ("s1", "hi") in br.runner.sent


async def test_deepseekkey_command_saves_and_reports(b, tmp_path, monkeypatch):
    from claude_ui import provider
    monkeypatch.setattr(provider, "DEEPSEEK_KEY_FILE", tmp_path / "deepseek-api-key")
    br, posts, _ = b
    await br.dispatch({"cmd": "deepseekkey", "action": "save", "value": "sk-0123456789abcdef0123456789abcdef"})
    assert posts[-1] == {"type": "deepseekkey", "has_key": True, "hint": "…cdef"}
    await br.dispatch({"cmd": "deepseekkey", "action": "info"})
    assert posts[-1]["has_key"] is True
    await br.dispatch({"cmd": "deepseekkey", "action": "delete"})
    assert posts[-1] == {"type": "deepseekkey", "has_key": False, "hint": ""}
    await br.dispatch({"cmd": "deepseekkey", "action": "save", "value": "sk-ant-" + "x" * 40})
    assert "Anthropic" in posts[-1]["error"]


async def test_groqkey_und_geminikey_commands(b, tmp_path, monkeypatch):
    from claude_ui import provider
    monkeypatch.setattr(provider, "GROQ_KEY_FILE", tmp_path / "groq-api-key")
    monkeypatch.setattr(provider, "GEMINI_KEY_FILE", tmp_path / "gemini-api-key")
    monkeypatch.setitem(provider.PI_API_MODELS, "openai/gpt-oss-120b",
                        {**provider.PI_API_MODELS["openai/gpt-oss-120b"], "file": tmp_path / "groq-api-key"})
    monkeypatch.setitem(provider.PI_API_MODELS, "gemini-3.5-flash-lite",
                        {**provider.PI_API_MODELS["gemini-3.5-flash-lite"], "file": tmp_path / "gemini-api-key"})
    br, posts, _ = b
    await br.dispatch({"cmd": "groqkey", "action": "save", "value": "gsk_0123456789abcdef"})
    assert posts[-1] == {"type": "groqkey", "has_key": True, "hint": "…cdef"}
    await br.dispatch({"cmd": "geminikey", "action": "save", "value": "AIzaSy0123456789abcdef"})
    assert posts[-1] == {"type": "geminikey", "has_key": True, "hint": "…cdef"}
    await br.dispatch({"cmd": "groqkey", "action": "info"})
    assert posts[-1]["has_key"] is True
    await br.dispatch({"cmd": "groqkey", "action": "delete"})
    assert posts[-1] == {"type": "groqkey", "has_key": False, "hint": ""}
    await br.dispatch({"cmd": "geminikey", "action": "delete"})
    assert posts[-1] == {"type": "geminikey", "has_key": False, "hint": ""}
    await br.dispatch({"cmd": "geminikey", "action": "save", "value": "sk-ant-" + "x" * 40})
    assert "Anthropic" in posts[-1]["error"]


async def test_zaikey_commands(b, tmp_path, monkeypatch):
    from claude_ui import provider
    monkeypatch.setattr(provider, "ZAI_KEY_FILE", tmp_path / "zai-api-key")
    monkeypatch.setitem(provider.PI_API_MODELS, "glm-4.7-flash",
                        {**provider.PI_API_MODELS["glm-4.7-flash"], "file": tmp_path / "zai-api-key"})
    br, posts, _ = b
    await br.dispatch({"cmd": "zaikey", "action": "save", "value": "0123456789abcdef0123456789abcdef.wxyz0123"})
    assert posts[-1] == {"type": "zaikey", "has_key": True, "hint": "…0123"}
    await br.dispatch({"cmd": "zaikey", "action": "info"})
    assert posts[-1]["has_key"] is True
    assert (tmp_path / "zai-api-key").read_text().startswith("0123456789abcdef")
    await br.dispatch({"cmd": "zaikey", "action": "delete"})
    assert posts[-1] == {"type": "zaikey", "has_key": False, "hint": ""}
    await br.dispatch({"cmd": "zaikey", "action": "save", "value": "sk-ant-" + "x" * 40})
    assert "Anthropic" in posts[-1]["error"]
    await br.dispatch({"cmd": "zaikey", "action": "save", "value": "AIzaSy0123456789abcdef"})
    assert "Z.ai" in posts[-1]["error"]


async def test_kilokey_commands(b, tmp_path, monkeypatch):
    from claude_ui import provider
    monkeypatch.setattr(provider, "KILO_KEY_FILE", tmp_path / "kilo-api-key")
    monkeypatch.setitem(provider.PI_API_MODELS, "kilo-auto/free",
                        {**provider.PI_API_MODELS["kilo-auto/free"], "file": tmp_path / "kilo-api-key"})
    br, posts, _ = b
    await br.dispatch({"cmd": "kilokey", "action": "save", "value": "kilo_1234567890abcdefXYZ.-abc123"})
    assert posts[-1] == {"type": "kilokey", "has_key": True, "hint": "…c123"}
    await br.dispatch({"cmd": "kilokey", "action": "info"})
    assert posts[-1]["has_key"] is True
    assert (tmp_path / "kilo-api-key").read_text().startswith("kilo_1234567890")
    await br.dispatch({"cmd": "kilokey", "action": "delete"})
    assert posts[-1] == {"type": "kilokey", "has_key": False, "hint": ""}
    await br.dispatch({"cmd": "kilokey", "action": "save", "value": "sk-ant-" + "x" * 40})
    assert "Anthropic" in posts[-1]["error"]
    await br.dispatch({"cmd": "kilokey", "action": "save", "value": "kurz"})
    assert "Kilo" in posts[-1]["error"]

async def test_kosten_nur_bei_deepseek_und_unter_der_antwort(b, tmp_path, monkeypatch):
    from claude_ui import costs
    br, posts, _ = b
    monkeypatch.setattr(costs, "balance", lambda kind, key: 4.5)
    monkeypatch.setattr(bridge_mod.provider, "read_venice_key", lambda: "x")
    br.costs = costs.Costs(tmp_path / "c", tmp_path / "p"); br.costs.refresh_prices = lambda: None
    br.runner.model = "opus"
    await br.dispatch({"cmd": "costs", "key": "k"}); assert posts == []
    br.runner.model = "deepseek-v4-1-flash-1214"; br.session_ids["k"] = "s1"
    tok = {br.runner.model: {"inputTokens": 1_000_000, "cacheCreationInputTokens": 0, "cacheReadInputTokens": 0, "outputTokens": 0}}
    br.on_runner_event({"type": "turn_tokens", "key": "k", "msg": "u2", "tokens": tok})
    await asyncio.sleep(0.2)
    c = [p for p in posts if p["type"] == "costs"][-1]
    assert [p["usd"] for p in posts if p["type"] == "cost"] == [0.15] and c["chat"] == c["today"] == 0.15 and c["balance"] == 4.5
    items = br._with_costs("s1", [{"uuid": "u1"}, {"uuid": "u2"}, {"uuid": "u2"}, {"type": "user_text"}])
    assert [i.get("type") for i in items] == [None, None, None, "cost", "user_text"]


async def test_profil_und_auswahl(b, tmp_path, monkeypatch):
    br, posts, _ = b
    monkeypatch.setattr(bridge_mod.profile, "FILE", tmp_path / "p.json")
    await br.dispatch({"cmd": "profile"})
    await br.dispatch({"cmd": "profile", "action": "save", "name": " Anna ", "email": "a@b.de"})
    assert posts[0]["name"] == "" and bridge_mod.profile.load() == {"name": "Anna", "email": "a@b.de"}
    got = []; br.pick = got.append
    await br.dispatch({"cmd": "pick", "kind": "folders"}); await br.dispatch({"cmd": "pick"})
    assert got == ["folders", "files"]


async def test_neue_sitzung_ohne_ordner_nimmt_den_startordner(b, monkeypatch):
    br, posts, notes = b
    monkeypatch.setattr(bridge_mod.os, "getcwd", lambda: "/home/tom/projekt")
    br.start_cwd = "/home/tom/projekt"
    await br.dispatch({"cmd": "new"})
    assert br.runner.opened[0][2] == "/home/tom/projekt"
    await br.dispatch({"cmd": "new", "cwd": "/tmp"})          # ausdrücklich gewählt gilt weiter
    assert br.runner.opened[1][2] == "/tmp"


async def test_start_meldet_den_startordner(b):
    br, posts, notes = b
    br.start_cwd = "/home/tom/projekt"
    await br.dispatch({"cmd": "start"})
    assert {"type": "start", "cwd": "/home/tom/projekt"} in posts


async def test_apikey_nennt_die_gewaehlte_art(b, tmp_path, monkeypatch):
    from claude_ui import provider
    monkeypatch.setattr(provider, "KEY_FILE", tmp_path / "anthropic-api-key")
    br, posts, _ = b
    br.runner.auth = "api"
    await br.dispatch({"cmd": "apikey", "action": "info"})
    assert posts[-1] == {"type": "apikey", "auth": "api", "has_key": False, "hint": ""}


async def test_export_fragt_erst_nach_dem_ort(b, tmp_path, monkeypatch):
    from claude_ui import export
    br, posts, _ = b
    gefragt = []
    br.save_dialog = gefragt.append
    await br.dispatch({"cmd": "export"})
    assert gefragt and gefragt[0].endswith(".zip") and posts == []
    monkeypatch.setattr(export, "ROOT", tmp_path)
    (tmp_path / "claude_ui").mkdir()
    (tmp_path / "claude_ui" / "app.py").write_text("x")
    await br.dispatch({"cmd": "export", "action": "write", "path": str(tmp_path / "paket.zip")})
    assert posts[-1]["type"] == "exported" and posts[-1]["files"] == 1


async def test_list_vergisst_alte_eigene_schreibzeiten(b, monkeypatch):
    import time
    br, posts, _ = b
    br.own_writes = {"alt": time.time() - 7 * 3600, "neu": time.time()}
    await br.dispatch({"cmd": "list"})
    assert list(br.own_writes) == ["neu"] and posts[-1]["type"] == "sessions"

import asyncio
import pytest
from claude_agent_sdk.types import (AssistantMessage, ResultMessage, TextBlock, PermissionResultAllow,
                                    PermissionResultDeny, ToolPermissionContext)
from claude_ui.runner import Runner


class FakeClient:
    instances = []

    def __init__(self, options=None):
        self.options = options
        self.script = []
        self.query_error = None
        self.interrupted = False
        self.queries = []
        self.stream = asyncio.Queue()  # wie im SDK: ein Strom für alles, was die CLI schickt
        FakeClient.instances.append(self)

    async def connect(self, prompt=None):
        pass

    async def disconnect(self):
        self.stream.put_nowait(None)

    def feed(self, *msgs):
        """Die CLI schickt von sich aus etwas (z. B. Meldung eines Hintergrundbefehls)."""
        for m in msgs:
            self.stream.put_nowait(m)

    async def query(self, text, session_id="default"):
        if self.query_error:
            raise self.query_error
        if not isinstance(text, str):
            text = [m async for m in text]
        self.queries.append(text)
        self.feed(*self.script)

    async def receive_messages(self):
        while True:
            m = await self.stream.get()
            if m is None:
                return
            if isinstance(m, Exception):
                raise m
            yield m

    async def receive_response(self):
        async for m in self.receive_messages():
            yield m
            if isinstance(m, ResultMessage):
                return

    async def interrupt(self):
        self.interrupted = True

    async def get_context_usage(self):
        return {"totalTokens": 1000, "maxTokens": 200000, "percentage": 0.5}

    async def set_model(self, m=None):
        self.model = m

    async def set_permission_mode(self, m):
        self.mode = m


def result():
    return ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id="sid")


@pytest.fixture
def setup():
    FakeClient.instances.clear()
    events = []
    r = Runner(events.append, client_factory=FakeClient)
    return r, events


def ctx(sugg=None):
    return ToolPermissionContext(signal=None, suggestions=sugg or [])


def say(text):
    return AssistantMessage(content=[TextBlock(text=text)], model="m")


async def settle():
    for _ in range(20):
        await asyncio.sleep(0)


def states(ev):
    return [e["state"] for e in ev if e["type"] == "status"]


async def test_send_emits_working_events_idle(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    ev.clear()
    FakeClient.instances[-1].script = [say("Hi"), result()]
    await r.send("a", "hallo")
    await settle()
    types = [(e["type"], e.get("state")) for e in ev]
    order = [("status", "working"), ("assistant_text", None), ("turn_done", None), ("context", None), ("status", "idle")]
    idx = [types.index(t) for t in order]
    assert idx == sorted(idx)


async def test_stale_result_does_not_cut_off_the_next_turn(setup):
    """Der Mauspfad-Fall: Eine Runde, die die CLI selbst gestartet hat (Meldung eines gestoppten
    Hintergrundbefehls), endet, während niemand sendet. Die nächste Runde muss trotzdem
    vollständig ankommen und erst mit ihrem eigenen Ergebnis auf „idle“ gehen."""
    r, ev = setup
    await r.open("a", "sid", "/tmp")
    c = FakeClient.instances[-1]
    c.feed(result())  # Ergebnis der selbst gestarteten Runde
    await settle()
    ev.clear()
    c.script = [say("Ich lege ab")]
    await r.send("a", "ja")
    await settle()
    c.feed(say("Abschlussnotiz geschrieben"), result())
    await settle()
    texts = [e["text"] for e in ev if e["type"] == "assistant_text"]
    assert texts == ["Ich lege ab", "Abschlussnotiz geschrieben"]
    assert states(ev)[0] == "working" and states(ev)[-1] == "idle" and states(ev).count("idle") == 1


async def test_turn_started_by_cli_is_shown_without_send(setup):
    r, ev = setup
    await r.open("a", "sid", "/tmp")
    ev.clear()
    FakeClient.instances[-1].feed(say("Hintergrundbefehl ist fertig"), result())
    await settle()
    assert [e["text"] for e in ev if e["type"] == "assistant_text"] == ["Hintergrundbefehl ist fertig"]
    assert states(ev) == ["working", "idle"]


async def test_messages_keep_flowing_after_permission_answer(setup):
    """Nach einer Freigabe muss alles Weitere ankommen, auch die nächste Rückfrage."""
    r, ev = setup
    await r.open("a", "sid", "/tmp")
    c = FakeClient.instances[-1]
    cb = c.options.can_use_tool
    await r.send("a", "los")
    first = asyncio.create_task(cb("Bash", {"command": "git merge"}, ctx()))
    await settle()
    req = [e for e in ev if e["type"] == "permission_request"][-1]
    await r.answer("a", req["request_id"], "allow")
    await first
    c.feed(*[say(f"Schritt {i}") for i in range(150)])  # mehr als der SDK-Puffer (100) fasst
    second = asyncio.create_task(cb("Read", {"file_path": "ABSCHLUSS.md"}, ctx()))
    await settle()
    assert sum(e["type"] == "assistant_text" for e in ev) == 150
    assert [e["summary"] for e in ev if e["type"] == "permission_request"][-1] == "ABSCHLUSS.md"
    assert r.states["a"] == "waiting"
    second.cancel()


async def test_reader_end_marks_session_disconnected(setup):
    r, ev = setup
    await r.open("a", "sid", "/tmp")
    FakeClient.instances[-1].feed(RuntimeError("CLI beendet"))
    await settle()
    assert any(e["type"] == "error" and "CLI beendet" in e["message"] for e in ev)
    assert any(e["type"] == "disconnected" for e in ev)
    assert r.states["a"] == "idle" and "a" not in r.clients


async def test_permission_waits_until_answered(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    cb = FakeClient.instances[-1].options.can_use_tool
    task = asyncio.create_task(cb("Bash", {"command": "date"}, ctx()))
    await asyncio.sleep(0.01)
    req = next(e for e in ev if e["type"] == "permission_request")
    assert req["summary"] == "date" and ("status", "waiting") in [(e["type"], e.get("state")) for e in ev]
    assert not task.done()
    await r.answer("a", req["request_id"], "allow")
    assert isinstance(await task, PermissionResultAllow)


async def test_permission_for_other_key_does_not_block_this_key(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    await r.open("b", None, "/tmp")
    cb_a = FakeClient.instances[0].options.can_use_tool
    pending = asyncio.create_task(cb_a("Bash", {"command": "x"}, ctx()))
    await asyncio.sleep(0.01)
    FakeClient.instances[1].script = [result()]
    await asyncio.wait_for(r.send("b", "hi"), 1)
    assert not pending.done()
    pending.cancel()


async def test_stop_resolves_pending_as_deny_interrupt(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    cb = FakeClient.instances[-1].options.can_use_tool
    task = asyncio.create_task(cb("Bash", {"command": "x"}, ctx()))
    await asyncio.sleep(0.01)
    await r.stop("a")
    res = await task
    assert isinstance(res, PermissionResultDeny) and res.interrupt is True
    assert FakeClient.instances[-1].interrupted


async def test_allow_session_passes_suggestions(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    cb = FakeClient.instances[-1].options.can_use_tool
    task = asyncio.create_task(cb("Bash", {"command": "x"}, ctx([])))
    await asyncio.sleep(0.01)
    req = next(e for e in ev if e["type"] == "permission_request")
    await r.answer("a", req["request_id"], "allow_session")
    assert len((await task).updated_permissions) == 1


async def test_deny_returns_deny(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    cb = FakeClient.instances[-1].options.can_use_tool
    task = asyncio.create_task(cb("Bash", {"command": "x"}, ctx()))
    await asyncio.sleep(0.01)
    req = next(e for e in ev if e["type"] == "permission_request")
    await r.answer("a", req["request_id"], "deny")
    res = await task
    assert isinstance(res, PermissionResultDeny) and res.message == "Vom Nutzer abgelehnt"


async def test_send_error_emits_error_and_idle(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    FakeClient.instances[-1].query_error = RuntimeError("not logged in")
    ev.clear()
    await r.send("a", "x")
    types = [(e["type"], e.get("message") or e.get("state")) for e in ev]
    assert types.index(("error", "not logged in")) < types.index(("status", "idle"))


async def test_open_uses_cli_and_settings(setup):
    r, ev = setup
    await r.open("a", "sid", "/tmp")
    o = FakeClient.instances[-1].options
    assert str(o.cli_path).endswith(".local/bin/claude")
    assert o.setting_sources == ["user", "project", "local"] and o.resume == "sid" and o.include_partial_messages


async def test_ask_user_question_answers_keyed_by_question(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    cb = FakeClient.instances[-1].options.can_use_tool
    qs = [{"question": "Welche Farbe?", "header": "Farbe", "options": [{"label": "Rot"}, {"label": "Blau"}], "multiSelect": False}]
    task = asyncio.create_task(cb("AskUserQuestion", {"questions": qs}, ctx()))
    await asyncio.sleep(0.01)
    req = next(e for e in ev if e["type"] == "permission_request")
    await r.answer("a", req["request_id"], "allow", {"Welche Farbe?": "Blau"})
    res = await task
    assert res.updated_input == {"questions": qs, "answers": {"Welche Farbe?": "Blau"}}


async def test_allow_session_keeps_rules_in_session_only(setup):
    from claude_agent_sdk.types import PermissionUpdate, PermissionRuleValue
    r, ev = setup
    await r.open("a", None, "/tmp")
    cb = FakeClient.instances[-1].options.can_use_tool
    sugg = [PermissionUpdate(type="addRules", rules=[PermissionRuleValue("Bash", "npm test")], behavior="allow", destination="localSettings"),
            PermissionUpdate(type="setMode", mode="acceptEdits", destination="session")]
    task = asyncio.create_task(cb("Bash", {"command": "npm test"}, ctx(sugg)))
    await asyncio.sleep(0.01)
    req = next(e for e in ev if e["type"] == "permission_request")
    await r.answer("a", req["request_id"], "allow_session")
    ups = (await task).updated_permissions
    assert [(u.type, u.destination) for u in ups] == [("addRules", "session")]


async def test_allow_session_without_suggestions_adds_tool_rule(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    cb = FakeClient.instances[-1].options.can_use_tool
    task = asyncio.create_task(cb("Write", {"file_path": "x"}, ctx([])))
    await asyncio.sleep(0.01)
    req = next(e for e in ev if e["type"] == "permission_request")
    await r.answer("a", req["request_id"], "allow_session")
    (u,) = (await task).updated_permissions
    assert u.type == "addRules" and u.destination == "session" and u.rules[0].tool_name == "Write"


async def test_send_while_working_is_rejected(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    r.states["a"] = "working"
    ev.clear()
    await r.send("a", "zweite")
    assert FakeClient.instances[-1].queries == []
    assert any(e["type"] == "error" for e in ev)


async def test_open_returns_false_on_connect_error(setup):
    r, ev = setup
    class Broken(FakeClient):
        async def connect(self, prompt=None):
            raise RuntimeError("cli fehlt")
    r.factory = Broken
    assert await r.open("a", None, "/tmp") is False
    r.factory = FakeClient
    assert await r.open("b", None, "/tmp") is True


async def test_effort_is_passed_on_open(setup):
    r, ev = setup
    await r.set_effort("max")
    await r.open("a", "sid", "/tmp")
    assert FakeClient.instances[-1].options.effort == "max"


async def test_invalid_effort_is_ignored_and_empty_resets(setup):
    r, ev = setup
    await r.set_effort("high")
    await r.set_effort("turbo")
    assert r.effort == "high"
    await r.set_effort("")
    assert r.effort is None


import base64
from claude_ui import runner as runner_mod

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()


async def test_image_attachment_becomes_image_block(setup, tmp_path, monkeypatch):
    r, ev = setup
    monkeypatch.setattr(runner_mod, "UPLOADS", tmp_path)
    await r.open("a", None, "/tmp")
    await r.send("a", "Was ist das?", [{"name": "bild.png", "mime": "image/png", "data": PNG}])
    (msg,) = FakeClient.instances[-1].queries[-1]
    content = msg["message"]["content"]
    assert content[0] == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": PNG}}
    assert content[-1]["type"] == "text" and "Was ist das?" in content[-1]["text"]


async def test_file_attachment_is_saved_and_path_given(setup, tmp_path, monkeypatch):
    r, ev = setup
    monkeypatch.setattr(runner_mod, "UPLOADS", tmp_path)
    await r.open("a", None, "/tmp")
    data = base64.b64encode(b"a,b\n1,2\n").decode()
    await r.send("a", "Lies die Datei", [{"name": "../daten.csv", "mime": "text/csv", "data": data}])
    (msg,) = FakeClient.instances[-1].queries[-1]
    text = msg["message"]["content"][-1]["text"]
    saved = list(tmp_path.rglob("daten.csv"))
    assert len(saved) == 1 and saved[0].read_bytes() == b"a,b\n1,2\n" and str(saved[0]) in text
    assert tmp_path in saved[0].parents


async def test_plain_send_stays_string(setup):
    r, ev = setup
    await r.open("a", None, "/tmp")
    await r.send("a", "hallo")
    assert FakeClient.instances[-1].queries[-1] == "hallo"


async def test_open_reports_context_right_away(setup):
    r, ev = setup
    await r.open("a", "sid", "/tmp")
    ctxs = [e for e in ev if e["type"] == "context"]
    assert ctxs and ctxs[-1]["total"] == 1000 and ctxs[-1]["max"] == 200000


# --- Automatikmodus, Anhänge per Pfad, Kosten ---------------------------------------------
from types import SimpleNamespace as NS
from claude_ui import runner as rm


async def _frage(r, tool, inp):
    """Antwort des Automatikmodus; None = der Nutzer wird gefragt."""
    t = asyncio.create_task(r._callback("k")(tool, inp, NS(suggestions=[])))
    await asyncio.sleep(0.05)
    if t.done():
        return t.result()
    t.cancel()
    return None


async def test_automatik_erlaubt_und_fragt(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "BACKUPS", tmp_path / "b")
    da = tmp_path / "da.txt"; da.write_text("alt")
    evs = []; r = rm.Runner(evs.append); r.cwds["k"] = str(tmp_path)
    await r.set_mode("auto")
    assert r.cli_mode() == "default"
    assert (await _frage(r, "Bash", {"command": "ls"})).behavior == "allow"
    assert (await _frage(r, "Edit", {"file_path": str(da)})).behavior == "allow"
    assert [p.read_text() for p in (tmp_path / "b").glob("*/*da.txt")] == ["alt"]
    assert await _frage(r, "Write", {"file_path": str(da)}) is None
    assert await _frage(r, "Bash", {"command": "rm da.txt"}) is None
    assert [e["reason"] for e in evs if e["type"] == "permission_request"][0].startswith("überschreibt")
    await r.set_mode("default")
    assert await _frage(r, "Bash", {"command": "ls"}) is None


async def test_automatik_immer_erlauben_fuer_bash(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "ALLOW_FILE", tmp_path / "allow.json")
    evs = []; r = rm.Runner(evs.append); r.cwds["k"] = str(tmp_path)
    await r.set_mode("auto")
    inp = {"command": "sed -i s/a/b/ da.txt"}
    t = asyncio.create_task(r._callback("k")("Bash", inp, NS(suggestions=[])))
    await asyncio.sleep(0.05)
    assert not t.done()
    req = next(e for e in evs if e["type"] == "permission_request")
    assert req["reason"]
    await r.answer("k", req["request_id"], "allow_always")
    assert isinstance(await t, PermissionResultAllow)
    assert (await _frage(r, "Bash", inp)).behavior == "allow"
    assert await _frage(r, "Bash", {"command": "sed -i s/c/d/ x.txt"}) is None
    await r.set_mode("default")
    assert await _frage(r, "Bash", inp) is None


def test_anhang_per_pfad(tmp_path):
    (tmp_path / "x.txt").write_text("a"); (tmp_path / "o").mkdir(); (tmp_path / "b.png").write_bytes(b"png")
    m = rm.build_message("hi", [{"path": str(tmp_path / "x.txt")}, {"path": str(tmp_path / "o")},
                                {"path": str(tmp_path / "b.png"), "mime": "image/png"}, {"path": str(tmp_path / "weg")}])
    c = m["message"]["content"]
    assert c[0]["type"] == "image" and f"- Ordner o: {tmp_path / 'o'}" in c[1]["text"] and f"- Datei x.txt: {tmp_path / 'x.txt'}" in c[1]["text"]
    assert "nicht lesbar" in c[1]["text"]


def test_kosten_je_runde_nur_bei_token_modellen():
    evs = []; r = rm.Runner(evs.append)
    u = lambda n: {"deepseek-flash": {"inputTokens": n, "outputTokens": 1}}
    msg = lambda n: NS(model_usage=u(n), usage={"input_tokens": 7, "output_tokens": 2})
    r._turn_tokens("k", msg(5)); assert evs == []
    r.model = "deepseek-flash"; r.used["k"] = {}
    r._turn_tokens("k", msg(5)); r._turn_tokens("k", msg(9))
    assert [e["tokens"]["deepseek-flash"]["inputTokens"] for e in evs] == [5, 4]
    r.used["f"] = None   # fortgesetzt: alter Stand darf nicht mitzählen
    r._turn_tokens("f", msg(900)); r._turn_tokens("f", msg(903))
    assert [e["tokens"]["deepseek-flash"]["inputTokens"] for e in evs[2:]] == [7, 3]


async def test_immer_erlauben_gilt_fuer_skripte_mit_anderem_inhalt(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "ALLOW_FILE", tmp_path / "allow.json")
    evs = []; r = rm.Runner(evs.append); r.cwds["k"] = str(tmp_path)
    await r.set_mode("auto")
    eins = {"command": "python3 - <<'EOF'\nfrom pathlib import Path\nPath('a.txt').write_text('x')\nEOF"}
    t = asyncio.create_task(r._callback("k")("Bash", eins, NS(suggestions=[])))
    await asyncio.sleep(0.05)
    req = next(e for e in evs if e["type"] == "permission_request")
    await r.answer("k", req["request_id"], "allow_always")
    await t
    zwei = {"command": "python3 - <<'EOF'\nfrom pathlib import Path\nPath('b.txt').write_text('y')\nEOF"}
    assert (await _frage(r, "Bash", zwei)).behavior == "allow"
    # anderer Aufruf wird weiter gefragt
    assert await _frage(r, "Bash", {"command": "sed -i s/a/b/ c.txt"}) is None


async def test_im_projekt_ohne_nachfrage(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "BACKUPS", tmp_path / "b")
    da = tmp_path / "da.txt"; da.write_text("alt")
    evs = []; r = rm.Runner(evs.append); r.cwds["k"] = str(tmp_path)
    await r.set_mode("auto")
    await r.set_project_free(True)
    assert (await _frage(r, "Bash", {"command": "rm da.txt"})).behavior == "allow"
    assert (await _frage(r, "Write", {"file_path": str(da)})).behavior == "allow"
    assert await _frage(r, "Bash", {"command": "rm /etc/hosts"}) is None
    await r.set_project_free(False)
    assert await _frage(r, "Bash", {"command": "rm da.txt"}) is None


async def test_immer_erlauben_gilt_fuer_eine_datei(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "BACKUPS", tmp_path / "b")
    monkeypatch.setattr(rm, "ALLOW_FILE", tmp_path / "allow.json")
    da = tmp_path / "da.txt"; da.write_text("alt")
    evs = []; r = rm.Runner(evs.append); r.cwds["k"] = str(tmp_path)
    await r.set_mode("auto")
    t = asyncio.create_task(r._callback("k")("Write", {"file_path": str(da)}, NS(suggestions=[])))
    await asyncio.sleep(0.05)
    req = next(e for e in evs if e["type"] == "permission_request")
    assert req["reason"].startswith("überschreibt")
    await r.answer("k", req["request_id"], "allow_always")
    assert isinstance(await t, PermissionResultAllow)
    # dieselbe Datei läuft dauerhaft durch, auch über Edit und in einer neuen Sitzung
    assert (await _frage(r, "Write", {"file_path": str(da)})).behavior == "allow"
    assert (await _frage(r, "Edit", {"file_path": str(da)})).behavior == "allow"
    (tmp_path / "andere.txt").write_text("x")
    assert await _frage(r, "Write", {"file_path": str(tmp_path / "andere.txt")}) is None
    assert rm.is_allowed("Write", {"file_path": str(da)}) is True
    await r.set_mode("default")
    assert await _frage(r, "Write", {"file_path": str(da)}) is None


# --- Aufräumen: Sicherungen und Uploads verfallen -----------------------------------------
def test_aufraeumen_loescht_alte_dateien(tmp_path, monkeypatch):
    import os
    import time

    from claude_ui import runner

    sicherungen, uploads = tmp_path / "backups" / "2026-01-01", tmp_path / "uploads" / "x"
    sicherungen.mkdir(parents=True); uploads.mkdir(parents=True)
    alt, neu = sicherungen / "alt.txt", uploads / "neu.txt"
    for p, alter in ((alt, 30 * 86400), (neu, 3600)):
        p.write_text("x")
        os.utime(p, (time.time() - alter, time.time() - alter))
    monkeypatch.setattr(runner, "BACKUPS", tmp_path / "backups")
    monkeypatch.setattr(runner, "UPLOADS", tmp_path / "uploads")
    assert runner.aufraeumen() == 1
    assert not alt.exists() and neu.exists()


def test_cli_wird_auch_im_suchpfad_gefunden(tmp_path, monkeypatch):
    from claude_ui import runner

    echt = tmp_path / "npm" / "claude"
    echt.parent.mkdir(); echt.write_text("#!/bin/sh\n"); echt.chmod(0o755)
    monkeypatch.setattr(runner, "CLI_PATH", tmp_path / "gibt-es-nicht")
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(runner, "CLI_SEARCH", [str(echt.parent)])
    assert runner.find_cli() == str(echt)

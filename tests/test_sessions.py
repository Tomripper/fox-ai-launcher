import json, os, time
from types import SimpleNamespace
from pathlib import Path
from claude_ui import sessions
from claude_ui.sessions import is_busy_elsewhere, list_ui_sessions


def _file(p: Path, mtime: float, data: bytes = b"") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    os.utime(p, (mtime, mtime))
    return p


def test_busy_when_recently_modified_by_other(tmp_path):
    now = time.time()
    f = _file(tmp_path / "proj" / "id.jsonl", now - 10)
    assert is_busy_elsewhere(f, {}, now) is True


def test_not_busy_when_own_write(tmp_path):
    now = time.time()
    f = _file(tmp_path / "proj" / "id.jsonl", now - 10)
    assert is_busy_elsewhere(f, {"id": now - 9}, now) is False


def test_not_busy_when_old(tmp_path):
    now = time.time()
    f = _file(tmp_path / "proj" / "id.jsonl", now - 120)
    assert is_busy_elsewhere(f, {}, now) is False


def test_broken_jsonl_is_skipped(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("sdk kaputt")
    monkeypatch.setattr(sessions, "sdk_list_sessions", boom)
    now = time.time()
    line = json.dumps({"type": "user", "sessionId": "good", "cwd": "/home/x",
                       "message": {"role": "user", "content": "Hallo Welt"}}).encode() + b"\n"
    _file(tmp_path / "p" / "good.jsonl", now - 500, line)
    _file(tmp_path / "p" / "bad.jsonl", now - 500, b"\xff\x00{")
    _file(tmp_path / "p" / "empty.jsonl", now - 500, b"")
    items = list_ui_sessions(projects_dir=tmp_path, now=now)
    assert [i["id"] for i in items] == ["good"]
    assert items[0]["title"] == "Hallo Welt"


def _info(**kw):
    base = dict(session_id="s1", summary=None, last_modified=1000, custom_title=None, first_prompt=None, cwd="/home/x")
    base.update(kw)
    return SimpleNamespace(**base)


def test_title_fallbacks(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "sdk_list_sessions",
                        lambda *a, **k: [_info(session_id="a", first_prompt="Mach X", last_modified=2000),
                                         _info(session_id="b", last_modified=1000)])
    items = list_ui_sessions(projects_dir=tmp_path, now=time.time())
    assert [(i["id"], i["title"]) for i in items] == [("a", "Mach X"), ("b", "(ohne Titel)")]


def test_title_cut_to_80(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "sdk_list_sessions", lambda *a, **k: [_info(custom_title="x" * 200)])
    assert len(list_ui_sessions(projects_dir=tmp_path, now=time.time())[0]["title"]) == 80

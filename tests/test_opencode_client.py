"""Löschen und Umbenennen im OpenCode-Speicher (SQLite) – beides schreibt, war aber lange nur-lesend."""
import json
import sqlite3

import pytest

from claude_ui import opencode_client as O

SCHEMA = """
create table session (id text primary key, parent_id text, title text, directory text,
                      time_created integer, time_updated integer);
create table message (id text primary key, session_id text, time_created integer, time_updated integer, data text);
create table part (id text primary key, message_id text, session_id text, time_created integer,
                   time_updated integer, data text);
create table session_message (id text, session_id text, sequence integer, data text);
create table session_input (id text, session_id text, prompt text);
create table todo (session_id text, content text, status text, priority text, position integer);
create table session_share (session_id text, id text, secret text, url text);
create table session_context_epoch (session_id text, baseline integer, snapshot text);
"""


@pytest.fixture
def db(tmp_path, monkeypatch):
    pfad = tmp_path / "opencode.db"
    con = sqlite3.connect(pfad)
    con.executescript(SCHEMA)
    con.execute("insert into session (id, parent_id, title, time_created, time_updated) values ('a', null, 'New session - 2027', 1, 1)")
    con.execute("insert into session (id, parent_id, title, time_created, time_updated) values ('kind', 'a', 'Unteragent', 2, 2)")
    con.execute("insert into message (id, session_id, data) values ('m1', 'a', '{}')")
    con.execute("insert into part (id, message_id, session_id, data) values ('p1', 'm1', 'a', ?)",
                (json.dumps({"type": "text", "text": "hallo"}),))
    con.execute("insert into todo (session_id, content) values ('a', 'was')")
    con.commit()
    con.close()
    monkeypatch.setattr(O, "DB", pfad)
    return pfad


def rest(pfad, tabelle, spalte="session_id"):
    con = sqlite3.connect(pfad)
    try:
        return [r[0] for r in con.execute(f"select {spalte} from {tabelle}")]
    finally:
        con.close()


def test_delete_raeumt_sitzung_und_unterhaltung(db):
    assert O.delete("oc-a") is True
    assert rest(db, "session", "id") == []
    assert rest(db, "part") == [] and rest(db, "message") == [] and rest(db, "todo") == []


def test_delete_nimmt_unteragenten_mit(db):
    O.delete("oc-a")
    assert "kind" not in rest(db, "session", "id")


def test_delete_meldet_wenn_nichts_geht(tmp_path, monkeypatch):
    monkeypatch.setattr(O, "DB", tmp_path / "fehlt.db")   # Datei gibt es nicht
    assert O.delete("oc-gibtnet") is False


def test_rename_schreibt(db):
    O.rename("oc-a", "Neuer Name")
    con = sqlite3.connect(db)
    try:
        assert con.execute("select title from session where id = 'a'").fetchone()[0] == "Neuer Name"
    finally:
        con.close()


def test_eigener_titel_steht_vor_dem_ersten_text(db):
    con = sqlite3.connect(db)
    con.execute("insert into message (id, session_id, data) values ('m9', 'b', '{}')")
    con.execute("insert into part (id, message_id, session_id, time_created, data) values ('p9', 'm9', 'b', 1, ?)",
                (json.dumps({"type": "text", "text": "erster Text"}),))
    con.execute("insert into session (id, parent_id, title, time_created, time_updated) values ('b', null, 'Eigener Titel', 3, 3)")
    con.commit(); con.close()
    titel = {s["id"]: s["title"] for s in O.list_sessions()}
    assert titel["oc-b"] == "Eigener Titel"
    assert titel["oc-a"] == "hallo"          # Platzhalter „New session …“: erster Text

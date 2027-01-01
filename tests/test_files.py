from claude_ui.files import attach_items


def test_ordner_dateien_bilder(tmp_path):
    (tmp_path / "o").mkdir(); (tmp_path / "a.png").write_bytes(b"x"); (tmp_path / "t.txt").write_text("hi")
    r = attach_items([tmp_path / "o", tmp_path / "a.png", tmp_path / "t.txt", tmp_path / "t.txt", tmp_path / "fehlt", None])
    assert [(i["name"], i["dir"]) for i in r] == [("o", True), ("a.png", False), ("t.txt", False)]
    assert r[1]["preview"].startswith("data:image/png;base64,") and "preview" not in r[2] and r[2]["size"] == 2

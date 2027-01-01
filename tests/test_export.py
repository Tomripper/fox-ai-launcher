"""Export für einen anderen Rechner: nichts Geheimes, nichts Flüchtiges, aber das ganze Programm."""
import zipfile
from pathlib import Path

import pytest

from claude_ui import export


@pytest.fixture
def quelle(tmp_path):
    (tmp_path / "claude_ui").mkdir()
    (tmp_path / "claude_ui" / "app.py").write_text("x")
    (tmp_path / "claude_ui" / "__pycache__").mkdir()
    (tmp_path / "claude_ui" / "__pycache__" / "app.pyc").write_bytes(b"x")
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "bin").mkdir()
    (tmp_path / "venv" / "bin" / "python").write_text("x")
    (tmp_path / "claude_ui" / "app.py.bak-20270101-1").write_text("alt")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("x")
    (tmp_path / "ANLEITUNG.md").write_text("an")
    return tmp_path


def test_packt_programm_ohne_ballast(quelle, tmp_path):
    ziel = tmp_path / "raus" / "paket.zip"
    info = export.write_zip(ziel, quelle)
    namen = zipfile.ZipFile(ziel).namelist()
    assert "fox-ai-launcher/ANLEITUNG.md" in namen
    assert "fox-ai-launcher/claude_ui/app.py" in namen
    assert "fox-ai-launcher/EXPORT-HINWEIS.txt" in namen
    assert not [n for n in namen if "venv/" in n or "__pycache__" in n or ".git/" in n or ".bak-" in n]
    assert info["files"] == 2 and len(info["sha256"]) == 64 and not info["verdaechtig"]


def test_endung_wird_ergaenzt(quelle, tmp_path):
    info = export.write_zip(tmp_path / "ohne-endung", quelle)
    assert info["path"].endswith(".zip") and Path(info["path"]).is_file()
    assert not Path(info["path"] + ".tmp").exists()


def test_schluesseldatei_wird_gemeldet(quelle):
    (quelle / "api-key.txt").write_text("geheim")
    assert export.verdaechtig(quelle) == ["api-key.txt"]


def test_hinweis_nennt_die_schritte():
    t = export.hinweis()
    assert "install.sh" in t and "Schlüssel" in t and "NICHT" in t


def test_vorschlag_hat_datum():
    assert export.vorschlag().startswith("fox-ai-launcher-") and export.vorschlag().endswith(".zip")

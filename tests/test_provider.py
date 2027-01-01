import json
import os
import stat

import pytest

from claude_ui import provider

KEY = "VENICE_INFERENCE_KEY_0123456789abcdefghijklmnopqrstuvwxyzABCD"


@pytest.fixture
def keys(tmp_path, monkeypatch):
    monkeypatch.setattr(provider, "KEY_FILE", tmp_path / "anthropic-api-key")
    monkeypatch.setattr(provider, "VENICE_KEY_FILE", tmp_path / "venice-api-key")
    return tmp_path


def test_venice_key_roundtrip(keys):
    assert provider.venice_key_info() == {"has_key": False, "hint": ""}
    info = provider.save_venice_key("  " + KEY + " \n")
    assert info == {"has_key": True, "hint": "…ABCD"}
    path = keys / "venice-api-key"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert provider.read_venice_key() == KEY
    assert provider.read_key() == ""          # Anthropic-Schlüssel bleibt unberührt
    assert provider.delete_venice_key()["has_key"] is False


def test_venice_key_rejects_anthropic_and_junk(keys):
    assert "Anthropic" in provider.save_venice_key("sk-ant-" + "x" * 40)["error"]
    assert "error" in provider.save_venice_key("kurz")
    assert provider.read_venice_key() == ""


def test_venice_env_points_to_local_translator(keys):
    provider.save_venice_key(KEY)
    env = provider.env_for("deepseek-v4-1-flash-1214", "abo")
    assert env["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:")
    assert KEY not in env.values()            # der echte Schlüssel geht nie an die CLI
    # Das Proxy-Token kommt über apiKeyHelper, damit es nicht in der Umgebung von Befehlen landet
    assert "ANTHROPIC_AUTH_TOKEN" not in env
    assert json.loads(provider.cli_settings("deepseek-v4-1-flash-1214", "abo"))["apiKeyHelper"].endswith("venice-proxy-token")
    assert env["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "deepseek-v4-1-flash-1214[1m]"
    assert "ANTHROPIC_API_KEY" not in env
    assert provider.cli_model("deepseek-v4-1-flash-1214") == "deepseek-v4-1-flash-1214[1m]"
    assert provider.cli_model("opus") == "opus"
    assert provider.cli_model(None) is None


def test_venice_model_mapping():
    assert provider._venice_model("deepseek-v4-1-flash-uncensored[1m]") == "deepseek-v4-1-flash-uncensored"
    assert provider._venice_model("claude-haiku-4-5") == provider.VENICE_DEFAULT


def test_signature_switches_between_kinds(keys):
    a = provider.signature("deepseek-v4-1-flash-1214", "abo")
    assert a != provider.signature("opus", "abo")
    assert a == provider.signature("deepseek-v4-1-flash-1214", "api")   # Claude-Zugang egal für Venice
    assert a == provider.signature("deepseek-v4-1-flash-uncensored", "abo")


def test_missing_key(keys):
    assert "Venice" in provider.missing_key("deepseek-v4-1-flash-1214", "abo")
    provider.save_venice_key(KEY)
    assert provider.missing_key("deepseek-v4-1-flash-1214", "abo") == ""
    assert provider.missing_key("opus", "abo") == ""
    assert "API-Schlüssel" in provider.missing_key("opus", "api")
    assert provider.missing_key("qwen4", "api") == ""


# ---------------------------------------------------------------- DeepSeek direkt (eigener Schlüssel von platform.deepseek.com)

DSKEY = "sk-0123456789abcdef0123456789abcdef"


@pytest.fixture
def dkeys(tmp_path, monkeypatch):
    monkeypatch.setattr(provider, "KEY_FILE", tmp_path / "anthropic-api-key")
    monkeypatch.setattr(provider, "VENICE_KEY_FILE", tmp_path / "venice-api-key")
    monkeypatch.setattr(provider, "DEEPSEEK_KEY_FILE", tmp_path / "deepseek-api-key")
    return tmp_path


def test_deepseek_key_roundtrip(dkeys):
    assert provider.deepseek_key_info() == {"has_key": False, "hint": ""}
    info = provider.save_deepseek_key("  " + DSKEY + " \n")
    assert info == {"has_key": True, "hint": "…cdef"}
    path = dkeys / "deepseek-api-key"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert provider.read_deepseek_key() == DSKEY
    assert provider.read_key() == "" and provider.read_venice_key() == ""    # andere Schlüssel unberührt
    assert provider.delete_deepseek_key()["has_key"] is False


def test_deepseek_key_rejects_other_providers_and_junk(dkeys):
    assert "Anthropic" in provider.save_deepseek_key("sk-ant-" + "x" * 40)["error"]
    assert "Venice" in provider.save_deepseek_key(KEY)["error"]
    assert "error" in provider.save_deepseek_key("kurz")
    assert provider.read_deepseek_key() == ""


def test_deepseek_models_do_not_collide_with_venice_or_qwen():
    assert provider.is_deepseek("deepseek-flash") and provider.is_deepseek("deepseek-v4-pro")
    assert not provider.is_venice("deepseek-flash") and not provider.is_venice("deepseek-v4-pro")
    assert not provider.is_deepseek("deepseek-v4-1-flash-1214") and not provider.is_deepseek("opus")
    assert not provider.is_deepseek(None)
    assert provider.cli_model("deepseek-flash") == "deepseek-flash"


def test_deepseek_env_goes_straight_to_deepseek(dkeys):
    provider.save_deepseek_key(DSKEY)
    env = provider.env_for("deepseek-v4-pro", "abo")
    assert env["ANTHROPIC_BASE_URL"] == "https://api.deepseek.com/anthropic"
    assert "ANTHROPIC_API_KEY" not in env                      # kommt über apiKeyHelper
    assert "deepseek-api-key" in json.loads(provider.cli_settings("deepseek-v4-pro", "abo"))["apiKeyHelper"]
    assert env["ANTHROPIC_DEFAULT_OPUS_MODEL"] == env["ANTHROPIC_DEFAULT_SONNET_MODEL"] == "deepseek-v4-pro"
    assert env["CLAUDE_CODE_SUBAGENT_MODEL"] == "deepseek-v4-pro"
    assert env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == "deepseek-flash"      # Hilfsanfragen (Titel …) bleiben billig
    assert env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] == "1000000"
    assert "ANTHROPIC_AUTH_TOKEN" not in env
    # Venice bleibt wie es war
    provider.save_venice_key(KEY)
    venv = provider.env_for("deepseek-v4-1-flash-1214", "abo")
    assert venv["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:")
    assert DSKEY not in venv.values()


def test_deepseek_signature_and_missing_key(dkeys):
    a = provider.signature("deepseek-flash", "abo")
    assert a == provider.signature("deepseek-flash", "api")
    assert a != provider.signature("deepseek-v4-pro", "abo")
    assert a != provider.signature("deepseek-v4-1-flash-1214", "abo")
    assert a != provider.signature("opus", "abo")
    assert "DeepSeek" in provider.missing_key("deepseek-flash", "abo")
    provider.save_deepseek_key(DSKEY)
    assert provider.missing_key("deepseek-flash", "abo") == ""
    assert provider.missing_key("deepseek-v4-pro", "api") == ""
    assert "Venice" in provider.missing_key("deepseek-v4-1-flash-1214", "abo")    # Venice braucht weiter seinen eigenen


# ---------------------------------------------------------------- Groq und Google Gemini (kostenlos, nur Pi)

GROQKEY = "gsk_" + "0123456789abcdefghijklmnopqrstuvwxyz"
GEMINIKEY = "AIzaSy" + "0123456789abcdefghijklmnopqrstuvwxyz"
GEMINIAQKEY = "AQ.Ab8RN" + "0123456789abcdefghijklmnopqrstuvwxyz"   # Form aus Google AI Studio


@pytest.fixture
def fkeys(tmp_path, monkeypatch):
    monkeypatch.setattr(provider, "GROQ_KEY_FILE", tmp_path / "groq-api-key")
    monkeypatch.setattr(provider, "GEMINI_KEY_FILE", tmp_path / "gemini-api-key")
    for model, attr in (("openai/gpt-oss-120b", "GROQ_KEY_FILE"), ("gemini-3.5-flash-lite", "GEMINI_KEY_FILE")):
        monkeypatch.setitem(provider.PI_API_MODELS, model, {**provider.PI_API_MODELS[model], "file": getattr(provider, attr)})
    return tmp_path


def test_groq_key_roundtrip(fkeys):
    assert provider.groq_key_info() == {"has_key": False, "hint": ""}
    info = provider.save_groq_key("  " + GROQKEY + " \n")
    assert info == {"has_key": True, "hint": "…wxyz"}
    assert stat.S_IMODE(os.stat(fkeys / "groq-api-key").st_mode) == 0o600
    assert provider.read_groq_key() == GROQKEY
    assert provider.read_gemini_key() == ""
    assert provider.delete_groq_key()["has_key"] is False


def test_gemini_key_roundtrip(fkeys):
    info = provider.save_gemini_key("  " + GEMINIKEY + " \n")
    assert info == {"has_key": True, "hint": "…wxyz"}
    assert stat.S_IMODE(os.stat(fkeys / "gemini-api-key").st_mode) == 0o600
    assert provider.read_gemini_key() == GEMINIKEY
    assert provider.read_groq_key() == ""
    assert provider.delete_gemini_key()["has_key"] is False


def test_gemini_key_accepts_aq_ab_form(fkeys):
    info = provider.save_gemini_key("\n " + GEMINIAQKEY + " \t")
    assert info == {"has_key": True, "hint": "…wxyz"}
    assert stat.S_IMODE(os.stat(fkeys / "gemini-api-key").st_mode) == 0o600
    assert provider.read_gemini_key() == GEMINIAQKEY


def test_free_api_keys_reject_other_providers_and_junk(fkeys):
    assert "Anthropic" in provider.save_groq_key("sk-ant-" + "x" * 40)["error"]
    assert "Groq" in provider.save_groq_key(GEMINIKEY)["error"]
    assert "Groq" in provider.save_groq_key(GEMINIAQKEY)["error"]
    assert "error" in provider.save_groq_key("kurz")
    assert "Anthropic" in provider.save_gemini_key("sk-ant-" + "x" * 40)["error"]
    assert "Gemini" in provider.save_gemini_key(GROQKEY)["error"]
    assert "error" in provider.save_gemini_key("kurz")
    assert "error" in provider.save_gemini_key("AIza" + "x" * 5)     # zu kurz
    assert "error" in provider.save_gemini_key("AQ" + "x" * 30)      # Punkt fehlt
    assert provider.read_groq_key() == "" and provider.read_gemini_key() == ""


def test_pi_api_models_and_missing_key(fkeys):
    groq, gemini = "openai/gpt-oss-120b", "gemini-3.5-flash-lite"
    assert provider.is_groq(groq) and not provider.is_groq(gemini)
    assert provider.is_gemini(gemini) and not provider.is_gemini(groq)
    assert provider.pi_api(groq)["api"] == "openai-completions"
    assert provider.pi_api(gemini)["api"] == "google-generative-ai"
    assert provider.env_for(groq, "api") == {} and provider.env_for(gemini, "abo") == {}
    assert provider.signature(groq, "abo") != provider.signature(gemini, "abo")
    assert "Groq" in provider.missing_key(groq, "abo")
    assert "Gemini" in provider.missing_key(gemini, "abo")
    provider.save_groq_key(GROQKEY)
    assert provider.missing_key(groq, "abo") == ""
    assert "Gemini" in provider.missing_key(gemini, "abo")
    provider.save_gemini_key(GEMINIKEY)
    assert provider.missing_key(gemini, "api") == ""


def test_schluessel_bleibt_aus_der_umgebung(dkeys, monkeypatch):
    """Standard: Schlüssel über apiKeyHelper; mit FOX_ENV_KEY=1 wieder über die Umgebung."""
    provider.save_deepseek_key(DSKEY)
    assert "ANTHROPIC_API_KEY" not in provider.env_for("deepseek-v4-pro", "abo")
    assert provider.cli_settings("deepseek-v4-pro", "abo")
    monkeypatch.setenv("FOX_ENV_KEY", "1")
    assert provider.cli_settings("deepseek-v4-pro", "abo") is None
    assert provider.env_for("deepseek-v4-pro", "abo")["ANTHROPIC_API_KEY"] == DSKEY
    assert provider.auth_value("deepseek-v4-pro", "abo") == DSKEY


def test_ohne_schluessel_kein_helper(keys, monkeypatch):
    monkeypatch.setattr(provider, "DEEPSEEK_KEY_FILE", keys / "kein-schluessel")
    assert provider.cli_settings("deepseek-flash", "abo") is None
    assert provider.cli_settings("opus", "api") is None
    assert provider.cli_settings("opus", "abo") is None      # Abo: Anmeldung, kein Schlüssel

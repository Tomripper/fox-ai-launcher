from claude_ui import costs
from claude_ui.costs import Costs

T = {"inputTokens": 1_000_000, "cacheCreationInputTokens": 0, "cacheReadInputTokens": 2_000_000, "outputTokens": 500_000}
NACHT = 1798650000 - 1798650000 % 86400 + 12 * 3600   # 12 Uhr UTC: keine Hauptzeit


def mk(tmp_path): return Costs(tmp_path / "c.jsonl", tmp_path / "p.json")


def test_usd_venice_und_deepseek(tmp_path):
    c = mk(tmp_path)
    assert abs(c.usd({"deepseek-v4-1-flash-1214[1m]": T}, NACHT) - (0.15 + 0.015 + 0.3)) < 1e-9
    assert abs(c.usd({"deepseek-flash": T}, NACHT) - (0.15 + 0.006 + 0.3)) < 1e-9
    assert c.usd({"unbekannt": T}, NACHT) is None


def test_hauptzeit():
    from datetime import datetime, timezone
    f = lambda *a: costs.is_peak(datetime(*a, tzinfo=timezone.utc).timestamp())
    assert f(2026, 12, 30, 7) and f(2026, 12, 30, 1) and not f(2026, 12, 30, 4) and not f(2026, 12, 30, 10) and not f(2027, 1, 2, 7)


def test_buch_chat_heute_und_neustart(tmp_path):
    c = mk(tmp_path); a = c.add("s1", "m1", {"deepseek-flash": T}, NACHT); c.add("s2", "m2", {"deepseek-flash": T}, NACHT)
    c.add("s1", "m0", {"deepseek-flash": T}, NACHT - 3 * 86400)
    assert abs(c.chat("s1") - 2 * a["usd"]) < 1e-9 and abs(c.today(NACHT) - 2 * a["usd"]) < 1e-9 and c.chat(None) == 0
    (tmp_path / "c.jsonl").open("a").write("kaputt\n")
    n = mk(tmp_path)
    assert len(n.rows) == 3 and set(n.by_message("s1")) == {"m0", "m1"} and c.add("s", "m", {"x": T}) is None


def test_runde_ist_differenz():
    vor = {"m": {"inputTokens": 5, "outputTokens": 1}}
    assert costs.turn_tokens({"m": {"inputTokens": 7, "outputTokens": 4}}, vor)["m"]["outputTokens"] == 3
    assert costs.turn_tokens(vor, vor) == {}


def test_antworten_der_anbieter():
    p = costs.parse_venice_prices({"data": [{"id": "a", "model_spec": {"pricing": {"input": {"usd": 1}, "output": {"usd": 2}}}}, {"id": "b"}]})
    assert p == {"a": (1.0, 1.0, 2.0)}
    assert costs.parse_venice_balance({"data": {"balances": {"USD": 3.5}}}) == 3.5 and costs.parse_venice_balance({}) is None
    assert costs.parse_deepseek_balance({"balance_infos": [{"currency": "USD", "total_balance": "4.20"}]}) == 4.2
    assert costs.balance("venice", "") is None

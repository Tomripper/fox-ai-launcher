from claude_ui.usage import parse_usage


def test_parse_usage_week_and_missing_five_hour():
    d = {"five_hour": None, "seven_day": {"utilization": 19.0, "resets_at": "2026-12-18T17:59:59.767236+00:00"}}
    u = parse_usage(d)
    assert u["seven_day"]["pct"] == 19 and u["seven_day"]["resets_at"] == 1797616799
    assert u["five_hour"] == {"pct": None, "resets_at": None, "status": "none"}


def test_parse_usage_five_hour_present():
    u = parse_usage({"five_hour": {"utilization": 42.6, "resets_at": None}, "seven_day": None})
    assert u["five_hour"]["pct"] == 43 and u["seven_day"]["pct"] is None

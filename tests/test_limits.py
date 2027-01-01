from claude_ui.limits import LimitTracker, context_state


def _i(t, u, r=None):
    return {"status": "allowed", "rate_limit_type": t, "utilization": u, "resets_at": r}


def test_five_hour_update():
    lt = LimitTracker()
    lt.update(_i("five_hour", 0.42, 1797100000))
    assert lt.snapshot()["five_hour"] == {"pct": 42, "resets_at": 1797100000, "status": "allowed"}


def test_unknown_window_none():
    s = LimitTracker().snapshot()
    assert s["five_hour"]["pct"] is None and s["seven_day"]["pct"] is None


def test_opus_window_raises_seven_day():
    lt = LimitTracker()
    lt.update(_i("seven_day", 0.30))
    lt.update(_i("seven_day_opus", 0.55))
    assert lt.snapshot()["seven_day"]["pct"] == 55
    lt.update(_i("seven_day_opus", 0.10))
    assert lt.snapshot()["seven_day"]["pct"] == 55


def test_context_state():
    assert context_state({"totalTokens": 42000, "maxTokens": 200000, "percentage": 21.0}) == {"total": 42000, "max": 200000, "pct": 21}


def test_context_state_empty():
    assert context_state({}) == {"total": 0, "max": 0, "pct": 0}


def test_unified_windows_fill_both_limits():
    t = LimitTracker()
    s = t.update({"status": "allowed", "rate_limit_type": "seven_day", "utilization": None, "resets_at": 5,
                  "windows": {"seven_day": {"utilization": 0.17, "resetsAt": 5, "status": "allowed"},
                              "five_hour": {"utilization": 0.4, "resetsAt": 3, "status": "allowed"}}})
    assert s["seven_day"]["pct"] == 17 and s["seven_day"]["resets_at"] == 5
    assert s["five_hour"]["pct"] == 40

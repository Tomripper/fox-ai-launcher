"""Stand von Nutzungslimit (5 Stunden / Woche) und Kontext."""


def _empty():
    return {"pct": None, "resets_at": None, "status": None}


class LimitTracker:
    def __init__(self):
        self._w = {"five_hour": _empty(), "seven_day": _empty()}

    def update(self, info: dict) -> dict:
        t = info.get("rate_limit_type")
        u = info.get("utilization")
        pct = round(u * 100) if isinstance(u, (int, float)) else None
        entry = {"pct": pct, "resets_at": info.get("resets_at"), "status": info.get("status")}
        for name, w in (info.get("windows") or {}).items():
            if name in self._w and isinstance(w, dict) and isinstance(w.get("utilization"), (int, float)):
                self._w[name] = {"pct": round(w["utilization"] * 100), "resets_at": w.get("resetsAt"),
                                 "status": w.get("status")}
        if pct is None:
            return self.snapshot()
        if t in ("five_hour", "seven_day"):
            self._w[t] = entry
        elif t in ("seven_day_opus", "seven_day_sonnet"):
            cur = self._w["seven_day"]["pct"]
            if pct is not None and (cur is None or pct > cur):
                self._w["seven_day"] = entry
        return self.snapshot()

    def snapshot(self) -> dict:
        return {k: dict(v) for k, v in self._w.items()}


def context_state(resp: dict) -> dict:
    resp = resp or {}
    return {"total": int(resp.get("totalTokens", 0) or 0), "max": int(resp.get("maxTokens", 0) or 0),
            "pct": round(resp.get("percentage", 0) or 0)}

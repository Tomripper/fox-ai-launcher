"""Kosten der DeepSeek-/Venice-Modelle: Preise, Kostenbuch (je Runde eine Zeile) und Restguthaben.

Gerechnet wird aus den Tokens, die die CLI nach jeder Runde meldet. Das ist eine Schätzung, verbindlich ist die Abrechnung des Anbieters."""
import json
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .venice import strip_suffix

BOOK = Path.home() / ".local" / "share" / "claude-ui" / "costs.jsonl"
PRICE_CACHE = Path.home() / ".cache" / "claude-ui" / "venice-prices.json"
VENICE = "https://api.venice.ai/api/v1"
DEEPSEEK = "https://api.deepseek.com"
# USD je 1 Mio Tokens: (Eingabe neu, Eingabe aus dem Zwischenspeicher, Ausgabe); Stand 30.12.2026
VENICE_PRICES = {"deepseek-v4-1-flash-1214": (0.15, 0.0075, 0.6), "deepseek-v4-1-flash-uncensored": (0.165, 0.004125, 0.66)}
DEEPSEEK_OFFPEAK = {"deepseek-flash": (0.15, 0.003, 0.6), "deepseek-v4-pro": (0.66, 0.022, 1.98)}


def is_peak(now: float) -> bool:
    """Hauptzeit bei DeepSeek (doppelter Preis): Mo-Fr 01-04 und 06-10 Uhr UTC. Chinesische Feiertage sind nicht berücksichtigt."""
    t = datetime.fromtimestamp(now, timezone.utc)
    return t.weekday() < 5 and (1 <= t.hour < 4 or 6 <= t.hour < 10)


def parse_venice_prices(d: dict) -> dict:
    out = {}
    for m in d.get("data") or []:
        p = (m.get("model_spec") or {}).get("pricing") or {}
        try:
            i, o = float(p["input"]["usd"]), float(p["output"]["usd"])
            out[m["id"]] = (i, float((p.get("cache_input") or {}).get("usd", i)), o)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _get(url: str, key: str = "", timeout: float = 15) -> dict:
    h = {"User-Agent": "claude-ui", "Accept": "application/json"}
    if key:
        h["Authorization"] = "Bearer " + key
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return json.loads(r.read().decode())


def parse_venice_balance(d: dict) -> float | None:
    b = (d.get("data") or {}).get("balances") or {}
    v = b.get("USD", b.get("usd"))
    return float(v) if v is not None else None


def parse_deepseek_balance(d: dict) -> float | None:
    for b in d.get("balance_infos") or []:
        if b.get("currency") == "USD":
            return float(b["total_balance"])
    return None


def turn_tokens(now: dict | None, before: dict | None) -> dict:
    """Verbrauch dieser Runde je Modell: Differenz der von der CLI aufsummierten Werte (enthält auch Unter-Agenten)."""
    out = {}
    for model, u in (now or {}).items():
        b = (before or {}).get(model) or {}
        d = {k: max(0, int(u.get(k) or 0) - int(b.get(k) or 0))
             for k in ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens")}
        if any(d.values()):
            out[model] = d
    return out


def from_usage(model: str, u: dict | None) -> dict:
    u = u or {}
    return {model: {"inputTokens": int(u.get("input_tokens") or 0), "outputTokens": int(u.get("output_tokens") or 0),
                    "cacheReadInputTokens": int(u.get("cache_read_input_tokens") or 0),
                    "cacheCreationInputTokens": int(u.get("cache_creation_input_tokens") or 0)}}


class Costs:
    def __init__(self, book: Path | None = None, price_cache: Path | None = None):
        self.book, self.price_cache = book or BOOK, price_cache or PRICE_CACHE
        self.venice = dict(VENICE_PRICES)
        self._lock = threading.Lock()
        try:
            self.venice.update({k: tuple(v) for k, v in json.loads(self.price_cache.read_text()).items()})
        except (OSError, ValueError, AttributeError, TypeError):
            pass
        self.rows = []
        try:
            for line in self.book.read_text().splitlines():
                try:
                    r = json.loads(line)
                    if isinstance(r, dict) and "usd" in r and "at" in r:
                        self.rows.append(r)
                except ValueError:
                    continue
        except OSError:
            pass

    def refresh_prices(self) -> None:
        try:
            fresh = parse_venice_prices(_get(VENICE + "/models?type=text"))
            if fresh:
                self.venice.update(fresh)
                self.price_cache.parent.mkdir(parents=True, exist_ok=True)
                self.price_cache.write_text(json.dumps(fresh))
        except Exception:
            pass

    def price(self, model: str, now: float):
        model = strip_suffix(model)
        if model in DEEPSEEK_OFFPEAK:
            f = 2 if is_peak(now) else 1
            return tuple(p * f for p in DEEPSEEK_OFFPEAK[model])
        return self.venice.get(model)

    def usd(self, tokens: dict, now: float) -> float | None:
        """Summe über alle Modelle; None, wenn für eines kein Preis bekannt ist (lieber keine Zahl als eine falsche)."""
        total = 0.0
        for model, u in tokens.items():
            p = self.price(model, now)
            if p is None:
                return None
            total += ((u["inputTokens"] + u["cacheCreationInputTokens"]) * p[0] + u["cacheReadInputTokens"] * p[1]
                      + u["outputTokens"] * p[2]) / 1e6
        return total

    def add(self, sid: str, msg: str, tokens: dict, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        usd = self.usd(tokens, now)
        if not tokens or usd is None:
            return None
        row = {"at": int(now), "sid": sid, "msg": msg, "usd": round(usd, 8),
               "in": sum(u["inputTokens"] + u["cacheCreationInputTokens"] + u["cacheReadInputTokens"] for u in tokens.values()),
               "out": sum(u["outputTokens"] for u in tokens.values()), "models": [strip_suffix(m) for m in tokens]}
        with self._lock:
            self.rows.append(row)
            self.book.parent.mkdir(parents=True, exist_ok=True)
            with open(self.book, "a") as f:
                f.write(json.dumps(row) + "\n")
        return row

    def chat(self, sid: str | None) -> float:
        return sum(r["usd"] for r in self.rows if sid and r.get("sid") == sid)

    def today(self, now: float | None = None) -> float:
        day = datetime.fromtimestamp(time.time() if now is None else now).date()
        return sum(r["usd"] for r in self.rows if datetime.fromtimestamp(r["at"]).date() == day)

    def by_message(self, sid: str) -> dict:
        return {r["msg"]: r for r in self.rows if r.get("sid") == sid and r.get("msg")}


def balance(kind: str, key: str) -> float | None:
    """Restguthaben in USD; None, wenn der Anbieter nichts meldet."""
    if not key:
        return None
    try:
        if kind == "venice":
            return parse_venice_balance(_get(VENICE + "/api_keys/rate_limits", key))
        return parse_deepseek_balance(_get(DEEPSEEK + "/user/balance", key))
    except Exception:
        return None

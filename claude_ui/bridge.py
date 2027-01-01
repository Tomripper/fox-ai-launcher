"""Verbindet die Web-Oberfläche (JSON-Befehle) mit dem Runner; Sitzungs-Schlüssel, Nur-Lesen, Benachrichtigungen."""
import asyncio
import json
import os
import time
import uuid
from pathlib import Path
from typing import Callable

from claude_agent_sdk import delete_session, rename_session

from . import account, costs, export, opencode_client, pi_client, profile, provider, usage
from .sessions import is_busy_elsewhere, list_ui_sessions, load_history, session_path

RECHECK_SECONDS = 10
LIMITS_CACHE = Path.home() / ".cache" / "claude-ui" / "limits.json"
OWN_WRITES_ALTER = 6 * 3600      # Sekunden: ältere eigene Schreibzeiten sind für die Erkennung nicht mehr nötig

# Befehle der Schlüsselverwaltung: Name -> Aktionen (die Antwort geht unter demselben Namen zurück)
KEY_BEFEHLE = {
    "apikey": {"save": provider.save_key, "delete": provider.delete_key, "info": provider.key_info},
    "venicekey": {"save": provider.save_venice_key, "delete": provider.delete_venice_key, "info": provider.venice_key_info},
    "deepseekkey": {"save": provider.save_deepseek_key, "delete": provider.delete_deepseek_key, "info": provider.deepseek_key_info},
    "ockey": {"save": provider.save_oc_key, "delete": provider.delete_oc_key, "info": provider.oc_key_info},
    "groqkey": {"save": provider.save_groq_key, "delete": provider.delete_groq_key, "info": provider.groq_key_info},
    "geminikey": {"save": provider.save_gemini_key, "delete": provider.delete_gemini_key, "info": provider.gemini_key_info},
    "zaikey": {"save": provider.save_zai_key, "delete": provider.delete_zai_key, "info": provider.zai_key_info},
    "kilokey": {"save": provider.save_kilo_key, "delete": provider.delete_kilo_key, "info": provider.kilo_key_info},
}


def session_busy(session_id: str, own_writes: dict) -> bool:
    p = session_path(session_id)
    return bool(p) and is_busy_elsewhere(p, own_writes, time.time())


class Bridge:
    def __init__(self, post: Callable[[dict], None], notify: Callable[[str, str, str], None], runner,
                 loop: asyncio.AbstractEventLoop):
        self.post = post
        self.notify = notify
        self.runner = runner
        self.loop = loop
        self.visible: str | None = None
        self.session_ids: dict[str, str] = {}
        self.cwds: dict[str, str] = {}
        self.own_writes: dict[str, float] = {}
        self.opened: set[str] = set()
        self._rechecks: dict[str, asyncio.Task] = {}
        self.open_url: Callable[[str], None] | None = None
        self.withdraw: Callable[[str], None] | None = None
        self.alias: dict[str, str] = {}      # echte Sitzungs-ID -> Schlüssel (für neue Sitzungen)
        self.readonly: set[str] = set()
        self.account_status: Callable[[], dict] = account.status
        self.account_action: Callable[[str], None] = account.action
        self.fetch_usage: Callable[[], dict | None] = usage.fetch
        self.last_limits: dict = {}
        self.look: Callable[[dict], None] | None = None
        self.pick: Callable[[str], None] | None = None
        self.save_dialog: Callable[[str], None] | None = None   # Speichern-Dialog (Export)
        self.costs = costs.Costs()
        self._balance: dict[str, tuple[float, float | None]] = {}   # Anbieter -> (Zeit, Guthaben)
        self._prices_at = 0.0
        self.start_cwd = os.getcwd() or os.path.expanduser("~")   # Ordner, in dem die App gestartet wurde

    @property
    def states(self) -> dict[str, str]:
        """Zustand je Sitzung – geführt vom Runner, hier nur gelesen."""
        return self.runner.states

    # --- aus der Oberfläche -------------------------------------------------------------
    def handle(self, raw: str) -> None:
        try:
            cmd = json.loads(raw)
            if not isinstance(cmd, dict) or "cmd" not in cmd:
                raise ValueError
        except Exception:
            self.post({"type": "error", "key": None, "message": "Ungültiger Befehl"})
            return
        coro = self.dispatch(cmd)
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            self.loop.create_task(coro)
        else:
            asyncio.run_coroutine_threadsafe(coro, self.loop)

    async def dispatch(self, cmd: dict) -> None:
        c = cmd.get("cmd")
        try:
            if c in KEY_BEFEHLE:
                await self._key(c, cmd, KEY_BEFEHLE[c])
            elif c == "list":
                await self._list()
            elif c == "show":
                self.visible = cmd.get("key")
                await self._reap()
            elif c == "open":
                await self._open(cmd["id"])
            elif c == "new":
                key = "new-" + uuid.uuid4().hex[:8]
                cwd = os.path.expanduser(cmd.get("cwd") or self.start_cwd)
                self.cwds[key] = cwd
                self.visible = key
                self.post({"type": "opened", "key": key, "cwd": cwd, "title": "Neue Sitzung", "harness": getattr(self.runner, "harness", "claude")})
                await self._reap()
                if await self.runner.open(key, None, cwd):
                    self.opened.add(key)
            elif c == "send":
                key = cmd["key"]
                stale = getattr(self.runner, "stale", lambda _k: False)
                if key in self.opened and stale(key) and self.states.get(key) not in ("working", "waiting"):
                    self.opened.discard(key)          # Modellart gewechselt (Claude/Qwen, Abo/API): neu verbinden
                    await self.runner.close(key)
                if key not in self.opened and not await self._reconnect(key):
                    return
                atts = [a for a in (cmd.get("attachments") or []) if isinstance(a, dict)]
                ev = {"type": "user_text", "key": key, "text": cmd.get("text", "")}
                if atts:
                    ev["files"] = [str(a.get("name", "")) for a in atts]
                self.post(ev)
                if atts:
                    await self.runner.send(key, cmd.get("text", ""), atts)
                else:
                    await self.runner.send(key, cmd.get("text", ""))
            elif c == "look":
                if self.look:
                    self.look(cmd)
            elif c == "harness":
                self.runner.harness = "pi" if cmd.get("value") == "pi" else "oc" if cmd.get("value") == "oc" else "claude"
                self.post({"type": "harness", "value": self.runner.harness, "pi": bool(await asyncio.to_thread(pi_client.find_pi))})
            elif c == "pick":
                if self.pick:
                    self.pick("folders" if cmd.get("kind") == "folders" else "files")
            elif c == "export":
                # erster Schritt: Ort wählen (Dialog im Fenster), zweiter: schreiben
                if cmd.get("action") == "write" and cmd.get("path"):
                    self.post({"type": "exported", **await asyncio.to_thread(export.write_zip, str(cmd["path"]))})
                elif self.save_dialog:
                    self.save_dialog(export.vorschlag())
            elif c == "start":
                self.post({"type": "start", "cwd": self.start_cwd})
            elif c == "profile":
                if cmd.get("action") == "save":
                    p = await asyncio.to_thread(profile.save, cmd.get("name"), cmd.get("email"))
                else:
                    p = await asyncio.to_thread(profile.load)
                self.post({"type": "profile", **p})
            elif c == "costs":
                await self._post_costs(cmd.get("key"))
            elif c == "stop":
                await self.runner.stop(cmd["key"])
            elif c == "answer":
                await self.runner.answer(cmd["key"], cmd["request_id"], cmd.get("decision", "deny"), cmd.get("answers"))
            elif c == "model":
                await self.runner.set_model(cmd.get("value"))
                if provider.is_qwen(self.runner.model):
                    self.post({"type": "qwen", **await asyncio.to_thread(provider.qwen_status)})
            elif c == "auth":
                self.runner.auth = "api" if cmd.get("value") == "api" else "abo"
                self.post({"type": "apikey", "auth": self.runner.auth, **provider.key_info()})
            elif c == "qwen":
                self.post({"type": "qwen", **await asyncio.to_thread(provider.qwen_status)})
            elif c == "vision":
                on = bool(cmd.get("value"))
                self.post({"type": "qwen", **await asyncio.to_thread(provider.qwen_status), "switching": True, "vision": on})
                rc = await asyncio.to_thread(provider.set_vision, on)
                st = await asyncio.to_thread(provider.qwen_status)
                self.post({"type": "qwen", **st, "switching": False})
                if rc != 0:
                    self.post({"type": "error", "key": None, "message": "Qwen ließ sich nicht neu starten (Log: $XDG_RUNTIME_DIR/qwen-ctl.log)"})
            elif c == "link":
                url = str(cmd.get("url", ""))
                if url.lower().startswith(("https://", "http://", "mailto:")) and self.open_url:
                    self.open_url(url)
            elif c == "effort":
                await self.runner.set_effort(cmd.get("value") or "")
                # freie Sitzungen neu verbinden lassen (beim nächsten Senden), arbeitende behalten
                for k in list(self.opened):
                    if self.states.get(k) not in ("working", "waiting"):
                        self.opened.discard(k)
                        await self.runner.close(k)
            elif c == "rename":
                key = cmd["key"]
                title = " ".join(str(cmd.get("title", "")).split())[:200]
                if not title:
                    return
                sid = self.session_ids.get(key) or (None if key.startswith("new-") else key)
                if sid:
                    await asyncio.to_thread(pi_client.rename if sid.startswith("pi-") else opencode_client.rename if sid.startswith("oc-") else rename_session, sid, title)
                self.post({"type": "renamed", "key": key, "title": title})
            elif c == "delete":
                await self._delete(cmd["key"])
            elif c == "limits":
                fresh = await asyncio.to_thread(self.fetch_usage)
                if fresh:
                    self.last_limits = {}  # frische Werte ersetzen alles, auch ein weggefallenes Limit
                    self._limits(fresh)
                    return
                try:
                    cached = json.loads(LIMITS_CACHE.read_text())
                    self.last_limits = {k: v for k, v in cached.items() if k != "at"}
                    self.post({"type": "limits", **cached})
                except Exception:
                    pass
            elif c == "account":
                st = await asyncio.to_thread(self.account_status)
                self.post({"type": "account", **st})
            elif c in ("login", "logout", "settings"):
                await asyncio.to_thread(self.account_action, c)
                if c == "logout":
                    self.post({"type": "account", **await asyncio.to_thread(self.account_status)})
            elif c == "mode":
                await self.runner.set_mode(cmd.get("value"))
            elif c == "project_free":
                await self.runner.set_project_free(cmd.get("value"))
            else:
                self.post({"type": "error", "key": None, "message": "Ungültiger Befehl"})
        except Exception as e:
            self.post({"type": "error", "key": cmd.get("key"), "message": str(e)})

    # --- Kosten (nur DeepSeek und Venice) ------------------------------------------------
    def _with_costs(self, sid: str, items: list[dict]) -> list[dict]:
        """Kostenzeilen wieder unter die Antworten setzen, zu denen sie gehören."""
        rows, out = self.costs.by_message(sid), []
        for i, it in enumerate(items):
            out.append(it)
            u = it.get("uuid")
            if u in rows and not (i + 1 < len(items) and items[i + 1].get("uuid") == u):
                out.append({"type": "cost", **rows[u]})
        return out

    async def _post_costs(self, key: str | None, max_age: float = 120) -> None:
        kind = "venice" if provider.is_venice(self.runner.model) else "deepseek" if provider.is_deepseek(self.runner.model) else ""
        if not kind:
            return
        if time.time() - self._prices_at > 86400:
            self._prices_at = time.time()
            await asyncio.to_thread(self.costs.refresh_prices)
        at, bal = self._balance.get(kind, (0.0, None))
        if time.time() - at > max_age:
            read = provider.read_venice_key if kind == "venice" else provider.read_deepseek_key
            bal = await asyncio.to_thread(costs.balance, kind, read())
            self._balance[kind] = (time.time(), bal)
        self.post({"type": "costs", "key": key, "chat": self.costs.chat(self.session_ids.get(key)),
                   "today": self.costs.today(), "balance": bal})

    async def _delete(self, key: str) -> None:
        sid = self.session_ids.get(key) or (None if key.startswith("new-") else key)
        if self.states.get(key) in ("working", "waiting"):
            self.post({"type": "error", "key": key, "message": "Es arbeitet noch in dieser Sitzung – erst stoppen"})
            return
        if sid and await asyncio.to_thread(session_busy, sid, self.own_writes):
            self.post({"type": "error", "key": key, "message": "Sitzung ist gerade im Terminal aktiv – nicht gelöscht"})
            return
        self.opened.discard(key)
        await self.runner.close(key)
        if sid:
            loeschen = (pi_client.delete if sid.startswith("pi-") else opencode_client.delete
                       if sid.startswith("oc-") else delete_session)
            try:
                weg = await asyncio.to_thread(loeschen, sid)
            except Exception:
                weg = False
            if weg is False:   # nichts gelöscht: Sitzung bliebe sonst beim nächsten Start wieder da
                self.post({"type": "error", "key": key,
                           "message": "Sitzung ließ sich nicht von der Platte löschen"})
                if await self.runner.open(key, sid, self.cwds.get(key) or self.start_cwd):
                    self.opened.add(key)
                return
            self.alias.pop(sid, None)
        for d in (self.session_ids, self.cwds):
            d.pop(key, None)
        self.readonly.discard(key)
        if self.visible == key:
            self.visible = None
        self.post({"type": "deleted", "key": key})

    async def _reap(self) -> None:
        """Nur die sichtbare Sitzung (und arbeitende) behalten einen laufenden Client."""
        for k in list(self.opened):
            if k != self.visible and self.states.get(k) not in ("working", "waiting"):
                self.opened.discard(k)
                await self.runner.close(k)

    async def _reconnect(self, key: str) -> bool:
        sid = self.session_ids.get(key)
        cwd = self.cwds.get(key) or os.path.expanduser("~")
        if key in self.readonly:
            return False
        if sid and await asyncio.to_thread(session_busy, sid, self.own_writes):
            self.readonly.add(key)
            self.post({"type": "readonly", "key": key, "value": True})
            return False
        if await self.runner.open(key, sid, cwd):
            self.opened.add(key)
            return True
        return False

    async def _key(self, name: str, cmd: dict, eintrag: dict) -> None:
        """Schlüssel speichern, löschen oder nur den Stand melden (Dateizugriff im Thread)."""
        aktion = cmd.get("action")
        if aktion == "save":
            info = await asyncio.to_thread(eintrag["save"], str(cmd.get("value") or ""))
        elif aktion == "delete":
            info = await asyncio.to_thread(eintrag["delete"])
        else:
            info = await asyncio.to_thread(eintrag["info"])
        zusatz = {"auth": self.runner.auth} if name == "apikey" else {}
        self.post({"type": name, **zusatz, **info})

    async def _list(self) -> None:
        """Sitzungsliste; Lesen von Platte und SDK laufen im Thread, damit der Loop frei bleibt."""
        self._prune_own_writes()
        items = await asyncio.to_thread(list_ui_sessions, own_writes=self.own_writes)
        for it in items:
            it["key"] = self.alias.get(it["id"], it["id"])
        self.post({"type": "sessions", "items": items})

    def _prune_own_writes(self) -> None:
        """Eigene Schreibzeiten vergessen, die für die Erkennung „woanders in Benutzung“ zu alt sind."""
        grenze = time.time() - OWN_WRITES_ALTER
        for sid, at in list(self.own_writes.items()):
            if at < grenze:
                self.own_writes.pop(sid, None)

    async def _history(self, key: str, sid: str, cwd: str) -> None:
        """Verlauf einer Sitzung samt Kostenzeilen an die Oberfläche."""
        items = await asyncio.to_thread(load_history, sid, cwd)
        self.post({"type": "history", "key": key, "items": self._with_costs(sid, items)})

    async def _open(self, sid: str) -> None:
        key = self.alias.get(sid, sid)
        self.visible = key
        await self._reap()
        info = next((s for s in await asyncio.to_thread(list_ui_sessions, own_writes=self.own_writes) if s["id"] == sid), None)
        cwd = (info or {}).get("cwd") or os.path.expanduser("~")
        self.cwds[key] = cwd
        self.session_ids[key] = sid
        self.post({"type": "opened", "key": key, "cwd": cwd, "title": (info or {}).get("title", ""), "harness": "pi" if sid.startswith("pi-") else "oc" if sid.startswith("oc-") else "claude"})
        if key != sid:
            return  # eigene neue Sitzung: Ansicht ist schon da
        await self._history(key, sid, cwd)
        if key in self.opened:
            self.post({"type": "readonly", "key": key, "value": False})
            return
        if await asyncio.to_thread(session_busy, sid, self.own_writes):
            self.readonly.add(key)
            self.post({"type": "readonly", "key": key, "value": True})
            if key not in self._rechecks:
                self._rechecks[key] = asyncio.get_running_loop().create_task(self._recheck(key, sid, cwd))
            return
        self.readonly.discard(key)
        self.post({"type": "readonly", "key": key, "value": False})
        if await self.runner.open(key, sid, cwd):
            self.opened.add(key)

    async def _recheck(self, key, sid, cwd):
        try:
            while await asyncio.to_thread(session_busy, sid, self.own_writes):
                await asyncio.sleep(RECHECK_SECONDS)
            await self._history(key, sid, cwd)
            self.readonly.discard(key)
            self.post({"type": "readonly", "key": key, "value": False})
            if key == self.visible and await self.runner.open(key, sid, cwd):
                self.opened.add(key)
        finally:
            self._rechecks.pop(key, None)

    # --- vom Runner ---------------------------------------------------------------------
    def on_runner_event(self, ev: dict) -> None:
        key = ev.get("key")
        t = ev.get("type")
        if key and key in self.session_ids:
            self.own_writes[self.session_ids[key]] = time.time()
        if t == "session_id":
            self.session_ids[key] = ev["session_id"]
            self.own_writes[ev["session_id"]] = time.time()
            if ev["session_id"] != key:
                self.alias[ev["session_id"]] = key
        elif t == "status":
            self.states[key] = ev["state"]   # dieselbe Ablage wie im Runner
            if ev["state"] in ("working", "idle") and self.withdraw:
                self.withdraw(key)
        elif t == "disconnected":
            self.opened.discard(key)  # beim nächsten Senden neu verbinden
            return
        if t == "turn_tokens":
            row = self.costs.add(self.session_ids.get(key) or key, ev.get("msg", ""), ev["tokens"])
            if row:
                self.post({"type": "cost", "key": key, **row})
            self.loop.create_task(self._post_costs(key, 20))
            return
        if t == "limits":
            self._limits({k: v for k, v in ev.items() if k != "type"})
            return
        self.post(ev)
        if t == "permission_request" and key != self.visible:
            self.notify(key, "Rückfrage: es wartet auf dich", ev.get("summary") or ev.get("tool", ""))
            self.post({"type": "badge", "key": key, "state": "waiting"})

    def _limits(self, windows: dict) -> None:
        """Bekannte Werte behalten, wenn eine Meldung für ein Fenster nichts sagt; speichern und anzeigen."""
        merged = dict(self.last_limits)
        for name, w in windows.items():
            if name == "at":
                continue
            if isinstance(w, dict) and (w.get("pct") is not None or w.get("status") == "none" or name not in merged):
                merged[name] = w
        self.last_limits = merged
        ev = {**merged, "at": int(time.time() * 1000)}
        try:
            LIMITS_CACHE.parent.mkdir(parents=True, exist_ok=True)
            LIMITS_CACHE.write_text(json.dumps(ev))
        except OSError:
            pass
        self.post({"type": "limits", **ev})

    def busy(self) -> bool:
        return any(s in ("working", "waiting") for s in list(self.states.values()))

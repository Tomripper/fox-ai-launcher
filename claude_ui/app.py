"""Fenster: GTK4/libadwaita mit WebKit-Ansicht; Backend-asyncio in eigenem Thread."""
import asyncio
import json
import re
import sys
import threading
from pathlib import Path
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("WebKit", "6.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit  # noqa: E402

APP_ID = "de.alchemyfox.ClaudeUI"
WEB = Path(__file__).resolve().parent / "web"


class ClaudeApp(Adw.Application):
    def __init__(self, demo: bool):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.demo = demo
        self.win = None
        self.view = None
        self.loop = None
        self.bridge = None
        self.runner = None
        self.quitting = False
        act = Gio.SimpleAction.new("show-session", GLib.VariantType.new("s"))
        act.connect("activate", self._on_show_session)
        self.add_action(act)

    # --- Backend --------------------------------------------------------------------
    def _start_backend(self):
        from .bridge import Bridge
        from .runner import Runner, aufraeumen

        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, name="claude-backend", daemon=True).start()
        threading.Thread(target=aufraeumen, name="claude-aufraeumen", daemon=True).start()   # alte Sicherungen/Uploads
        self.runner = Runner(lambda ev: self.bridge.on_runner_event(ev))
        self.bridge = Bridge(self.post, self.notify, self.runner, self.loop)
        self.bridge.open_url = lambda url: GLib.idle_add(self._open_url, url)
        self.bridge.look = lambda d: GLib.idle_add(self._look, d)
        self.bridge.pick = lambda kind: GLib.idle_add(self._pick, kind)
        self.bridge.save_dialog = lambda name: GLib.idle_add(self._save_as, name)
        self.bridge.withdraw = lambda key: GLib.idle_add(self.withdraw_notification, "perm-" + key)

    def _look(self, d):
        """Fensterrahmen und Vergrößerung an das gewählte Aussehen anpassen."""
        farbe = lambda k, std: d.get(k) if re.fullmatch(r"#[0-9a-fA-F]{6}", str(d.get(k))) else std
        self.css.load_from_string("headerbar.claude { background: %s; color: %s; box-shadow: none; min-height: 34px; }"
                                  % (farbe("side", "#14110e"), farbe("text", "#cdc0a5")))
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_LIGHT if d.get("light") else Adw.ColorScheme.FORCE_DARK)
        try:
            self.view.set_zoom_level(min(2.0, max(0.5, float(d.get("zoom") or 1))))
        except (TypeError, ValueError):
            pass
        return False

    # --- Dateien und Ordner -----------------------------------------------------------
    def _attach(self, files) -> bool:
        paths = [f.get_path() for f in files if f and f.get_path()]
        if not paths:
            return False
        from .files import attach_items
        threading.Thread(target=lambda: self.post({"type": "attach", "items": attach_items(paths)}), daemon=True).start()
        return True

    def _pick(self, kind):
        dlg = Gtk.FileDialog(title="Projektordner wählen" if kind == "folders" else "Dateien oder Bilder anhängen", modal=True)

        def done(d, res):
            try:
                if kind == "folders":
                    ordner = d.select_folder_finish(res)
                else:
                    lst = d.open_multiple_finish(res)
            except GLib.Error:
                return   # abgebrochen
            if kind == "folders":
                self._pick_project(ordner)
                return
            self._attach([lst.get_item(i) for i in range(lst.get_n_items())])
        (dlg.select_folder if kind == "folders" else dlg.open_multiple)(self.win, None, done)
        return False

    def _save_as(self, name):
        """Speichern-Dialog für den Export (ohne Schlüssel); der Pfad geht zurück an die Oberfläche."""
        dlg = Gtk.FileDialog(title="Export speichern", modal=True)
        dlg.set_initial_name(name)

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return   # abgebrochen
            p = f.get_path() if f is not None else None
            if p:
                self.post({"type": "export_path", "path": p})
        dlg.save(self.win, None, done)
        return False

    def _pick_project(self, f):
        """Gewählter Ordner wird der Projektordner (bleibt, bis ein anderer gewählt wird)."""
        p = f.get_path() if f is not None else None
        if p:
            self.post({"type": "pick_folder", "path": p})
        return False

    def _drop_target(self):
        """Fängt Dateien ab, bevor die Webansicht sie sieht; so kommen auch Ordner und echte Pfade an."""
        t = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        t.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

        def enter(*_a):
            self.post({"type": "dragging", "on": True})
            return Gdk.DragAction.COPY

        def drop(_t, value, _x, _y):
            self.post({"type": "dragging", "on": False})
            return self._attach(value.get_files())
        t.connect("enter", enter)
        t.connect("leave", lambda *_a: self.post({"type": "dragging", "on": False}))
        t.connect("drop", drop)
        return t

    def _open_url(self, url):
        try:
            Gio.AppInfo.launch_default_for_uri(url, None)
        except GLib.Error:
            pass
        return False

    def post(self, ev: dict):
        """Thread-sicher: schickt ein Ereignis an die Oberfläche."""
        js = "window.ui && window.ui.receive(" + json.dumps(ev, ensure_ascii=False, default=str) + ")"
        GLib.idle_add(self._eval, js)

    def _eval(self, js):
        if self.view is not None:
            self.view.evaluate_javascript(js, -1, None, None, None, None, None)
        return False

    def notify(self, key: str, title: str, body: str):
        def show():
            n = Gio.Notification.new(title)
            n.set_body(body or "")
            n.set_default_action_and_target_value("app.show-session", GLib.Variant.new_string(key))
            self.send_notification("perm-" + key, n)
            return False
        GLib.idle_add(show)

    def _on_show_session(self, _action, param):
        key = param.get_string()
        if self.win:
            self.win.present()
        self.withdraw_notification("perm-" + key)
        self.post({"type": "focus", "key": key})

    # --- Fenster ----------------------------------------------------------------------
    def do_activate(self):
        if self.win:
            self.win.present()
            return
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        Gtk.Window.set_default_icon_name("fox-ai-launcher")
        if not self.demo:
            self._start_backend()
        self.win = Adw.ApplicationWindow(application=self, title="Fox AI Launcher", default_width=1200, default_height=800)
        self.view = WebKit.WebView()
        self.view.set_background_color(_rgba("#1b1713"))
        ucm = self.view.get_user_content_manager()
        ucm.register_script_message_handler("backend", None)
        ucm.connect("script-message-received::backend", self._on_message)
        self.view.connect("decide-policy", self._on_policy)
        if not self.demo:
            self.view.add_controller(self._drop_target())
        # Titelleiste mit Minimieren/Maximieren/Schließen, farblich wie die Oberfläche
        css = self.css = Gtk.CssProvider()
        css.load_from_string("headerbar.claude { background: #14110e; color: #cdc0a5; box-shadow: none;"
                             " border-bottom: 1px solid #ffffff0d; min-height: 36px; }"
                             " headerbar.claude windowtitle .title { font-weight: 500; font-size: 13px; }")
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        bar = Adw.HeaderBar()
        bar.add_css_class("claude")
        bar.set_title_widget(Gtk.Label(label=""))
        tv = Adw.ToolbarView()
        tv.add_top_bar(bar)
        tv.set_content(self.view)
        self.win.set_content(tv)
        self.win.connect("close-request", self._on_close)
        page = WEB / ("demo.html" if self.demo else "index.html")
        self.view.load_uri(page.as_uri())
        self.win.present()

    def _on_message(self, _ucm, value):
        if self.bridge is None:
            return
        try:
            raw = value.to_string()
        except Exception:
            return
        self.bridge.handle(raw)

    def _on_policy(self, _view, decision, kind):
        if kind == WebKit.PolicyDecisionType.NAVIGATION_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri() or ""
            if not _im_webordner(uri):   # nur Dateien aus dem Programmordner, keine Pfad-Ausbrüche
                decision.ignore()
                return True
        elif kind == WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:
            decision.ignore()
            return True
        return False

    def _on_close(self, _win):
        if self.quitting or self.bridge is None:
            return False
        if self.bridge.busy():
            dlg = Adw.AlertDialog(heading="Es wird noch gearbeitet – trotzdem beenden?",
                                  body="Laufende Arbeit wird abgebrochen.")
            dlg.add_response("cancel", "Abbrechen")
            dlg.add_response("quit", "Trotzdem beenden")
            dlg.set_response_appearance("quit", Adw.ResponseAppearance.DESTRUCTIVE)
            dlg.set_default_response("cancel")
            dlg.set_close_response("cancel")
            dlg.connect("response", lambda _d, r: r == "quit" and self._shutdown(5.0))
            dlg.present(self.win)
            return True
        self._shutdown(2.0)
        return True

    def _shutdown(self, timeout: float):
        self.quitting = True
        self.win.set_visible(False)
        fut = asyncio.run_coroutine_threadsafe(self.runner.stop_all(timeout), self.loop)

        def wait():
            try:
                fut.result(timeout + 3)
            except Exception:
                pass
            GLib.idle_add(self.quit)
        threading.Thread(target=wait, daemon=True).start()


def _im_webordner(uri: str) -> bool:
    """Zeigt die Adresse auf eine Datei im Programmordner (WEB)?"""
    if not uri.startswith("file:"):
        return False
    try:
        return Path(unquote(urlparse(uri).path)).resolve().is_relative_to(WEB)
    except (OSError, ValueError):
        return False


def _rgba(hexcolor):
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk
    c = Gdk.RGBA()
    c.parse(hexcolor)
    return c


def main(argv: list[str]) -> int:
    demo = "--demo" in argv
    app = ClaudeApp(demo)
    return app.run([a for a in argv if a != "--demo"])


if __name__ == "__main__":
    sys.exit(main(sys.argv))

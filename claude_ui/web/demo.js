// Demo: spielt alle Zustände der Oberfläche durch (ohne Backend)
(function () {
  const now = Date.now();
  const R = (ev) => ui.receive(ev);
  R({ type: "sessions", items: [
    { id: "s1", title: "Wanduhr – Sekundenzeiger glätten", cwd: "/var/home/bazzite/Projekte/Wanduhr", modified: now - 5 * 60000, busy_elsewhere: false },
    { id: "s2", title: "Widget Ringe gleichmäßig verteilen", cwd: "/var/home/bazzite", modified: now - 3 * 3600000, busy_elsewhere: false },
    { id: "s3", title: "Terminal-Sitzung (gerade aktiv)", cwd: "/var/home/bazzite", modified: now - 20000, busy_elsewhere: true },
    { id: "s4", title: "Alte Sitzung", cwd: "/tmp", modified: now - 4 * 86400000, busy_elsewhere: false },
  ] });
  R({ type: "opened", key: "s1", cwd: "/var/home/bazzite/Projekte/Wanduhr", title: "Wanduhr – Sekundenzeiger glätten" });
  R({ type: "history", key: "s1", items: [
    { type: "user_text", text: "Der Sekundenzeiger springt. Kannst du ihn flüssig machen?" },
    { type: "thinking", text: "Die Uhr nutzt setInterval(1000). Besser requestAnimationFrame." },
    { type: "assistant_text", text: "Klar. Ich schaue mir zuerst `clock.js` an." },
    { type: "tool_use", id: "t1", name: "Bash", input: { command: "grep -n setInterval clock.js" }, summary: "grep -n setInterval clock.js" },
    { type: "tool_result", tool_use_id: "t1", content: "12:  setInterval(tick, 1000);", is_error: false },
    { type: "tool_use", id: "t2", name: "Read", input: { file_path: "/nicht/da.js" }, summary: "/nicht/da.js" },
    { type: "tool_result", tool_use_id: "t2", content: "File does not exist.", is_error: true },
  ] });
  R({ type: "readonly", key: "s1", value: false });
  R({ type: "context", key: "s1", total: 42000, max: 200000, pct: 21 });
  R({ type: "limits", five_hour: { pct: 42, resets_at: Math.floor(now / 1000) + 7200, status: "allowed" }, seven_day: { pct: 18, resets_at: Math.floor(now / 1000) + 3 * 86400, status: "allowed" } });
  R({ type: "user_text", key: "s1", text: "Mach es bitte mit requestAnimationFrame." });
  R({ type: "status", key: "s1", state: "working" });
  const parts = ["Ich ersetze ", "das Intervall durch eine ", "**Animationsschleife**:\n\n```js\nfunction loop(t) {\n  draw(t);\n  requestAnimationFrame(loop);\n}\n```\n"];
  parts.forEach((p) => R({ type: "text_delta", key: "s1", text: p }));
  R({ type: "assistant_text", key: "s1", text: parts.join("") });
  R({ type: "tool_use", key: "s1", id: "t3", name: "Edit", input: { file_path: "clock.js", old_string: "setInterval(tick, 1000);", new_string: "requestAnimationFrame(loop);" }, summary: "clock.js" });
  R({ type: "permission_request", key: "s1", request_id: "r1", tool: "Edit", input: { file_path: "clock.js", old_string: "setInterval(tick, 1000);", new_string: "requestAnimationFrame(loop);" }, summary: "clock.js" });
  R({ type: "status", key: "s1", state: "waiting" });
  R({ type: "permission_request", key: "s1", request_id: "r2", tool: "AskUserQuestion", summary: "", input: { questions: [
    { question: "Wie soll der Zeiger laufen?", header: "Zeiger", multiSelect: false, options: [
      { label: "Flüssig", description: "60 Bilder pro Sekunde" }, { label: "Tickend", description: "wie eine Bahnhofsuhr" }, { label: "Schleichend", description: "mit kurzer Pause bei 12" } ] },
    { question: "Was soll zusätzlich angezeigt werden?", header: "Extras", multiSelect: true, options: [
      { label: "Datum" }, { label: "Wochentag" } ] } ] } });
  R({ type: "badge", key: "s2", state: "waiting" });
  R({ type: "error", key: "s1", message: "Beispiel: Claude CLI nicht angemeldet" });
  // Nur-Lesen-Sitzung vorbereiten (Klick auf s3 zeigt Banner)
  R({ type: "opened", key: "s3", cwd: "/var/home/bazzite", title: "Terminal-Sitzung (gerade aktiv)" });
  R({ type: "history", key: "s3", items: [{ type: "user_text", text: "hallo" }, { type: "assistant_text", text: "Hallo! Woran arbeiten wir?" }] });
  R({ type: "readonly", key: "s3", value: true });
  ui.show(location.hash === "#readonly" ? "s3" : "s1");
})();

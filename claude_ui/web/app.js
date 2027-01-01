"use strict";
// Oberfläche: empfängt Ereignisse über ui.receive(ev), sendet Befehle über send(obj).

// Freiwillige Spenden (Stripe-Zahlungslink, 1 CHF aufwärts)
const DONATE = "https://buy.stripe.com/3cI14p0lUfvDf6OgYygw000";

function send(obj) {
  if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.backend) {
    window.webkit.messageHandlers.backend.postMessage(JSON.stringify(obj));
  } else {
    console.log("send", JSON.stringify(obj));
    (window.demoSent = window.demoSent || []).push(obj);
  }
}

const $ = (id) => document.getElementById(id);
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Markdown: rohes HTML wird nur als Text gezeigt, Links nur http(s)/mailto
if (window.marked) {
  marked.use({
    gfm: true, breaks: false,
    renderer: {
      html(token) { return esc(token.raw || token.text || ""); },
      link(token) {
        const href = String(token.href || "");
        const text = this.parser.parseInline(token.tokens);
        if (!/^(https?:|mailto:)/i.test(href)) return text;
        return `<a href="${esc(href)}" title="${esc(href)}">${text}</a>`;
      },
      image(token) { return esc(token.text || "[Bild]"); },
    },
  });
}
function md(text) {
  const div = el("div", "b");
  try { div.innerHTML = window.marked ? marked.parse(String(text || "")) : esc(text); }
  catch (e) { div.textContent = text; }
  if (window.hljs) div.querySelectorAll("pre code").forEach((c) => { try { hljs.highlightElement(c); } catch (e) {} });
  return div;
}

function relTime(ms) {
  if (!ms) return "";
  const d = (Date.now() - ms) / 1000;
  if (d < 60) return "gerade eben";
  if (d < 3600) return `vor ${Math.floor(d / 60)} Min.`;
  if (d < 86400) return `vor ${Math.floor(d / 3600)} Std.`;
  if (d < 172800) return "gestern";
  return new Date(ms).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "2-digit" });
}
function shortCwd(c) {
  if (!c) return "";
  return c.replace(/^\/(var\/)?home\/[^/]+/, "~");
}
const usd = (n) => "$" + (n >= 1 ? n.toFixed(2) : n >= 0.01 ? n.toFixed(3) : n.toFixed(4));

// Kurze Einblendung unten mittig; verschwindet von selbst.
let toastTimer = 0;
function toast(inhalt, ms) {
  const t = $("toast");
  t.replaceChildren();
  if (typeof inhalt === "string") t.textContent = inhalt; else t.append(inhalt);
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; t.replaceChildren(); }, ms || 8000);
}
function kTok(n) { return n >= 1000 ? Math.round(n / 1000) + "K" : String(n || 0); }
function fmtReset(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return "zurückgesetzt " + d.toLocaleString("de-DE", { weekday: "short", hour: "2-digit", minute: "2-digit" });
}

// --- Symbole ---
const SVG = {
  plus: '<path d="M10 4v12M4 10h12" stroke="#000" stroke-width="1.8" stroke-linecap="round"/>',
  side: '<rect x="3" y="4" width="14" height="12" rx="2.5" fill="none" stroke="#000" stroke-width="1.5"/><path d="M8 4v12" stroke="#000" stroke-width="1.5"/>',
  up: '<path d="M10 16V4M5 9l5-5 5 5" fill="none" stroke="#000" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
  stop: '<rect x="5" y="5" width="10" height="10" rx="2" fill="#000"/>',
  down: '<path d="M6 8l4 4 4-4" fill="none" stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  right: '<path d="M8 6l4 4-4 4" fill="none" stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  check: '<path d="M4.5 10.5l3.5 3.5 7.5-8" fill="none" stroke="#000" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
  folder: '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5h3.2l1.6 1.8h6.2A1.5 1.5 0 0 1 17 8.3v6.2a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 3 14.5z" fill="none" stroke="#000" stroke-width="1.5"/>',
  hand: '<path d="M10 3l6 2.5v4c0 3.6-2.6 6.3-6 7.5-3.4-1.2-6-3.9-6-7.5v-4z" fill="none" stroke="#000" stroke-width="1.5" stroke-linejoin="round"/>',
  edit: '<path d="M4 16l1-4 8-8 3 3-8 8zM11 6l3 3" fill="none" stroke="#000" stroke-width="1.5" stroke-linejoin="round"/>',
  plan: '<path d="M5 5h10M5 10h10M5 15h6" stroke="#000" stroke-width="1.6" stroke-linecap="round"/>',
  tool: '<path d="M4 6l4 4-4 4M10 14h6" fill="none" stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  gear: '<circle cx="10" cy="10" r="2.6" fill="none" stroke="#000" stroke-width="1.5"/><path d="M10 2.5v2.2M10 15.3v2.2M2.5 10h2.2M15.3 10h2.2M4.7 4.7l1.6 1.6M13.7 13.7l1.6 1.6M4.7 15.3l1.6-1.6M13.7 6.3l1.6-1.6" stroke="#000" stroke-width="1.5" stroke-linecap="round"/>',
  chart: '<path d="M4 16V9M10 16V4M16 16v-5" stroke="#000" stroke-width="1.8" stroke-linecap="round"/>',
  dots: '<circle cx="5" cy="10" r="1.5" fill="#000"/><circle cx="10" cy="10" r="1.5" fill="#000"/><circle cx="15" cy="10" r="1.5" fill="#000"/>',
  pin: '<path d="M12.5 3l4.5 4.5-3 1-3 3 .5 3.5-1.5 1.5-3-3L4 17.5 2.5 16l4-3-3-3L5 8.5l3.5.5 3-3z" fill="none" stroke="#000" stroke-width="1.4" stroke-linejoin="round"/>',
  pen: '<path d="M4 16l1-4 8-8 3 3-8 8zM11 6l3 3" fill="none" stroke="#000" stroke-width="1.5" stroke-linejoin="round"/>',
  trash: '<path d="M4 6h12M8 6V4h4v2M6 6l1 10h6l1-10" fill="none" stroke="#000" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>',
  spark: '<path d="M11 2L4 11.5h5L8 18l7.5-9.5h-5z" fill="#000"/>',
  clip: '<path d="M14.5 9.5l-5 5a3 3 0 0 1-4.3-4.3l6-6a2 2 0 0 1 2.9 2.9l-5.8 5.8a1 1 0 0 1-1.5-1.4l5-5" fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round"/>',
  user: '<circle cx="10" cy="7" r="3.2" fill="none" stroke="#000" stroke-width="1.5"/><path d="M4 17c.8-3 3.2-4.5 6-4.5s5.2 1.5 6 4.5" fill="none" stroke="#000" stroke-width="1.5" stroke-linecap="round"/>',
  think: '<circle cx="10" cy="9" r="5" fill="none" stroke="#000" stroke-width="1.5"/><path d="M8 16h4" stroke="#000" stroke-width="1.5" stroke-linecap="round"/>',
  deepseek: '<rect x="3" y="3" width="14" height="14" rx="4" fill="none" stroke="#000" stroke-width="1.6"/><path d="M7.5 6.5h2.8a3.5 3.5 0 0 1 0 7H7.5z" fill="none" stroke="#000" stroke-width="1.5" stroke-linejoin="round"/>',
  venice: '<rect x="3" y="3" width="14" height="14" rx="4" fill="none" stroke="#000" stroke-width="1.6"/><path d="M7 6.5l3 7 3-7" fill="none" stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  export: '<path d="M10 3v8M6.8 8.2L10 11.4l3.2-3.2M4 13v2.5A1.5 1.5 0 0 0 5.5 17h9a1.5 1.5 0 0 0 1.5-1.5V13" fill="none" stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  heart: '<path d="M10 16.5s-6-3.7-6-8a3.2 3.2 0 0 1 6-1.4A3.2 3.2 0 0 1 16 8.5c0 4.3-6 8-6 8z" fill="none" stroke="#000" stroke-width="1.5" stroke-linejoin="round"/>',
};
function icon(name, size) {
  const s = el("span", "ico");
  const svg = `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20'>${SVG[name]}</svg>`;
  s.style.setProperty("--m", `url("data:image/svg+xml;utf8,${encodeURIComponent(svg)}")`);
  if (size) { s.style.width = s.style.height = size + "px"; }
  return s;
}

// --- Einstellungen (Modell, Effort, Modus) ---
const MODELS = [
  { v: "", t: "Standardmodell", d: "Wie in Claude Code eingestellt" },
  { v: "opus", t: "Opus", d: "Am stärksten für komplexe Aufgaben" },
  { v: "sonnet", t: "Sonnet", d: "Schnell und klug für den Alltag" },
  { v: "haiku", t: "Haiku", d: "Am schnellsten für einfache Aufgaben" },
];
const QWEN_MODELS = [
  { v: "qwen4-uncensored-xs", t: "Qwen Uncensored XS · 64K", d: "Lokal, schnellste Uncensored-Fassung" },
  { v: "qwen4-uncensored-xs-128k", t: "Qwen Uncensored XS · 128K", d: "Lokal, langer Kontext (langsamer)" },
  { v: "qwen4-uncensored-m", t: "Qwen Uncensored M · 64K", d: "Lokal, etwas genauer" },
  { v: "qwen4-uncensored-m-128k", t: "Qwen Uncensored M · 128K", d: "Lokal, genauer + langer Kontext" },
  { v: "qwen4", t: "Qwen 4 offiziell · 64K", d: "Lokal, am schnellsten" },
  { v: "qwen4-128k", t: "Qwen 4 offiziell · 128K", d: "Lokal, langer Kontext" },
];
const DEEPSEEK_MODELS = [
  { v: "deepseek-v4-1-flash-1214", t: "DeepSeek V4.1 Flash", d: "Über Venice.ai · 1M Kontext · liest Bilder" },
  { v: "deepseek-v4-1-flash-uncensored", t: "DeepSeek V4.1 Flash Uncensored", d: "Über Venice.ai · 1M Kontext · ohne Filter" },
];
const OC_MODELS = [
  { v: "deepseek-v4.1-flash-free", t: "DeepSeek V4.1 Flash Free", d: "OpenCode, kostenlos · 200K Kontext · liest Bilder" },
  { v: "big-pickle", t: "Big Pickle Free", d: "OpenCode, kostenlos · 200K Kontext · Denkmodell" },
  { v: "hy4-flash-free", t: "Hy4.1 Flash Free", d: "OpenCode, kostenlos · 1M Kontext" },
  { v: "flint-v1.1-free", t: "Flint 1.1 Free", d: "OpenCode, kostenlos · 256K Kontext" },
  { v: "iceman-free", t: "Iceman Free", d: "OpenCode, kostenlos · 256K Kontext" },
  { v: "mimo-v2.6-flash-free", t: "MiMo-V2.6-Flash Free", d: "OpenCode, kostenlos · 200K Kontext" },
  { v: "nemotron-3.5-lightning-free", t: "Nemotron 3.5 Lightning Free", d: "OpenCode, kostenlos · 256K Kontext" },
  { v: "nemotron-3.5-super-vl-free", t: "Nemotron 3.5 Super VL Free", d: "OpenCode, kostenlos · 1M Kontext · liest Bilder" },
  { v: "muse-ember-1.1-free", t: "Muse Ember 1.1 Free", d: "OpenCode, kostenlos · 1M Kontext" },
];
const DEEPSEEK_DIRECT_MODELS = [
  { v: "deepseek-flash", t: "DeepSeek V4.1 Flash (direkt)", d: "Eigener DeepSeek-Schlüssel · 1M Kontext · liest Bilder · günstig" },
  { v: "deepseek-v4-pro", t: "DeepSeek V4 Pro (direkt)", d: "Eigener DeepSeek-Schlüssel · 1M Kontext · stärker · liest keine Bilder" },
];
const GROQ_MODELS = [
  { v: "openai/gpt-oss-120b", t: "GPT-OSS 120B (Groq)", d: "Groq, kostenloser Tarif · 128K Kontext · sehr schnell · nur Pi" },
];
const GEMINI_MODELS = [
  { v: "gemini-3.5-flash-lite", t: "Gemini 3.5 Flash-Lite", d: "Google AI Studio, kostenloser Tarif · 60K Kontext · liest Bilder · nur Pi" },
];
const ZAI_MODELS = [
  { v: "glm-4.7-flash", t: "GLM-4.7-Flash (Z.ai)", d: "Z.ai, kostenloser Tarif · 128K Kontext · Denkmodell · nur Pi" },
];
const KILO_MODELS = [
  { v: "kilo-auto/free", t: "Kilo Auto Free", d: "Kilo.ai, kostenloser Tarif · 128K Kontext · nur Pi" },
];
const isQwen = (v) => QWEN_MODELS.some((m) => m.v === v);
const isDeepseek = (v) => DEEPSEEK_MODELS.some((m) => m.v === v) || DEEPSEEK_DIRECT_MODELS.some((m) => m.v === v);
const isOc = (v) => OC_MODELS.some((m) => m.v === v);
const isGroq = (v) => GROQ_MODELS.some((m) => m.v === v);
const isGemini = (v) => GEMINI_MODELS.some((m) => m.v === v);
const isZai = (v) => ZAI_MODELS.some((m) => m.v === v);
const isKilo = (v) => KILO_MODELS.some((m) => m.v === v);
const isClaude = (v) => !isQwen(v) && !isDeepseek(v) && !isOc(v) && !isGroq(v) && !isGemini(v) && !isZai(v) && !isKilo(v);
const ALL_MODELS = MODELS.concat(QWEN_MODELS, DEEPSEEK_MODELS, DEEPSEEK_DIRECT_MODELS, GROQ_MODELS, GEMINI_MODELS, ZAI_MODELS, KILO_MODELS, OC_MODELS);
const EFFORTS = [
  { v: "", t: "Standard" }, { v: "low", t: "Niedrig" }, { v: "medium", t: "Mittel" },
  { v: "high", t: "Hoch" }, { v: "xhigh", t: "Sehr hoch" }, { v: "max", t: "Max" },
];
const MODES = [
  { v: "default", t: "Nachfragen", d: "Claude fragt vor Änderungen und Befehlen", i: "hand" },
  { v: "acceptEdits", t: "Änderungen annehmen", d: "Dateiänderungen ohne Nachfrage, Befehle mit", i: "edit" },
  { v: "auto", t: "Automatik", d: "Läuft ohne Nachfrage. Fragt nur, bevor etwas gelöscht oder überschrieben wird", i: "spark" },
  { v: "plan", t: "Plan-Modus", d: "Erst planen und zeigen, nichts ändern", i: "plan" },
];
function loadPrefs() {
  const std = { model: "", effort: "", mode: "default", auth: "abo", harness: "claude", theme: "gold", accent: "", size: "m", serif: "serif", wide: false, bar: true, projfree: false, projdir: "" };
  let p;
  try { p = Object.assign(std, JSON.parse(localStorage.getItem("prefs") || "{}")); }
  catch (e) { p = std; }
  if (p.model === "auto") p.model = "deepseek-v4-1-flash-uncensored";   // „Free zuerst“ wurde entfernt
  return p;
}
const prefs = loadPrefs();
function savePrefs() { try { localStorage.setItem("prefs", JSON.stringify(prefs)); } catch (e) {} }

// --- Aufklappmenü ---
const menu = {
  open(anchor, build) {
    const m = $("menu");
    if (!m.hidden && m.anchor === anchor) { this.close(); return; }
    m.replaceChildren();
    build(m);
    m.anchor = anchor;
    m.hidden = false;
    m.style.maxHeight = "";
    const r = anchor.getBoundingClientRect();
    const mw = m.offsetWidth;
    let left = Math.min(r.left, window.innerWidth - mw - 8);
    const below = anchor.closest("#session-list");
    // Platz über und unter dem Knopf; das Menü kommt auf die größere Seite und scrollt, wenn es nicht passt
    const spaceAbove = r.top - 16, spaceBelow = window.innerHeight - r.bottom - 16;
    const down = below ? (spaceBelow >= Math.min(m.offsetHeight, 260) || spaceBelow >= spaceAbove) : spaceAbove < Math.min(m.offsetHeight, 260) && spaceBelow > spaceAbove;
    const room = Math.max(160, down ? spaceBelow : spaceAbove);
    m.style.maxHeight = room + "px";
    const mh = m.offsetHeight;
    const top = down ? r.bottom + 6 : r.top - mh - 6;
    m.style.left = Math.max(8, left) + "px";
    m.style.top = Math.max(8, top) + "px";
    const f = m.querySelector("input"); if (f) { f.focus(); f.select(); }
  },
  close() {
    const m = $("menu"); m.hidden = true; m.anchor = null;
    document.querySelectorAll(".sess.menu-open").forEach((x) => x.classList.remove("menu-open"));
  },
  item(m, { t, d, on, i, click, cls, off }) {
    const b = el("button", "m-item" + (on ? " on" : "") + (cls ? " " + cls : ""));
    if (i) b.append(icon(i));
    const tx = el("div", "m-text");
    tx.append(el("div", "m-t", t));
    if (d) tx.append(el("div", "m-d", d));
    const c = icon("check"); c.classList.add("check");
    b.append(tx, c);
    b.disabled = !!off;
    b.onclick = () => { click(); this.close(); };
    m.append(b);
  },
};

const ui = {
  sessions: [],
  deleting: new Map(),   // gerade direkt gelöschte Sitzungen (für Rückholen bei Ablehnung)
  views: {},        // key -> {chat, stream, cards, readonly, title, cwd, ctx, perms, pending}
  states: {},       // key -> idle | working | waiting
  badges: {},
  current: null,
  draftCwd: prefs.projdir || "",   // Projektordner; bleibt bis ein anderer gewählt wird (vom Server nur, wenn leer)
  pendingFirst: null,
  profile: { name: "", email: "" },

  view(key) {
    if (!this.views[key]) {
      const chat = el("div", "view");
      this.views[key] = { chat, stream: null, cards: {}, readonly: false, title: "", cwd: "", ctx: null, perms: {}, queue: [], paused: false, sending: false };
    }
    return this.views[key];
  },

  // Startseite: neue Sitzung, noch nichts gesendet
  home() {
    this.current = null;
    document.body.classList.add("home");
    $("chat").replaceChildren();
    $("title").textContent = ""; $("subtitle").textContent = "";
    this.greet();
    $("input").placeholder = "Wie kann ich dir heute helfen?";
    this.renderChips(); this.renderCtx(); this.renderInput(); this.renderList(); ribbon.render();
    $("input").focus();
  },

  show(key) {
    this.current = key;
    document.body.classList.remove("home");
    const v = this.view(key);
    $("chat").replaceChildren(v.chat);
    $("title").textContent = v.title || "Sitzung";
    $("subtitle").textContent = shortCwd(v.cwd);
    $("input").placeholder = "Antworten …";
    delete this.badges[key];
    if (!v.lastAt) { const s0 = this.sessions.find((x) => (x.key || x.id) === key); if (s0 && s0.modified) v.lastAt = s0.modified; }
    this.renderChips(); this.renderCtx(); this.renderInput(); this.renderList(); ribbon.render();
    this.scroll(true);
    send({ cmd: "show", key });
    askCosts();
  },

  scroll(force) {
    const c = $("chat");
    if (force || c.scrollHeight - c.scrollTop - c.clientHeight < 160) c.scrollTop = c.scrollHeight;
  },

  // --- Seitenleiste ---
  renderList() {
    const list = $("session-list");
    list.replaceChildren();
    const keys = new Set();
    const items = [];
    for (const k of Object.keys(this.views)) {
      if (k.startsWith("new-") && !this.sessions.some((s) => s.key === k || s.id === k)) {
        items.push({ id: k, title: this.views[k].title || "Neue Sitzung", cwd: this.views[k].cwd, modified: Date.now() });
      }
    }
    items.push(...this.sessions);
    const pins = loadPins();
    const rows = [];
    for (const s0 of items) {
      const s = Object.assign({}, s0, { id: s0.key || s0.id });
      if (keys.has(s.id)) continue;
      keys.add(s.id);
      rows.push(s);
    }
    const pinned = rows.filter((s) => pins.includes(s.id));
    const rest = rows.filter((s) => !pins.includes(s.id));
    if (pinned.length) { list.append(el("div", "side-label", "Angeheftet")); pinned.forEach((s) => list.append(this.row(s, true))); }
    list.append(el("div", "side-label", "Zuletzt"));
    rest.forEach((s) => list.append(this.row(s, false)));
  },

  row(s, isPinned) {
    const row = el("div", "sess" + (s.id === this.current ? " active" : ""));
    const st = this.states[s.id] || (s.busy_elsewhere ? "busy" : "idle");
    row.title = [s.title, [relTime(s.modified), shortCwd(s.cwd)].filter(Boolean).join(" · "),
      { working: "arbeitet", waiting: "wartet auf dich", busy: "gerade im Terminal aktiv" }[st]].filter(Boolean).join("\n");
    const t = el("span", "t", s.title || "(ohne Titel)");
    row.append(t);
    if (s.harness === "pi" || (this.views[s.id] || {}).harness === "pi") row.append(el("span", "pi-tag", "Pi"));
    if (st === "waiting" || this.badges[s.id]) row.append(el("span", "wait", "wartet"));
    if (st !== "idle") row.append(el("span", "dot " + st));
    const more = el("button", "more");
    more.title = "Optionen";
    more.append(icon("dots", 16));
    more.onclick = (e) => {
      e.stopPropagation();
      row.classList.add("menu-open");
      menu.open(more, (m) => sessionMenu(m, s, isPinned, row, t));
    };
    row.append(more);
    const del = el("button", "del");
    del.title = "Löschen (ohne Rückfrage)";
    del.append(icon("trash", 15));
    del.onclick = (e) => { e.stopPropagation(); deleteSession(s.id); };
    row.append(del);
    row.onclick = () => { if (!row.querySelector("input.rename")) this.openSession(s.id); };
    return row;
  },

  openSession(id) {
    if (this.views[id] && this.views[id].loaded) { this.show(id); return; }
    send({ cmd: "open", id });
  },

  // --- Eingabe und Chips ---
  greet() {
    const h = new Date().getHours();
    $("greet-text").textContent = (h < 11 ? "Guten Morgen" : h < 18 ? "Guten Tag" : "Guten Abend") + (this.profile.name ? ", " + this.profile.name : "");
  },
  renderChips() {
    const v = this.current ? this.view(this.current) : null;
    const cwd = $("cwd-chip");
    const ziel = v ? v.cwd : this.draftCwd;
    const lbl = v && this.draftCwd && this.draftCwd !== v.cwd ? shortCwd(v.cwd) + " → " + shortCwd(this.draftCwd) : shortCwd(ziel);
    cwd.replaceChildren(icon("folder"), el("span", "lbl", lbl || "~"));
    cwd.title = v ? "Projektordner der nächsten Sitzung: " + (this.draftCwd || "~") + " (diese Sitzung läuft in " + (v.cwd || "~") + ")"
                  : "Projektordner wählen: " + (this.draftCwd || "~");
    const hc = $("harness-chip"), hv = HARNESS.find((h) => h.v === (v ? v.harness : prefs.harness)) || HARNESS[0];
    hc.replaceChildren(icon(hv.v === "pi" ? "spark" : "gear"), el("span", "lbl", hv.t));
    hc.disabled = !!v; hc.title = v ? "Diese Sitzung läuft mit " + hv.t : "Womit neue Sitzungen arbeiten";
    const mode = MODES.find((m) => m.v === prefs.mode) || MODES[0];
    const mc = $("mode-chip");
    mc.replaceChildren(icon(mode.i), el("span", "lbl", mode.t));
    mc.classList.toggle("active-mode", mode.v !== "default");
    const model = ALL_MODELS.find((m) => m.v === prefs.model) || MODELS[0];
    const eff = EFFORTS.find((e) => e.v === prefs.effort) || EFFORTS[0];
    const ch = $("model-chip");
    ch.replaceChildren(el("span", "lbl", model.t + (eff.v ? " · " + eff.t : "") +
      (isQwen(prefs.model) && ui.qwen && ui.qwen.vision === false ? " · ohne Bilder" : "") +
      (isClaude(prefs.model) && prefs.auth === "api" ? " · API" : "")), icon("down", 14));
    if (modal.kind === "settings") modal.render();
  },

  renderInput() {
    const v = this.current ? this.view(this.current) : null;
    const ro = !!(v && v.readonly);
    const st = this.states[this.current] || "idle";
    $("banner").hidden = !ro;
    $("input").disabled = ro;
    const btn = $("send-btn");
    const busy = st === "working" || st === "waiting", has = !!$("input").value.trim() || !!attach.items.length;
    $("stop-btn").hidden = !(busy && has);
    this.renderQueue();
    if (busy && has) {   // während Claude arbeitet: Nachricht einreihen
      btn.replaceChildren(icon("up", 18)); btn.className = "send"; btn.title = "Einreihen: wird gesendet, sobald die Antwort fertig ist"; btn.disabled = ro;
    } else if (busy) {
      btn.replaceChildren(icon("stop", 14)); btn.className = "send stop"; btn.title = "Stoppen"; btn.disabled = !v;
    } else {
      btn.replaceChildren(icon("up", 18)); btn.className = "send"; btn.title = "Senden";
      btn.disabled = ro || !has;
    }
  },

  submit() {
    const key = this.current;
    const inp = $("input");
    const text = inp.value.trim();
    const atts = attach.take();
    if (!key) {
      if ((!text && !atts.length) || this.pendingFirst) { attach.restore(atts); return; }
      this.pendingFirst = { text, atts };
      send({ cmd: "new", cwd: this.draftCwd || "~" });
      inp.value = ""; autoGrow(); this.renderInput();
      return;
    }
    const st = this.states[key] || "idle";
    const v = this.view(key), busy = st === "working" || st === "waiting";
    if (!text && !atts.length) { if (busy) this.stop(key); return; }
    if (v.readonly) { attach.restore(atts); return; }
    if (busy || v.sending || v.pending) v.queue.push({ text, atts });
    else { v.paused = false; this.sendMsg(key, text, atts); }
    inp.value = "";
    autoGrow(); this.renderInput();
  },
  stop(key) {
    const v = this.view(key);
    if (v.queue.length) v.paused = true;   // Eingereihtes nicht gleich hinterherschicken
    send({ cmd: "stop", key });
    this.renderQueue();
  },
  // Nächste eingereihte Nachricht schicken, sobald die Sitzung frei ist
  drain(key) {
    const v = this.view(key);
    if (v.paused || v.sending || v.pending || !v.queue.length || (this.states[key] || "idle") !== "idle") return;
    const q = v.queue.shift();
    this.sendMsg(key, q.text, q.atts);
    if (key === this.current) this.renderInput();
  },
  renderQueue() {
    const box = $("queue"), key = this.current, v = key ? this.view(key) : null;
    box.replaceChildren();
    box.hidden = !(v && v.queue.length);
    if (box.hidden) return;
    const head = el("div", "q-head");
    head.append(el("span", "", (v.paused ? "Angehalten" : "Eingereiht") + " (" + v.queue.length + ")"));
    if (v.paused) {
      const go = el("button", "btn", "Weiter senden");
      go.onclick = () => { v.paused = false; this.drain(key); this.renderInput(); };
      head.append(go);
    }
    box.append(head);
    v.queue.forEach((q, i) => {
      const r = el("div", "q-row");
      const t = el("span", "q-t", q.text || q.atts.map((a) => a.name).join(", "));
      if (q.text && q.atts.length) t.textContent += "  📎 " + q.atts.length;
      t.title = q.text;
      const ed = el("button", "q-b", "Bearbeiten");
      ed.onclick = () => {
        v.queue.splice(i, 1);
        const inp = $("input");
        inp.value = [q.text, inp.value.trim()].filter(Boolean).join("\n");
        attach.restore(q.atts); autoGrow(); this.renderInput(); inp.focus();
      };
      const x = el("button", "q-b", "✕"); x.title = "Entfernen";
      x.onclick = () => { v.queue.splice(i, 1); this.renderInput(); };
      r.append(t, ed, x);
      box.append(r);
    });
  },
  payload(key, text, atts) {
    return atts.length ? { cmd: "send", key, text, attachments: atts.map((a) => ({ name: a.name, mime: a.mime, data: a.data, path: a.path })) }
                       : { cmd: "send", key, text };
  },
  sendMsg(key, text, atts) {
    const v = this.view(key);
    v.sending = true;   // bis die Sitzung wirklich arbeitet; das Verbinden meldet zwischendurch "frei"
    if (atts.length) {
      this.userText(key, text, atts);
      v.echoed = true;
    }
    send(this.payload(key, text, atts));
  },

  // --- Kontext / Limits ---
  renderCtx() {
    const v = this.current ? this.view(this.current) : null;
    const c = v && v.ctx;
    const pct = c && c.max ? Math.min(100, (c.total / c.max) * 100) : 0;
    $("ctx").hidden = !(c && c.max);
    $("ctx").querySelector(".rfg").style.strokeDashoffset = 50.27 * (1 - pct / 100);
    $("ctx").title = c && c.max ? `Kontext: ${kTok(c.total)} von ${kTok(c.max)} (${Math.round(pct)} %)` : "";
  },
  resetText(ts) {
    if (!ts) return "";
    const d = ts * 1000 - Date.now();
    if (d <= 0) return "wird gerade zurückgesetzt";
    const h = Math.floor(d / 3600000), m = Math.floor((d % 3600000) / 60000);
    const when = new Date(ts * 1000).toLocaleString("de-DE", { weekday: "short", hour: "2-digit", minute: "2-digit" });
    return `Zurückgesetzt in ${h >= 24 ? Math.floor(h / 24) + " T. " + (h % 24) + " Std." : h ? h + " Std. " + m + " Min." : m + " Min."} (${when})`;
  },
  setUsage(id, w) {
    const r = $(id);
    const pct = w && w.pct !== null && w.pct !== undefined ? w.pct : null;
    r.hidden = pct === null;  // nur zeigen, wenn es etwas anzuzeigen gibt
    r.querySelector(".u-v").textContent = pct === null ? "–" : pct + " %";
    r.querySelector(".u-fill").style.width = (pct || 0) + "%";
    r.classList.toggle("warn", pct >= 70 && pct < 90);
    r.classList.toggle("bad", pct >= 90);
    r.title = w && w.resets_at ? fmtReset(w.resets_at) : "";
  },

  setProfile(p) {
    this.profile = { name: p.name || "", email: p.email || "" };
    const n = this.profile.name;
    document.querySelector("#account .acc-name").textContent = n || "Konto";
    const av = document.querySelector("#account .avatar");
    if (n) av.textContent = n[0].toUpperCase(); else av.replaceChildren(icon("user", 15));
    if (!this.current) this.greet();
    if (modal.kind === "settings") modal.render();
  },
  // Kostenzeile unter der Antwort (nur DeepSeek und Venice)
  costLine(key, ev) {
    const n = el("div", "msg-cost", `${usd(ev.usd)} · ${kTok(ev.in)} rein, ${kTok(ev.out)} raus`);
    n.title = "Geschätzt aus Tokens und Modellpreis" + (ev.models ? " · " + ev.models.join(", ") : "");
    this.add(key, n);
  },

  // --- Chat-Bausteine ---
  add(key, node) {
    const v = this.view(key);
    v.chat.append(node);
    if (key === this.current) this.scroll();
  },
  endStream(v) { v.stream = null; },

  userText(key, text, files) {
    const v = this.view(key);
    this.endStream(v);
    const m = el("div", "msg user");
    if (files && files.length) {
      const f = el("div", "files");
      for (const x of files) {
        if (x && x.preview) { const img = el("img", "fimg"); img.src = x.preview; img.alt = x.name; f.append(img); }
        else f.append(el("span", "fchip", "📎 " + (x && x.name ? x.name : x)));
      }
      m.append(f);
    }
    if (text) m.append(el("div", "b", text));
    this.add(key, m);
  },
  assistantText(key, text) {
    const v = this.view(key);
    const m = el("div", "msg assistant");
    m.append(md(text));
    if (v.stream) { v.stream.replaceWith(m); v.stream = null; }
    else this.add(key, m);
    if (key === this.current) this.scroll();
  },
  delta(key, text) {
    const v = this.view(key);
    if (!v.stream) {
      v.stream = el("div", "msg assistant");
      const b = el("div", "b raw");
      b.append(document.createTextNode(""));
      v.stream.append(b);
      this.add(key, v.stream);
    }
    v.stream.firstChild.firstChild.appendData(text);
    if (key === this.current) this.scroll();
  },
  card(cls, ic, name, summary, status) {
    const c = el("div", "card " + cls);
    const h = el("div", "h");
    h.append(icon(ic, 15), el("span", "n", name), el("span", "s", summary || ""), el("span", "st", status || ""));
    const chev = icon("right", 14); chev.classList.add("chev");
    h.append(chev);
    h.onclick = () => c.classList.toggle("open");
    const d = el("div", "d");
    c.append(h, d);
    return c;
  },
  toolUse(key, ev) {
    const v = this.view(key);
    this.endStream(v);
    const c = this.card("tool", "tool", ev.name, ev.summary, "läuft …");
    c.querySelector(".d").append(el("pre", "inp", JSON.stringify(ev.input, null, 2)));
    v.cards[ev.id] = c;
    this.add(key, c);
  },
  toolResult(key, ev) {
    const v = this.view(key);
    let c = v.cards[ev.tool_use_id];
    if (!c) { c = this.card("tool", "tool", "Ergebnis", "", ""); this.add(key, c); }
    c.querySelector(".st").textContent = ev.is_error ? "Fehler" : "";
    if (ev.is_error) c.classList.add("err");
    c.querySelector(".d").append(el("pre", "res", ev.content || "(leer)"));
  },
  thinking(key, text) {
    if (!text) return;
    const v = this.view(key);
    this.endStream(v);
    const c = this.card("think", "think", "Gedanken", "", "");
    c.querySelector(".d").append(el("pre", "", text));
    this.add(key, c);
  },
  error(key, message) {
    const k = key || this.current;
    const box = el("div", "error", "Fehler: " + message);
    if (k) this.add(k, box); else console.error(message);
  },

  permission(key, ev) {
    const v = this.view(key);
    this.endStream(v);
    const box = el("div", "perm");
    const answer = (decision, answers) => {
      send({ cmd: "answer", key, request_id: ev.request_id, decision, answers });
      box.classList.add("done");
      box.querySelectorAll("button, input").forEach((b) => (b.disabled = true));
    };
    if (ev.tool === "AskUserQuestion") {
      box.append(el("div", "q", "Claude hat eine Frage"));
      const qs = (ev.input && ev.input.questions) || [];
      const answers = {};
      const sendBtn = el("button", "btn primary", "Antworten");
      const check = () => { sendBtn.disabled = qs.some((q) => !answers[q.question] || answers[q.question].length === 0); };
      qs.forEach((q) => {
        if (q.header) box.append(el("div", "qh", q.header));
        box.append(el("div", "", q.question));
        const multi = !!q.multiSelect;
        if (multi) answers[q.question] = [];
        (q.options || []).forEach((o) => {
          const b = el("button", "opt");
          b.append(document.createTextNode(o.label));
          if (o.description) b.append(el("small", "", o.description));
          b.onclick = () => {
            if (multi) {
              const arr = answers[q.question];
              const i = arr.indexOf(o.label);
              if (i >= 0) arr.splice(i, 1); else arr.push(o.label);
              b.classList.toggle("sel", i < 0);
            } else {
              answers[q.question] = o.label;
              b.parentNode.querySelectorAll(".opt").forEach((x) => x.dataset.q === q.question && x.classList.remove("sel"));
              b.classList.add("sel");
            }
            check();
          };
          b.dataset.q = q.question;
          box.append(b);
        });
      });
      const btns = el("div", "btns");
      sendBtn.onclick = () => {
        const out = {};
        for (const q of qs) {
          const a = answers[q.question];
          out[q.question] = Array.isArray(a) ? a.join(", ") : a;
        }
        answer("allow", out);
      };
      btns.append(sendBtn, Object.assign(el("button", "btn danger", "Ablehnen"), { onclick: () => answer("deny") }));
      box.append(btns);
      check();
    } else {
      box.append(el("div", "q", `${v.harness === "pi" ? "Pi" : "Claude"} möchte ${ev.tool} verwenden`));
      if (ev.summary) box.append(el("div", "sum", ev.summary));
      const det = el("details");
      det.append(el("summary", "", "Alle Angaben"), el("pre", "", JSON.stringify(ev.input, null, 2)));
      box.append(det);
      const btns = el("div", "btns");
      const ok = el("button", "btn primary", "Erlauben");
      ok.onclick = () => answer("allow");
      const always = el("button", "btn", "Für diese Sitzung immer erlauben");
      always.onclick = () => answer("allow_session");
      const forever = el("button", "btn", "Immer erlauben");
      const datei = ["Write", "Edit", "MultiEdit", "NotebookEdit"].includes(ev.tool);
      forever.title = datei
        ? "Diese Datei dauerhaft auch in der Automatik freigeben"
        : "Diesen Befehl dauerhaft auch in der Automatik freigeben (gleicher Aufruf, auch mit anderem Skriptinhalt)";
      forever.onclick = () => answer("allow_always");
      const no = el("button", "btn danger", "Ablehnen");
      no.onclick = () => answer("deny");
      // In der Automatik gibt es keine Sitzungs-Freigabe fürs Löschen/Überschreiben, aber Befehle und Dateien lassen sich dauerhaft erlauben
      btns.append(ok, ...(ev.reason ? (ev.tool === "Bash" || datei ? [forever] : []) : [always]), no);
      box.append(btns);
    }
    if (ev.reason && ev.tool !== "AskUserQuestion") box.prepend(el("div", "perm-why", "Automatik hält an: " + ev.reason));
    v.perms[ev.request_id] = box;
    this.add(key, box);
    if (key === this.current) { this.scroll(true); const f = box.querySelector("button"); if (f) f.focus(); }
  },

  history(key, items) {
    const v = this.view(key);
    v.chat.replaceChildren();
    v.cards = {}; v.stream = null;
    for (const it of items) this.dispatch(key, it, true);
    v.loaded = true;
    if (key === this.current) this.scroll(true);
  },

  dispatch(key, ev, fromHistory) {
    switch (ev.type) {
      case "user_text": this.userText(key, ev.text); break;
      case "assistant_text": this.assistantText(key, ev.text); break;
      case "text_delta": this.delta(key, ev.text); break;
      case "thinking": this.thinking(key, ev.text); break;
      case "tool_use": this.toolUse(key, ev); break;
      case "tool_result": this.toolResult(key, ev); break;
      case "cost": this.costLine(key, ev); break;
    }
  },

  typing(v, on) {
    let t = v.chat.querySelector(":scope > .typing");
    if (on && !t) { t = el("div", "typing"); t.append(el("span", "spark", "✻"), el("span", "", (v.harness === "pi" ? "Pi" : "Claude") + " arbeitet …")); }
    if (t) t.remove();
    if (on) v.chat.append(t);
  },

  // --- Eingang vom Backend ---
  receive(ev) {
    if (typeof ev === "string") ev = JSON.parse(ev);
    const key = ev.key;
    switch (ev.type) {
      case "sessions": this.sessions = ev.items || []; this.renderList(); break;
      case "opened": {
        const v = this.view(key);
        v.title = ev.title || v.title || "Sitzung";
        v.cwd = ev.cwd || "";
        v.harness = ev.harness || "claude";
        if (key.startsWith("new-")) {
          v.loaded = true;
          if (this.pendingFirst) {
            v.pending = this.pendingFirst; this.pendingFirst = null;
            v.title = (v.pending.text || (v.pending.atts[0] && v.pending.atts[0].name) || "Neue Sitzung").split("\n")[0].slice(0, 60);
            this.userText(key, v.pending.text, v.pending.atts);  // sofort zeigen, gesendet wird nach dem Verbinden
          }
        }
        this.show(key);
        break;
      }
      case "history": this.history(key, ev.items || []); break;
      case "readonly":
        this.view(key).readonly = !!ev.value;
        if (ev.value) { this.view(key).sending = false; if (this.view(key).queue.length) this.view(key).paused = true; }
        if (key === this.current) this.renderInput();
        break;
      case "status": {
        this.states[key] = ev.state;
        if (ev.state !== "waiting") delete this.badges[key];
        const v = this.view(key);
        this.typing(v, ev.state === "working");
        if (ev.state === "working") { v.lastAt = Date.now(); v.sending = false; }
        if (key === this.current) ribbon.render();
        if (ev.state === "idle") {
          this.endStream(v);
          Object.values(v.perms).forEach((b) => { if (!b.classList.contains("done")) { b.classList.add("done"); b.querySelectorAll("button").forEach((x) => (x.disabled = true)); } });
          if (v.pending) {
            const p = v.pending; v.pending = null; v.echoed = true;
            v.sending = true;
            send(this.payload(key, p.text, p.atts));
          } else this.drain(key);
        }
        if (key === this.current) this.renderInput();
        this.renderList();
        break;
      }
      case "user_text":
        if (this.views[key] && this.views[key].echoed) { this.views[key].echoed = false; break; }
        this.userText(key, ev.text, ev.files);
        break;
      case "renamed": {
        const v = this.view(key); v.title = ev.title;
        this.sessions.forEach((x) => { if ((x.key || x.id) === key) x.title = ev.title; });
        if (key === this.current) $("title").textContent = ev.title;
        this.renderList(); break;
      }
      case "deleted": {
        this.deleting.delete(key);
        delete this.views[key]; delete this.states[key]; delete this.badges[key];
        this.sessions = this.sessions.filter((x) => (x.key || x.id) !== key);
        savePins(loadPins().filter((p) => p !== key));
        if (this.current === key) this.home(); else this.renderList();
        modal.close();
        break;
      }
      case "badge": this.badges[key] = ev.state; this.renderList(); break;
      case "permission_request": this.permission(key, ev); break;
      case "context": this.view(key).ctx = ev; if (key === this.current) { this.renderCtx(); ribbon.render(); } break;
      case "limits":
        this.limits = Object.assign({ at: Date.now() }, ev);
        this.setUsage("lim5", ev.five_hour); this.setUsage("lim7", ev.seven_day);
        if (modal.kind === "usage") modal.render();
        ribbon.render(); break;
      case "account":
        this.account = ev;
        $("acc-plan").textContent = ev.logged_in ? (ev.plan || "angemeldet") : "nicht angemeldet";
        if (modal.kind === "login") modal.render(); break;
      case "apikey":
        this.apikey = ev;
        if (modal.kind === "settings") modal.render();
        this.renderChips(); break;
      case "venicekey":
        this.dskey = ev;
        if (modal.kind === "settings") modal.render();
        break;
      case "ockey":
        this.ockey = ev;
        if (modal.kind === "settings") modal.render();
        this.renderChips(); break;
      case "deepseekkey":
        this.dskey2 = ev;
        if (modal.kind === "settings") modal.render();
        break;
      case "groqkey":
        this.groqkey = ev;
        if (modal.kind === "settings") modal.render();
        break;
      case "geminikey":
        this.geminikey = ev;
        if (modal.kind === "settings") modal.render();
        break;
      case "zaikey":
        this.zaikey = ev;
        if (modal.kind === "settings") modal.render();
        break;
      case "kilokey":
        this.kilokey = ev;
        if (modal.kind === "settings") modal.render();
        break;
      case "qwen":
        this.qwen = ev;
        if (!$("menu").hidden && $("menu").anchor === $("model-chip")) { menu.close(); menu.open($("model-chip"), modelMenu); }
        if (modal.kind === "settings") modal.render();
        this.renderChips(); break;
      case "error":
        if (this.deleting.has(key)) {   // direktes Löschen abgelehnt: Eintrag zurückholen
          const s = this.deleting.get(key); this.deleting.delete(key);
          if (!this.sessions.some((x) => (x.key || x.id) === key)) this.sessions.push(s);
          this.renderList();
          toast("Nicht gelöscht: " + ev.message);
          break;
        }
        if (modal.kind === "confirm") {  // Löschen abgelehnt: im Dialog zeigen
          const b = $("modal-body"); const y = b.querySelector(".btn.danger");
          if (y) { y.textContent = "Löschen"; y.disabled = true; }
          b.append(el("div", "error", ev.message));
          break;
        }
        if (key && this.views[key]) { const v = this.view(key); v.sending = false; if (v.queue.length) v.paused = true;
          if (v.pending) {   // Verbinden ging nicht: Nachricht zurück ins Eingabefeld
            const p = v.pending; v.pending = null;
            const u = v.chat.querySelector(":scope > .msg.user:last-child"); if (u) u.remove();
            $("input").value = p.text; attach.restore(p.atts); autoGrow();
          } }
        this.error(key, ev.message);
        this.renderQueue(); break;
      case "attach":
        if (!$("input").disabled) { folderAbspalten(ev.items || []); $("input").focus(); }
        break;
      case "pick_folder": setProject(ev.path); break;
      case "export_path": send({ cmd: "export", action: "write", path: ev.path }); break;
      case "exported": {
        const box = el("div");
        box.append(el("b", "", "Export fertig"), document.createElement("br"),
          el("code", "", ev.path), document.createElement("br"),
          el("span", "", `${ev.files} Dateien · ${kTok(Math.round((ev.size || 0) / 1024))} KB · ohne Schlüssel`),
          document.createElement("br"), el("span", "", "Prüfsumme "), el("code", "", String(ev.sha256 || "").slice(0, 16) + "…"));
        if ((ev.verdaechtig || []).length) box.append(document.createElement("br"), el("span", "", "Achtung, sieht nach Schlüssel aus: " + ev.verdaechtig.join(", ")));
        toast(box, 15000);
        break;
      }
      case "dragging": $("drop").hidden = !(ev.on && !$("input").disabled); break;
      case "start": if (!ui.draftCwd) { ui.draftCwd = ev.cwd; ui.renderChips(); } break;
      case "profile": this.setProfile(ev); break;
      case "harness": this.piOk = !!ev.pi; break;
      case "costs":
        this.costs = { today: ev.today, balance: ev.balance };
        if (key) this.view(key).cost = ev.chat;
        ribbon.render(); break;
      case "turn_done": {
        const v = this.view(key);
        v.lastAt = Date.now();
        if (v.stream) { const txt = v.stream.textContent; this.assistantText(key, txt); }
        if (ev.is_error && ev.result) this.error(key, ev.result);
        break;
      }
      case "focus": if (key) this.openSession(key); break;
      case "session_id": if (ev.model) this.view(key).model = ev.model; break;
      case "rate_limit": break;
      default: this.dispatch(key, ev);
    }
    if (["text_delta", "assistant_text", "tool_use", "thinking", "tool_result"].includes(ev.type)) {
      const v = this.views[key];
      const t = v && v.chat.querySelector(":scope > .typing");
      if (t) v.chat.append(t);
    }
  },
};
window.ui = ui;

function autoGrow() {
  const t = $("input");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 260) + "px";
}

// --- Menüs ---
function modelMenu(m, inSettings) {
  const pick = (x) => () => {
    prefs.model = x.v; savePrefs();
    const want = isOc(x.v) ? "oc" : isQwen(x.v) || isDeepseek(x.v) || isGroq(x.v) || isGemini(x.v) || isZai(x.v) || isKilo(x.v) ? "pi" : "claude";   // Unterbau folgt dem Modell
    if (want !== prefs.harness) { prefs.harness = want; savePrefs(); send({ cmd: "harness", value: want }); }
    send({ cmd: "model", value: x.v }); ui.renderChips(); ribbon.render(); askCosts();
  };
  const nurPi = (ui.current ? ui.view(ui.current).harness : prefs.harness) === "pi";
  const ocHarness = (ui.current ? ui.view(ui.current).harness : prefs.harness) === "oc";
  // Kostenlose Modelle stehen zuoberst – sie brauchen nur einen Schlüssel und kein Abo.
  const gr = ui.groqkey || {};
  m.append(el("div", "m-sep"), el("div", "m-label", "Groq (kostenlos, Schlüssel" + (gr.has_key ? " " + gr.hint : " fehlt") + ")"));
  for (const x of GROQ_MODELS) {
    menu.item(m, { t: x.t, d: gr.has_key ? x.d : "Erst in den Einstellungen den Groq-Schlüssel eintragen", on: prefs.model === x.v,
      click: gr.has_key ? pick(x) : () => { menu.close(); modal.page = "keys"; modal.open("settings"); } });
  }
  const gm = ui.geminikey || {};
  m.append(el("div", "m-sep"), el("div", "m-label", "Google Gemini (kostenlos, Schlüssel" + (gm.has_key ? " " + gm.hint : " fehlt") + ")"));
  for (const x of GEMINI_MODELS) {
    menu.item(m, { t: x.t, d: gm.has_key ? x.d : "Erst in den Einstellungen den Gemini-Schlüssel eintragen", on: prefs.model === x.v,
      click: gm.has_key ? pick(x) : () => { menu.close(); modal.page = "keys"; modal.open("settings"); } });
  }
  const za = ui.zaikey || {};
  m.append(el("div", "m-sep"), el("div", "m-label", "Z.ai GLM (kostenlos, Schlüssel" + (za.has_key ? " " + za.hint : " fehlt") + ")"));
  for (const x of ZAI_MODELS) {
    menu.item(m, { t: x.t, d: za.has_key ? x.d : "Erst in den Einstellungen den Z.ai-Schlüssel eintragen", on: prefs.model === x.v,
      click: za.has_key ? pick(x) : () => { menu.close(); modal.page = "keys"; modal.open("settings"); } });
  }
  const ki = ui.kilokey || {};
  m.append(el("div", "m-sep"), el("div", "m-label", "Kilo.ai (kostenlos, Schlüssel" + (ki.has_key ? " " + ki.hint : " fehlt") + ")"));
  for (const x of KILO_MODELS) {
    menu.item(m, { t: x.t, d: ki.has_key ? x.d : "Erst in den Einstellungen den Kilo-Schlüssel eintragen", on: prefs.model === x.v,
      click: ki.has_key ? pick(x) : () => { menu.close(); modal.page = "keys"; modal.open("settings"); } });
  }
  const ocKey = ui.ockey || {};
  m.append(el("div", "m-sep"), el("div", "m-label", "OpenCode (kostenlos, eigener Client)"));
  for (const x of OC_MODELS) {
    menu.item(m, { t: x.t, d: ocKey.has_key ? x.d : "Erst in den Einstellungen den OpenCode-Schlüssel eintragen", on: prefs.model === x.v,
      click: ocKey.has_key ? pick(x) : () => { menu.close(); modal.page = "keys"; modal.open("settings"); } });
  }
  if (!inSettings) {
  m.append(el("div", "m-label", "Claude-Zugang"));
  const auth = el("div", "seg");
  const k = ui.apikey || {};
  for (const [val, txt] of [["abo", "Abo"], ["api", "API-Schlüssel"]]) {
    const b = el("button", prefs.auth === val ? "on" : "", txt);
    if (val === "api" && !k.has_key) b.title = "Erst in den Einstellungen einen Schlüssel speichern";
    b.onclick = (e) => {
      e.stopPropagation();
      if (val === "api" && !k.has_key) { menu.close(); modal.page = "keys"; modal.open("settings"); return; }
      prefs.auth = val; savePrefs(); send({ cmd: "auth", value: val }); ui.renderChips();
      auth.querySelectorAll("button").forEach((y) => y.classList.toggle("on", y === b));
      const lbl = m.querySelector(".m-label.claude-lbl"); if (lbl) lbl.textContent = "Claude" + (val === "api" ? " (API-Schlüssel)" : " (Abo)");
    };
    auth.append(b);
  }
  m.append(auth);
  }
  m.append(el("div", "m-sep"), el("div", "m-label claude-lbl", "Claude" + (prefs.auth === "api" ? " (API-Schlüssel)" : " (Abo)")));
  for (const x of MODELS) menu.item(m, { t: x.t, off: nurPi, d: nurPi ? "Nur mit Claude Code" : x.d, on: prefs.model === x.v, click: pick(x) });
  if (!ocHarness) {
  m.append(el("div", "m-sep"), el("div", "m-label", "Lokal auf diesem PC (Qwen über Strata)"));
  for (const x of QWEN_MODELS) menu.item(m, { t: x.t, d: x.d, on: prefs.model === x.v, click: pick(x) });
  const ds = ui.dskey || {};
  m.append(el("div", "m-sep"), el("div", "m-label", "DeepSeek über Venice (Schlüssel" + (ds.has_key ? " " + ds.hint : " fehlt") + ")"));
  for (const x of DEEPSEEK_MODELS) {
    menu.item(m, { t: x.t, d: ds.has_key ? x.d : "Erst in den Einstellungen den Venice-Schlüssel eintragen", on: prefs.model === x.v,
      click: ds.has_key ? pick(x) : () => { menu.close(); modal.page = "keys"; modal.open("settings"); } });
  }
  }
  const d2 = ui.dskey2 || {};
  m.append(el("div", "m-sep"), el("div", "m-label", "DeepSeek direkt (Schlüssel" + (d2.has_key ? " " + d2.hint : " fehlt") + ")"));
  for (const x of DEEPSEEK_DIRECT_MODELS) {
    menu.item(m, { t: x.t, d: d2.has_key ? x.d : "Erst in den Einstellungen den DeepSeek-Schlüssel eintragen", on: prefs.model === x.v,
      click: d2.has_key ? pick(x) : () => { menu.close(); modal.page = "keys"; modal.open("settings"); } });
  }
  const effortName = isQwen(prefs.model) ? "Qwen" : isDeepseek(prefs.model) ? "DeepSeek" : isGroq(prefs.model) ? "Groq" : isGemini(prefs.model) ? "Gemini" : isZai(prefs.model) ? "GLM" : isKilo(prefs.model) ? "Kilo" : "Claude";
  m.append(el("div", "m-sep"), el("div", "m-label", "Effort – wie gründlich " + effortName + " nachdenkt"));
  const seg = el("div", "seg");
  for (const x of EFFORTS) {
    const b = el("button", prefs.effort === x.v ? "on" : "", x.t);
    b.onclick = () => {
      prefs.effort = x.v; savePrefs(); send({ cmd: "effort", value: x.v }); ui.renderChips();
      seg.querySelectorAll("button").forEach((y) => y.classList.toggle("on", y === b));
    };
    seg.append(b);
  }
  m.append(seg, el("div", "m-hint", "Gilt ab der nächsten Nachricht. Mehr Effort: gründlicher, aber langsamer."));
  if (isQwen(prefs.model)) {
    const q = ui.qwen || {};
    m.append(el("div", "m-label", "Bildmodell (Bilder lesen)"));
    const vs = el("div", "seg");
    for (const [val, txt] of [[true, "🖼 An"], [false, "Aus"]]) {
      const b = el("button", q.vision === val ? "on" : "", txt);
      b.disabled = !!q.switching;
      b.onclick = () => {
        if (q.vision === val || q.switching) return;
        if (!b.dataset.sure) { b.dataset.sure = "1"; b.textContent = "Neustart? Nochmal klicken"; return; }
        send({ cmd: "vision", value: val });
      };
      vs.append(b);
    }
    m.append(vs, el("div", "m-hint", q.switching ? "Qwen startet neu … (ca. 30 s)" :
      "Startet Qwen neu (~30 s). Gilt auch für Widget und Pi; laufende Qwen-Antworten brechen ab."));
  }
}
function modeMenu(m) {
  m.append(el("div", "m-label", "Berechtigungen"));
  for (const x of MODES) {
    menu.item(m, { t: x.t, d: x.d, i: x.i, on: prefs.mode === x.v, click: () => {
      prefs.mode = x.v; savePrefs(); send({ cmd: "mode", value: x.v }); ui.renderChips();
    } });
  }
  projfreeItem(m);
}
// Schalter „im Projekt ohne Nachfrage“ (nur in der Automatik wirksam), bleibt beim Umschalten offen
function projfreeItem(m) {
  m.append(el("div", "m-sep"));
  const b = el("button", "m-item" + (prefs.projfree ? " on" : ""));
  b.append(icon("hand"));
  const tx = el("div", "m-text"), d = el("div", "m-d");
  const txt = () => prefs.projfree ? "An – Löschen und Überschreiben im Arbeitsordner laufen durch" : "Aus – auch im Arbeitsordner wird gefragt";
  d.textContent = txt();
  tx.append(el("div", "m-t", "Im Projekt ohne Nachfrage"), d);
  const c = icon("check"); c.classList.add("check");
  b.append(tx, c);
  b.onclick = () => {
    prefs.projfree = !prefs.projfree; savePrefs();
    b.classList.toggle("on", !!prefs.projfree);
    d.textContent = txt();
    send({ cmd: "project_free", value: !!prefs.projfree });
  };
  m.append(b);
}
function cwdMenu(m) {
  m.append(el("div", "m-label", "Projektordner – bleibt, bis ein anderer gewählt wird"));
  menu.item(m, { t: "Ordner wählen …", d: "Öffnet die Ordnerauswahl", i: "folder", click: () => send({ cmd: "pick", kind: "folders" }) });
  const row = el("div", "m-input");
  const inp = el("input"); inp.value = ui.draftCwd;
  const ok = el("button", "btn primary", "OK");
  const apply = () => { setProject(inp.value.trim() || "~"); menu.close(); $("input").focus(); };
  ok.onclick = apply;
  inp.onkeydown = (e) => { if (e.key === "Enter") apply(); if (e.key === "Escape") menu.close(); };
  row.append(inp, ok);
  m.append(row);
  const recent = [...new Set(ui.sessions.map((s) => shortCwd(s.cwd)).filter(Boolean))].slice(0, 5);
  if (recent.length) {
    m.append(el("div", "m-label", "Zuletzt verwendet"));
    for (const c of recent) menu.item(m, { t: c, i: "folder", on: c === ui.draftCwd, click: () => setProject(c) });
  }
}

// --- Dialoge: Einstellungen, Nutzung, Anmeldung ---
const modal = {
  kind: null,
  open(kind) { this.kind = kind; $("modal").querySelector(".modal-box").classList.remove("small"); $("modal").querySelector(".modal-box").classList.toggle("set", kind === "settings"); $("modal").hidden = false; this.render(); },
  close() { this.kind = null; $("modal").hidden = true; $("modal").querySelector(".modal-box").classList.remove("small"); },
  render() {
    const b = $("modal-body");
    b.replaceChildren();
    if (this.kind === "settings") settingsView(b);
    else if (this.kind === "usage") usageView(b);
    else if (this.kind === "login") loginView(b);
  },
};
const PAGES = [["general", "Allgemein", "user"], ["look", "Aussehen", "spark"], ["model", "Modell", "gear"], ["perm", "Berechtigungen", "hand"], ["keys", "Zugänge und Schlüssel", "folder"]];
function settingsView(b) {
  modal.page = modal.page || "general";
  const old = b.dataset.y && b.dataset.page === modal.page ? +b.dataset.y : 0;
  const nav = el("div", "set-nav"), page = el("div", "set-page");
  nav.append(el("h2", "", "Einstellungen"));
  for (const [id, t, i] of PAGES) {
    const x = el("button", id === modal.page ? "on" : "");
    x.append(icon(i), el("span", "", t));
    x.onclick = () => { modal.page = id; b.dataset.y = 0; modal.render(); };
    nav.append(x);
  }
  page.append(el("h2", "", PAGES.find((p) => p[0] === modal.page)[1]));
  ({ general: generalView, look: lookView, model: modelView, perm: permView, keys: keysView })[modal.page](page);
  b.append(nav, page);
  b.dataset.page = modal.page;
  page.scrollTop = old;
  page.onscroll = () => { b.dataset.y = page.scrollTop; };
}
function segRow(b, title, key, opts) {
  const r = el("div", "set-row"), seg = el("div", "seg");
  for (const [v, t] of opts) {
    const x = el("button", prefs[key] === v ? "on" : "", t);
    x.onclick = () => { prefs[key] = v; savePrefs(); applyLook(); modal.render(); };
    seg.append(x);
  }
  r.append(el("span", "", title), seg);
  b.append(r);
}
function generalView(b) {
  const pn = el("input"), pm = el("input");
  pn.value = ui.profile.name; pm.value = ui.profile.email;
  pn.placeholder = "Dein Name"; pm.placeholder = (ui.account && ui.account.email) || "name@beispiel.de";
  const ps = el("button", "btn primary", "Speichern");
  ps.onclick = () => { send({ cmd: "profile", action: "save", name: pn.value, email: pm.value }); };
  for (const [t, x] of [["Name", pn], ["E-Mail", pm]]) {
    x.onkeydown = (e) => { if (e.key === "Enter") ps.onclick(); };
    const f = el("label", "fld"); f.append(el("span", "", t), x); b.append(f);
  }
  b.append(ps, el("div", "note", "Nur für die Anzeige auf diesem Rechner. Bleibt die E-Mail leer, steht dort die des angemeldeten Claude-Kontos."));
}
const THEMES = [["gold", "Fox Gold", "#14110e", "#1b1713", "#d9a548", "#4d4231"], ["dark", "Dunkel", "#1f1e1d", "#262624", "#d97757", "#4a4945"],
  ["black", "Schwarz", "#000000", "#0b0b0c", "#7aa2f7", "#3a3a40"], ["light", "Hell", "#efeae0", "#faf7f0", "#a87420", "#c9bfaa"]];
const ACCENTS = [["#d9a548", "Gold"], ["#d97757", "Orange"], ["#6fbf73", "Grün"], ["#5aa9e6", "Blau"], ["#a78bfa", "Violett"], ["#e5675b", "Rot"]];
const theme = () => THEMES.find((t) => t[0] === prefs.theme) || THEMES[0];
function applyLook() {
  const r = document.documentElement, t = theme(), acc = prefs.accent || t[4];
  r.dataset.theme = t[0];
  if (prefs.accent) { r.style.setProperty("--accent", acc); r.style.setProperty("--accent2", rbMix(acc, "#000000", 0.18)); }
  else { r.style.removeProperty("--accent"); r.style.removeProperty("--accent2"); }
  const lum = [1, 3, 5].reduce((n, i, k) => n + parseInt(acc.substr(i, 2), 16) * [0.299, 0.587, 0.114][k], 0);
  r.style.setProperty("--on-accent", lum > 125 ? "#1b1713" : "#ffffff");
  r.style.setProperty("--read", prefs.serif === "sans" ? "var(--sans)" : "var(--serif)");
  r.style.setProperty("--chat-w", prefs.wide ? "1400px" : "880px");
  $("ribbon").style.display = prefs.bar === false ? "none" : "";
  send({ cmd: "look", side: t[2], text: t[0] === "light" ? "#5b5142" : "#cdc0a5", light: t[0] === "light", zoom: { s: 0.9, m: 1, l: 1.15, xl: 1.3 }[prefs.size] || 1 });
}
function lookView(b) {
  b.append(el("h3", "", "Farbschema"));
  const g = el("div", "themes");
  for (const [id, name, side, bg, acc, line] of THEMES) {
    const x = el("button", "theme" + (theme()[0] === id ? " on" : "")), v = el("div", "v"), sd = el("div", "s"), m = el("div", "m");
    v.style.background = bg; sd.style.background = side;
    [["80%", line], ["55%", line], ["35%", acc]].forEach(([w, c]) => { const i = el("i"); i.style.width = w; i.style.background = c; m.append(i); });
    v.append(sd, m); x.append(v, el("b", "", name));
    x.onclick = () => { prefs.theme = id; savePrefs(); applyLook(); modal.render(); };
    g.append(x);
  }
  b.append(g, el("h3", "", "Akzentfarbe"));
  const d = el("div", "dots-a");
  const au = el("button", "auto" + (prefs.accent ? "" : " on"), "Passend zum Schema");
  au.onclick = () => { prefs.accent = ""; savePrefs(); applyLook(); modal.render(); };
  d.append(au);
  for (const [c, n] of ACCENTS) {
    const x = el("button", prefs.accent === c ? "on" : ""); x.style.background = c; x.title = n;
    x.onclick = () => { prefs.accent = c; savePrefs(); applyLook(); modal.render(); };
    d.append(x);
  }
  const sp = el("div"); sp.style.height = "14px";
  b.append(d, sp);
  segRow(b, "Schriftgröße", "size", [["s", "Klein"], ["m", "Normal"], ["l", "Groß"], ["xl", "Sehr groß"]]);
  segRow(b, "Schrift der Antworten", "serif", [["serif", "Mit Serifen"], ["sans", "Ohne Serifen"]]);
  segRow(b, "Breite des Chats", "wide", [[false, "Normal"], [true, "Breit"]]);
  segRow(b, "Leiste mit Nutzung und Kosten", "bar", [[true, "An"], [false, "Aus"]]);
}
function modelView(b) {
  b.append(el("h3", "", "Arbeitet mit"));
  const h = el("div"); harnessMenu(h); h.querySelector(".m-label").remove(); b.append(h);
  b.append(el("h3", "", "Modell"));
  const ml = el("div"); modelMenu(ml, true); b.append(ml);
  const l = ml.querySelector(".m-label"); if (l) l.remove();
  b.append(el("div", "note", "Modell und Effort gelten für alle Sitzungen in diesem Fenster."));
}
function permView(b) {
  const mm = el("div"); modeMenu(mm); mm.querySelector(".m-label").remove(); b.append(mm);
  b.append(el("div", "note", "Gilt für alle Sitzungen, auch mit Pi Agent. Die Automatik erkennt Löschen und Überschreiben an Befehlen und Werkzeugen; was ein gestartetes Skript selbst tut, sieht sie nicht. Freigegebene Befehle und Dateien („Immer erlauben“) merkt sie sich dauerhaft. " +
    "Mit „im Projekt ohne Nachfrage“ läuft alles durch, was nachweislich nur im Arbeitsordner arbeitet (Verweise wie ~/Dokumente zählen mit); sobald ein Pfad außerhalb liegt oder unklar ist (Variable, Wechsel in einen anderen Ordner), wird weiter gefragt. " +
    "Vor Änderungen an Dateien legt sie eine Kopie in ~/.cache/claude-ui/backups ab."));
  const rb = el("div", "row-btns"), f = el("button", "btn", "Claude-Code-Einstellungsdatei öffnen");
  f.onclick = () => send({ cmd: "settings" });
  rb.append(f); b.append(rb);
}
// Womit gearbeitet wird: Claude Code oder Pi Agent (gilt für neue Sitzungen)
const HARNESS = [
  { v: "claude", t: "Claude Code", d: "Alle Modelle, mit deinen Skills, Hooks und MCP-Servern" },
  { v: "pi", t: "Pi Agent", d: "Schlanker und sparsamer, mit DeepSeek, Qwen, Groq, Gemini und GLM" },
  { v: "oc", t: "OpenCode", d: "Offizieller OpenCode-Client – nur so gibt es die kostenlosen Modelle" },
];
function setHarness(v) {
  prefs.harness = v;
  if (v === "pi" && isClaude(prefs.model)) {   // Pi hat hier keine Claude-Modelle
    prefs.claudeModel = prefs.model;
    const m = ui.dskey && ui.dskey.has_key ? DEEPSEEK_MODELS[0].v : ui.dskey2 && ui.dskey2.has_key ? DEEPSEEK_DIRECT_MODELS[0].v : QWEN_MODELS[0].v;
    prefs.model = m; send({ cmd: "model", value: m });
  } else if (v === "oc" && !isOc(prefs.model)) {   // OpenCode nimmt nur seine eigenen Modelle
    prefs.model = OC_MODELS[0].v; send({ cmd: "model", value: prefs.model });
  } else if (v === "claude" && prefs.claudeModel !== undefined) {
    prefs.model = prefs.claudeModel; delete prefs.claudeModel; send({ cmd: "model", value: prefs.model });
  }
  savePrefs(); send({ cmd: "harness", value: v });
  ui.renderChips(); ribbon.render(); askCosts();
}
function harnessMenu(m) {
  m.append(el("div", "m-label", "Neue Sitzungen arbeiten mit"));
  for (const x of HARNESS) {
    menu.item(m, { t: x.t, d: x.v === "pi" && ui.piOk === false ? "Auf diesem Rechner nicht installiert" : x.d, on: prefs.harness === x.v, i: x.v === "pi" ? "spark" : "gear",
      off: x.v === "pi" && ui.piOk === false, click: () => { setHarness(x.v); if (modal.kind) modal.render(); } });
  }
}
function keysView(b) {
  // Abrechnung: Abo oder eigener API-Schlüssel
  b.append(el("h3", "", "Claude-Zugang"));
  const k = ui.apikey || {};
  const seg = el("div", "seg");
  for (const [val, txt] of [["abo", "Abo (claude.ai-Anmeldung)"], ["api", "Eigener API-Schlüssel"]]) {
    const x = el("button", prefs.auth === val ? "on" : "", txt);
    x.onclick = () => { prefs.auth = val; savePrefs(); send({ cmd: "auth", value: val }); ui.renderChips(); modal.render(); };
    seg.append(x);
  }
  b.append(seg);
  const kv = el("div", "kv");
  kv.append(el("span", "k", "API-Schlüssel"), el("span", "", k.has_key ? "gespeichert (" + k.hint + ")" : "keiner gespeichert"));
  b.append(kv);
  const row = el("div", "m-input");
  const inp = el("input"); inp.type = "password"; inp.placeholder = "sk-ant-… einfügen"; inp.autocomplete = "off";
  const save = el("button", "btn primary", "Speichern");
  save.onclick = () => { if (inp.value.trim()) { send({ cmd: "apikey", action: "save", value: inp.value }); inp.value = ""; } };
  inp.onkeydown = (e) => { if (e.key === "Enter") save.onclick(); };
  row.append(inp, save);
  b.append(row);
  if (k.has_key) {
    const del = el("button", "btn danger", "Schlüssel löschen");
    del.onclick = () => { if (del.dataset.sure) { send({ cmd: "apikey", action: "delete" }); return; } del.dataset.sure = "1"; del.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r2 = el("div", "row-btns"); r2.append(del); b.append(r2);
  }
  if (k.error) b.append(el("div", "error", k.error));
  b.append(el("div", "note", "Mit API-Schlüssel rechnet Anthropic nach Verbrauch über dein API-Konto ab, nicht über das Abo. " +
    "Der Schlüssel liegt nur in ~/.config/claude-ui/anthropic-api-key (nur für dich lesbar) und wird hier nie wieder angezeigt. " +
    "Gilt ab der nächsten Nachricht. Für Qwen- und DeepSeek-Modelle spielt der Zugang keine Rolle."));
  // DeepSeek über Venice: eigener Schlüssel, gilt auch fürs Qwen-Chat-Widget
  b.append(el("h3", "", "DeepSeek (Venice)"));
  const d = ui.dskey || {};
  const dkv = el("div", "kv");
  dkv.append(el("span", "k", "Venice-Schlüssel"), el("span", "", d.has_key ? "gespeichert (" + d.hint + ")" : "keiner gespeichert"));
  b.append(dkv);
  const drow = el("div", "m-input");
  const dinp = el("input"); dinp.type = "password"; dinp.placeholder = "VENICE_INFERENCE_KEY_… einfügen"; dinp.autocomplete = "off";
  const dsave = el("button", "btn primary", "Speichern");
  dsave.onclick = () => { if (dinp.value.trim()) { send({ cmd: "venicekey", action: "save", value: dinp.value }); dinp.value = ""; } };
  dinp.onkeydown = (e) => { if (e.key === "Enter") dsave.onclick(); };
  drow.append(dinp, dsave);
  b.append(drow);
  if (d.has_key) {
    const ddel = el("button", "btn danger", "Venice-Schlüssel löschen");
    ddel.onclick = () => { if (ddel.dataset.sure) { send({ cmd: "venicekey", action: "delete" }); return; } ddel.dataset.sure = "1"; ddel.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r3 = el("div", "row-btns"); r3.append(ddel); b.append(r3);
  }
  if (d.error) b.append(el("div", "error", d.error));
  b.append(el("div", "note", "Für „DeepSeek V4.1 Flash“ über Venice.ai; Venice rechnet nach Verbrauch über dein Venice-Konto ab. " +
    "Die App übersetzt dafür lokal zwischen Claude Code und Venice (nur auf diesem PC). " +
    "Der Schlüssel liegt nur in ~/.config/claude-ui/venice-api-key (nur für dich lesbar); das Qwen-Chat-Widget nutzt denselben."));
  // OpenCode: eigener Schlüssel, gilt für die kostenlosen OpenCode-Modelle
  b.append(el("h3", "", "OpenCode (kostenlos)"));
  const oc = ui.ockey || {};
  const okv = el("div", "kv");
  okv.append(el("span", "k", "OpenCode-Schlüssel"), el("span", "", oc.has_key ? "gespeichert" : "keiner gespeichert"));
  b.append(okv);
  const orow = el("div", "m-input");
  const oinp = el("input"); oinp.type = "password"; oinp.placeholder = "oc_sk_… einfügen"; oinp.autocomplete = "off";
  const osave = el("button", "btn primary", "Speichern");
  osave.onclick = () => { if (oinp.value.trim()) { send({ cmd: "ockey", action: "save", value: oinp.value }); oinp.value = ""; } };
  oinp.onkeydown = (e) => { if (e.key === "Enter") osave.onclick(); };
  orow.append(oinp, osave);
  b.append(orow);
  if (oc.has_key) {
    const odel = el("button", "btn danger", "OpenCode-Schlüssel löschen");
    odel.onclick = () => { if (odel.dataset.sure) { send({ cmd: "ockey", action: "delete" }); return; } odel.dataset.sure = "1"; odel.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r5 = el("div", "row-btns"); r5.append(odel); b.append(r5);
  }
  if (oc.error) b.append(el("div", "error", oc.error));
  b.append(el("div", "note", "Für die kostenlosen OpenCode-Modelle (OpenCode Zen). Kostenlos sind sie nur im offiziellen OpenCode-Client – die App startet ihn dafür. " +
    "Der Schlüssel liegt in ~/.config/claude-ui/opencode-api-key und in OpenCodes eigener Anmeldung (nur für dich lesbar)."));
  // DeepSeek direkt: eigener Schlüssel von platform.deepseek.com
  b.append(el("h3", "", "DeepSeek (direkt)"));
  const e2 = ui.dskey2 || {};
  const ekv = el("div", "kv");
  ekv.append(el("span", "k", "DeepSeek-Schlüssel"), el("span", "", e2.has_key ? "gespeichert (" + e2.hint + ")" : "keiner gespeichert"));
  b.append(ekv);
  const erow = el("div", "m-input");
  const einp = el("input"); einp.type = "password"; einp.placeholder = "sk-… einfügen"; einp.autocomplete = "off";
  const esave = el("button", "btn primary", "Speichern");
  esave.onclick = () => { if (einp.value.trim()) { send({ cmd: "deepseekkey", action: "save", value: einp.value }); einp.value = ""; } };
  einp.onkeydown = (e) => { if (e.key === "Enter") esave.onclick(); };
  erow.append(einp, esave);
  b.append(erow);
  if (e2.has_key) {
    const edel = el("button", "btn danger", "DeepSeek-Schlüssel löschen");
    edel.onclick = () => { if (edel.dataset.sure) { send({ cmd: "deepseekkey", action: "delete" }); return; } edel.dataset.sure = "1"; edel.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r4 = el("div", "row-btns"); r4.append(edel); b.append(r4);
  }
  if (e2.error) b.append(el("div", "error", e2.error));
  b.append(el("div", "note", "Für „DeepSeek V4.1 Flash“ und „V4 Pro“ direkt bei DeepSeek (platform.deepseek.com); DeepSeek rechnet nach Verbrauch über dein DeepSeek-Konto ab. " +
    "Keine Übersetzung nötig, Claude Code spricht direkt mit api.deepseek.com. " +
    "Der Schlüssel liegt nur in ~/.config/claude-ui/deepseek-api-key (nur für dich lesbar). V4 Pro liest keine Bilder."));
  // Groq: kostenloser Tarif mit gpt-oss-120b, nur über Pi Agent
  b.append(el("h3", "", "Groq (kostenlos, nur Pi)"));
  const g = ui.groqkey || {};
  const gkv = el("div", "kv");
  gkv.append(el("span", "k", "Groq-Schlüssel"), el("span", "", g.has_key ? "gespeichert (" + g.hint + ")" : "keiner gespeichert"));
  b.append(gkv);
  const grow = el("div", "m-input");
  const ginp = el("input"); ginp.type = "password"; ginp.placeholder = "gsk_… einfügen"; ginp.autocomplete = "off";
  const gsave = el("button", "btn primary", "Speichern");
  gsave.onclick = () => { if (ginp.value.trim()) { send({ cmd: "groqkey", action: "save", value: ginp.value }); ginp.value = ""; } };
  ginp.onkeydown = (e) => { if (e.key === "Enter") gsave.onclick(); };
  grow.append(ginp, gsave);
  b.append(grow);
  if (g.has_key) {
    const gdel = el("button", "btn danger", "Groq-Schlüssel löschen");
    gdel.onclick = () => { if (gdel.dataset.sure) { send({ cmd: "groqkey", action: "delete" }); return; } gdel.dataset.sure = "1"; gdel.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r6 = el("div", "row-btns"); r6.append(gdel); b.append(r6);
  }
  if (g.error) b.append(el("div", "error", g.error));
  b.append(el("div", "note", "Für „GPT-OSS 120B (Groq)“ im kostenlosen Tarif (console.groq.com/keys); läuft nur mit Pi Agent und hat ein begrenztes Kontingent. " +
    "Der Schlüssel liegt nur in ~/.config/claude-ui/groq-api-key (nur für dich lesbar)."));
  // Google Gemini: kostenloser Tarif mit 3.5 Flash-Lite, nur über Pi Agent
  b.append(el("h3", "", "Google Gemini (kostenlos, nur Pi)"));
  const gm = ui.geminikey || {};
  const gmkv = el("div", "kv");
  gmkv.append(el("span", "k", "Gemini-Schlüssel"), el("span", "", gm.has_key ? "gespeichert (" + gm.hint + ")" : "keiner gespeichert"));
  b.append(gmkv);
  const gmrow = el("div", "m-input");
  const gminp = el("input"); gminp.type = "password"; gminp.placeholder = "AQ.Ab… oder AIza… einfügen"; gminp.autocomplete = "off";
  const gmsave = el("button", "btn primary", "Speichern");
  gmsave.onclick = () => { if (gminp.value.trim()) { send({ cmd: "geminikey", action: "save", value: gminp.value }); gminp.value = ""; } };
  gminp.onkeydown = (e) => { if (e.key === "Enter") gmsave.onclick(); };
  gmrow.append(gminp, gmsave);
  b.append(gmrow);
  if (gm.has_key) {
    const gmdel = el("button", "btn danger", "Gemini-Schlüssel löschen");
    gmdel.onclick = () => { if (gmdel.dataset.sure) { send({ cmd: "geminikey", action: "delete" }); return; } gmdel.dataset.sure = "1"; gmdel.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r7 = el("div", "row-btns"); r7.append(gmdel); b.append(r7);
  }
  if (gm.error) b.append(el("div", "error", gm.error));
  b.append(el("div", "note", "Für „Gemini 3.5 Flash-Lite“ im kostenlosen Tarif von Google AI Studio (aistudio.google.com/apikey); läuft nur mit Pi Agent. " +
    "Der Schlüssel beginnt mit AQ.Ab… (AI Studio) oder AIza… (Google Cloud) – beide gehen. " +
    "Der Schlüssel liegt nur in ~/.config/claude-ui/gemini-api-key (nur für dich lesbar)."));
  // Z.ai: kostenloses GLM-4.7-Flash, nur über Pi Agent
  b.append(el("h3", "", "Z.ai GLM (kostenlos, nur Pi)"));
  const za = ui.zaikey || {};
  const zakv = el("div", "kv");
  zakv.append(el("span", "k", "Z.ai-Schlüssel"), el("span", "", za.has_key ? "gespeichert (" + za.hint + ")" : "keiner gespeichert"));
  b.append(zakv);
  const zarow = el("div", "m-input");
  const zainp = el("input"); zainp.type = "password"; zainp.placeholder = "Schlüssel von z.ai einfügen"; zainp.autocomplete = "off";
  const zasave = el("button", "btn primary", "Speichern");
  zasave.onclick = () => { if (zainp.value.trim()) { send({ cmd: "zaikey", action: "save", value: zainp.value }); zainp.value = ""; } };
  zainp.onkeydown = (e) => { if (e.key === "Enter") zasave.onclick(); };
  zarow.append(zainp, zasave);
  b.append(zarow);
  if (za.has_key) {
    const zadel = el("button", "btn danger", "Z.ai-Schlüssel löschen");
    zadel.onclick = () => { if (zadel.dataset.sure) { send({ cmd: "zaikey", action: "delete" }); return; } zadel.dataset.sure = "1"; zadel.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r8 = el("div", "row-btns"); r8.append(zadel); b.append(r8);
  }
  if (za.error) b.append(el("div", "error", za.error));
  b.append(el("div", "note", "Für „GLM-4.7-Flash (Z.ai)“ im kostenlosen Tarif (z.ai/model-api). Läuft nur mit Pi Agent; GLM-4.7-Flash liest keine Bilder. " +
    "Der Schlüssel liegt nur in ~/.config/claude-ui/zai-api-key (nur für dich lesbar)."));
  // Kilo.ai: kostenloses Kilo Auto Free, nur über Pi Agent
  b.append(el("h3", "", "Kilo.ai (kostenlos, nur Pi)"));
  const ki = ui.kilokey || {};
  const kikv = el("div", "kv");
  kikv.append(el("span", "k", "Kilo-Schlüssel"), el("span", "", ki.has_key ? "gespeichert (" + ki.hint + ")" : "keiner gespeichert"));
  b.append(kikv);
  const kirow = el("div", "m-input");
  const kiinp = el("input"); kiinp.type = "password"; kiinp.placeholder = "Schlüssel von kilo.ai einfügen"; kiinp.autocomplete = "off";
  const kisave = el("button", "btn primary", "Speichern");
  kisave.onclick = () => { if (kiinp.value.trim()) { send({ cmd: "kilokey", action: "save", value: kiinp.value }); kiinp.value = ""; } };
  kiinp.onkeydown = (e) => { if (e.key === "Enter") kisave.onclick(); };
  kirow.append(kiinp, kisave);
  b.append(kirow);
  if (ki.has_key) {
    const kidel = el("button", "btn danger", "Kilo-Schlüssel löschen");
    kidel.onclick = () => { if (kidel.dataset.sure) { send({ cmd: "kilokey", action: "delete" }); return; } kidel.dataset.sure = "1"; kidel.textContent = "Wirklich löschen? Nochmal klicken"; };
    const r9 = el("div", "row-btns"); r9.append(kidel); b.append(r9);
  }
  if (ki.error) b.append(el("div", "error", ki.error));
  b.append(el("div", "note", "Für „Kilo Auto Free“ im kostenlosen Tarif (kilo.ai). Läuft nur mit Pi Agent. " +
    "Der Schlüssel liegt nur in ~/.config/claude-ui/kilo-api-key (nur für dich lesbar)."));
}
function usageBlock(title, w) {
  const box = el("div", "usage u-big");
  const pct = w && w.pct !== null && w.pct !== undefined ? w.pct : null;
  const h = el("div", "u-h"); h.append(el("span", "", title), el("span", "u-v", pct === null ? (w && w.status === "none" ? "gibt es gerade nicht" : "nicht gemeldet") : pct + " % verbraucht"));
  const bar = el("div", "u-bar"); const f = el("div", "u-fill"); f.style.width = (pct || 0) + "%"; bar.append(f);
  box.classList.toggle("warn", pct >= 70 && pct < 90); box.classList.toggle("bad", pct >= 90);
  box.append(h, bar, el("div", "u-r", w && w.resets_at ? ui.resetText(w.resets_at) : ""));
  return box;
}
function usageView(b) {
  const L = ui.limits || {};
  b.append(el("h2", "", "Nutzung"));
  if (ui.account && ui.account.plan) b.append(el("div", "note", "Plan: " + ui.account.plan));
  if (L.five_hour && L.five_hour.pct != null) b.append(usageBlock("Aktuelle Sitzung (5-Stunden-Fenster)", L.five_hour));
  b.append(usageBlock("Woche (alle Modelle)", L.seven_day));
  const v = ui.current ? ui.view(ui.current) : null;
  if (v && v.ctx && v.ctx.max) b.append(usageBlock("Kontext dieser Sitzung", { pct: Math.round(v.ctx.total / v.ctx.max * 100) }));
  b.append(el("div", "note", L.at ? "Stand: " + new Date(L.at).toLocaleString("de-DE", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" }) +
    ". Wird beim Start und alle 5 Minuten bei Anthropic abgefragt, dazu nach jeder Antwort." :
    "Claude Code meldet die Werte mit den Antworten – nach der ersten Nachricht erscheinen sie hier."));
}
function loginView(b) {
  const a = ui.account;
  b.append(el("h2", "", "Anmeldung"));
  if (!a) { b.append(el("div", "note", "Status wird geladen …")); send({ cmd: "account" }); return; }
  const kv = el("div", "kv");
  const row = (k, v) => kv.append(el("span", "k", k), el("span", "", v || "–"));
  row("Status", a.logged_in ? "angemeldet" : "nicht angemeldet");
  if (a.logged_in) {
    row("Konto", a.email); row("Plan", a.plan);
    row("Gültig bis", a.expires ? new Date(a.expires).toLocaleDateString("de-DE") : "");
  }
  b.append(kv);
  const rb = el("div", "row-btns");
  if (a.logged_in) {
    const out = el("button", "btn danger", "Abmelden");
    out.onclick = () => {
      if (out.dataset.sure) { out.disabled = true; out.textContent = "Melde ab …"; send({ cmd: "logout" }); return; }
      out.dataset.sure = "1"; out.textContent = "Wirklich abmelden? Nochmal klicken";
    };
    rb.append(out);
  } else {
    const inb = el("button", "btn primary", "Anmelden");
    inb.onclick = () => { send({ cmd: "login" }); inb.disabled = true; inb.textContent = "Anmeldung läuft im Terminal …"; };
    rb.append(inb);
  }
  const re = el("button", "btn", "Aktualisieren");
  re.onclick = () => send({ cmd: "account" });
  rb.append(re);
  b.append(rb);
  if (!a.logged_in) b.append(el("div", "note", "Die Anmeldung öffnet ein Terminal und den Browser. Danach hier auf „Aktualisieren“ klicken."));
}
function accountMenu(m) {
  const a = ui.account;
  const head = el("div", "m-head");
  head.append(el("div", "m-mail", ui.profile.email || (a && a.email) || ui.profile.name || "Konto"), el("div", "m-planline", a ? (a.logged_in ? (a.plan || "angemeldet") : "nicht angemeldet") : ""));
  m.append(head, el("div", "m-sep"));
  menu.item(m, { t: "Einstellungen", i: "gear", click: () => modal.open("settings") });
  menu.item(m, { t: "Nutzung", i: "chart", click: () => modal.open("usage") });
  menu.item(m, { t: "Unterstützen", d: "Freiwillig, ab 1 CHF", i: "heart", click: () => send({ cmd: "link", url: DONATE }) });
  m.append(el("div", "m-sep"));
  menu.item(m, { t: a && !a.logged_in ? "Anmelden" : "Anmeldung und Abmelden", i: "user", click: () => { send({ cmd: "account" }); modal.open("login"); } });
}

// --- Sitzungs-Menü: Anheften, Umbenennen, Löschen ---
function loadPins() { try { return JSON.parse(localStorage.getItem("pins") || "[]"); } catch (e) { return []; } }
function savePins(p) { try { localStorage.setItem("pins", JSON.stringify(p)); } catch (e) {} }
function sessionMenu(m, s, isPinned, row, t) {
  menu.item(m, { t: isPinned ? "Lösen" : "Anheften", i: "pin", click: () => {
    const p = loadPins().filter((x) => x !== s.id);
    if (!isPinned) p.unshift(s.id);
    savePins(p); ui.renderList();
  } });
  menu.item(m, { t: "Umbenennen", i: "pen", click: () => startRename(s, row, t) });
  m.append(el("div", "m-sep"));
  menu.item(m, { t: "Löschen", i: "trash", cls: "danger", click: () => confirmDelete(s) });
}
function startRename(s, row, t) {
  const inp = el("input", "rename");
  inp.value = s.title || "";
  t.replaceWith(inp);
  inp.focus(); inp.select();
  let done = false;
  const finish = (save) => {
    if (done) return; done = true;
    const v = inp.value.trim();
    if (save && v && v !== s.title) send({ cmd: "rename", key: s.id, title: v });
    ui.renderList();
  };
  inp.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") finish(true); if (e.key === "Escape") finish(false); };
  inp.onblur = () => finish(true);
  inp.onclick = (e) => e.stopPropagation();
}
function deleteSession(id) {   // direkt, ohne Rückfrage
  const s = ui.sessions.find((x) => (x.key || x.id) === id) || { id };
  ui.deleting.set(id, s);
  delete ui.views[id]; delete ui.states[id]; delete ui.badges[id];
  ui.sessions = ui.sessions.filter((x) => (x.key || x.id) !== id);
  savePins(loadPins().filter((p) => p !== id));
  if (ui.current === id) ui.home(); else ui.renderList();
  send({ cmd: "delete", key: id });
}
function confirmDelete(s) {
  modal.kind = "confirm";
  const b = $("modal-body");
  b.replaceChildren();
  b.parentNode.classList.add("small");
  b.append(el("h2", "", "Sitzung löschen?"),
    el("div", "", `„${s.title || "(ohne Titel)"}“ wird endgültig gelöscht – samt Verlauf. Das lässt sich nicht rückgängig machen.`));
  const rb = el("div", "row-btns");
  const no = el("button", "btn", "Abbrechen"); no.onclick = () => modal.close();
  const yes = el("button", "btn danger", "Löschen");
  yes.onclick = () => { yes.disabled = true; yes.textContent = "Lösche …"; send({ cmd: "delete", key: s.id }); };
  rb.append(no, yes);
  b.append(rb);
  $("modal").hidden = false;
  no.focus();
}

// --- Anhänge: Plus-Knopf, Einfügen, Drag-and-Drop ---
const MAX_FILE = 30 * 1024 * 1024;
function fmtSize(n) { return n < 1024 ? n + " B" : n < 1048576 ? Math.round(n / 1024) + " KB" : (n / 1048576).toFixed(1) + " MB"; }
// Gewählter Ordner wird der Projektordner und bleibt es, bis ein anderer gewählt wird
function setProject(p) {
  if (!p) return;
  ui.draftCwd = p;
  prefs.projdir = p;
  savePrefs();
  ui.renderChips();
}
// Gezogene Ordner wandern in den Projektordner, Dateien bleiben als Anhang
function folderAbspalten(items) {
  const dirs = items.filter((i) => i.dir), dateien = items.filter((i) => !i.dir);
  for (const d of dirs) setProject(d.path);
  if (dateien.length) { attach.items.push(...dateien); attach.render(); }
}
const attach = {
  menu(m) {
    menu.item(m, { t: "Dateien oder Bilder", d: "Mehrere auf einmal möglich", i: "clip", click: () => send({ cmd: "pick", kind: "files" }) });
    menu.item(m, { t: "Ordner als Projektordner", d: "Wird der Projektordner – bis ein anderer gewählt wird", i: "folder", click: () => send({ cmd: "pick", kind: "folders" }) });
  },
  items: [],
  take() { const a = this.items; this.items = []; this.render(); return a; },
  restore(a) { this.items = a.concat(this.items); this.render(); },
  add(files) {
    for (const f of files) {
      if (f.size > MAX_FILE) { ui.error(ui.current, `${f.name} ist zu groß (${fmtSize(f.size)}, höchstens 30 MB)`); continue; }
      const r = new FileReader();
      r.onload = () => {
        const url = String(r.result);
        const item = { name: f.name || "eingefügt.png", mime: f.type || "application/octet-stream", size: f.size,
                       data: url.slice(url.indexOf(",") + 1) };
        if (/^image\//.test(item.mime)) item.preview = url;
        this.items.push(item); this.render();
      };
      r.readAsDataURL(f);
    }
  },
  render() {
    const box = $("attach");
    box.replaceChildren();
    box.hidden = !this.items.length;
    this.items.forEach((a, i) => {
      const c = el("div", "att");
      if (a.preview) { const img = el("img"); img.src = a.preview; c.append(img); }
      else if (a.dir) { const f = el("div", "ft"); f.append(icon("folder", 18)); c.append(f); }
      else c.append(el("div", "ft", (a.name.split(".").pop() || "").slice(0, 4)));
      const t = el("div"); t.style.minWidth = "0";
      t.append(el("div", "an", a.name), el("div", "as", a.dir ? "Ordner" : fmtSize(a.size)));
      const x = el("button", "ax", "✕"); x.title = "Entfernen";
      x.onclick = () => { this.items.splice(i, 1); this.render(); };
      c.append(t, x);
      box.append(c);
    });
    ui.renderInput();
  },
};

// --- Ribbon: Nutzung, Zwischenspeicher (warm/kalt) und Kontext über dem Eingabefeld ---
// Nachgebaut nach robonuggets/ribbon (MIT, © 2026 Jay E | RoboNuggets): gleiche Farben, Robo-Figur, Preise.
const RB = { BG: "#24221c", TEXT: "var(--text)", MUTED: "var(--dim)", ORANGE: "var(--accent)", YELLOW: "var(--warn)",
  warm: "#cc6363", cold: "#6aaabd", TTL_MIN: 60 };
const RB_MODELS = [
  { id: "fable", name: "Fable", input: 10, read: 0.25 }, { id: "opus", name: "Opus", input: 4, read: 0.2 },
  { id: "sonnet", name: "Sonnet", input: 2, read: 0.2 }, { id: "haiku", name: "Haiku", input: 0.5, read: 0.05 },
];
const rbCost = (m, mode, tokens) => (tokens / 1e6) * (mode === "cold" ? m.input * 2 : m.read);
const rbUsd = (n) => "$" + n.toFixed(2);
const rbDur = (ms) => {
  const mins = Math.max(0, Math.round(ms / 60000));
  if (mins < 60) return mins + "m";
  const h = Math.floor(mins / 60);
  return h < 24 ? `${h}h ${mins % 60}m` : `${Math.floor(h / 24)}d ${h % 24}h`;
};
function rbMix(a, b, t) {
  return "#" + [1, 3, 5].map((i) => Math.round(parseInt(a.substr(i, 2), 16) * (1 - t) + parseInt(b.substr(i, 2), 16) * t).toString(16).padStart(2, "0")).join("");
}
function roboSvg(mode, size) {
  const PIX = ["..X..X..", "XXXXXXXX", "XXXXXXXX", "X.XXXX.X", "XXXXXXXX", "XXXXXXXX", "X..XX..X"];
  const px = (u, fill) => { let d = ""; PIX.forEach((row, y) => [...row].forEach((ch, x) => { if (ch === "X") d += `M${x * u} ${y * u}h${u}v${u}h${-u}z`; })); return `<path d="${d}" fill="${fill}"/>`; };
  const ease = 'calcMode="spline" keyTimes="0;0.5;1" keySplines=".45 0 .55 1;.45 0 .55 1"';
  let g;
  if (mode === "warm") {
    const u = size / 10, C = RB.warm;
    g = `<g transform="translate(${u} ${1.6 * u})" shape-rendering="crispEdges">` +
      `<ellipse cx="${4 * u}" cy="${7.75 * u}" rx="${3 * u}" ry="${0.42 * u}" fill="#000" opacity=".4"><animate attributeName="rx" values="${3 * u};${2.3 * u};${3 * u}" dur="1.2s" repeatCount="indefinite" ${ease}/></ellipse>` +
      `<g><animateTransform attributeName="transform" type="translate" values="0 0;0 ${-1.1 * u};0 0" dur="1.2s" repeatCount="indefinite" ${ease}/>` + px(u, C) +
      `<g opacity="0"><rect x="${u}" y="${3 * u}" width="${u}" height="${u}" fill="${C}"/><rect x="${6 * u}" y="${3 * u}" width="${u}" height="${u}" fill="${C}"/>` +
      `<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;0.9;0.91;0.95;1" dur="3.4s" repeatCount="indefinite"/></g></g></g>`;
  } else {
    const u = size / 12.2, ice = rbMix(RB.cold, "#ffffff", 0.5), bx = -1.2 * u, by = -1.2 * u, bw = 10.4 * u, bh = 9.4 * u;
    g = `<g transform="translate(${1.6 * u} ${1.6 * u})">` + px(u, ice) +
      `<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" rx="${1.5 * u}" fill="${RB.cold}" fill-opacity=".28" stroke="${ice}" stroke-width="${0.38 * u}"/>`;
    for (const ix of [1.4, 4.4, 7.2]) g += `<path d="M${bx + ix * u} ${by + bh}h${0.9 * u}l${-0.45 * u} ${1.5 * u}z" fill="${ice}"/>`;
    const sx = bx + bw - 0.2 * u, sy = by + 0.2 * u, r = 1.1 * u;
    g += `<path d="M${sx} ${sy - r}L${sx + 0.25 * r} ${sy - 0.25 * r}L${sx + r} ${sy}L${sx + 0.25 * r} ${sy + 0.25 * r}L${sx} ${sy + r}L${sx - 0.25 * r} ${sy + 0.25 * r}L${sx - r} ${sy}L${sx - 0.25 * r} ${sy - 0.25 * r}z" fill="#fff"><animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;0.55;0.7;0.85;1" dur="2.8s" repeatCount="indefinite"/></path></g>`;
  }
  const span = el("span");
  span.style.display = "inline-flex";
  span.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" overflow="visible">${g}</svg>`;
  return span;
}
const ribbon = {
  family(v) {
    const m = String((v && v.model) || prefs.model || "").toLowerCase();
    return RB_MODELS.find((x) => m.includes(x.id)) || null;
  },
  render() {
    const box = $("ribbon");
    box.replaceChildren();
    const L = ui.limits || {};
    const wins = [["seven_day", "7D", RB.ORANGE, L.seven_day], ["five_hour", "5H", RB.YELLOW, L.five_hour]]
      .filter((w) => w[3] && w[3].pct !== null && w[3].pct !== undefined);
    const v = ui.current ? ui.view(ui.current) : null;
    const now = Date.now();
    const row = el("div", "rb-row");
    if (isDeepseek(prefs.model)) {   // nach Tokens bezahlt: Kosten statt Claude-Limits
      const c = ui.costs || {};
      row.append(el("span", "rb-label", "KOSTEN"));
      for (const [n, x, col] of [["Chat", ui.current ? (v.cost || 0) : 0, RB.ORANGE], ["Heute", c.today, RB.YELLOW], ["Guthaben", c.balance, RB.TEXT]]) {
        if (x === null || x === undefined) continue;
        const b = el("span", "rb-win"), l = el("span", "left", n === "Guthaben" ? rbUsd(x) : usd(x));
        l.style.color = col;
        b.append(el("span", "n", n), l);
        row.append(b);
      }
      row.title = "Geschätzt aus Tokens und Modellpreis. Verbindlich ist die Abrechnung beim Anbieter.";
      row.append(el("span", "rb-grow"));
      this.ctx(row, v);
      box.append(row);
      return;
    }
    row.append(el("span", "rb-label", "USAGE"));
    if (!wins.length) row.append(el("span", "rb-wait", "wartet auf die erste Antwort"));
    for (const [, name, col, w] of wins) {
      const left = Math.max(0, 100 - w.pct);
      const on = Math.max(0, Math.min(10, Math.round(left / 10)));
      const b = el("span", "rb-win");
      const dots = el("span", "dots");
      const a = el("span", "", "●".repeat(on)); a.style.color = col;
      dots.append(a, el("span", "off", "·".repeat(10 - on)));
      const lf = el("span", "left", left + "% left"); lf.style.color = col;
      b.append(el("span", "n", name), dots, lf);
      if (left < 15) b.append(el("span", "low", "LOW"));
      if (w.resets_at) b.append(el("span", "rs", "· " + rbDur(w.resets_at * 1000 - now)));
      row.append(b);
    }
    // Zwischenspeicher: warm eine Stunde nach der letzten Anfrage, danach kalt
    let mode = null, idle = 0;
    const tokens = v && v.ctx ? v.ctx.total : 0;
    if (v && v.lastAt && tokens > 0) {
      idle = Math.max(0, now - v.lastAt);
      mode = idle >= RB.TTL_MIN * 60000 ? "cold" : "warm";
      const fam = this.family(v);
      const c = el("span", "rb-cache");
      const chip = el("span", "rb-chip", mode === "warm" ? "WARM" : "COLD"); chip.style.background = RB[mode];
      c.append(roboSvg(mode, 24), chip);
      const t = el("span", "", mode === "warm" ? ` ${Math.max(0, RB.TTL_MIN - Math.floor(idle / 60000))}m left` : ` ${rbDur(idle)}`);
      t.style.color = RB[mode]; t.style.fontWeight = "700";
      c.title = mode === "warm" ? "Zwischenspeicher warm: die nächste Nachricht ist günstig" : "Zwischenspeicher kalt: die nächste Nachricht liest alles neu ein";
      c.append(t);
      if (mode === "cold" && fam) { const k = el("span", "", " · " + rbUsd(rbCost(fam, "cold", tokens)) + " next"); k.style.fontWeight = "700"; c.append(k); }
      row.append(c);
    }
    row.append(el("span", "rb-grow"));
    this.ctx(row, v);
    box.append(row);
  },
  ctx(row, v) {
    const c = v && v.ctx;
    const p = c && c.max ? Math.round((c.total / c.max) * 100) : null;
    const k = el("span", "rb-ctx", "Kontext ");
    const n = el("span", "", p === null ? "–" : p + "%");
    n.style.color = p === null ? RB.MUTED : p >= 35 ? RB.ORANGE : p >= 25 ? RB.YELLOW : RB.TEXT;
    k.append(n);
    row.append(k);
  },
};
setInterval(() => ribbon.render(), 30000);
const askCosts = () => { if (isDeepseek(prefs.model)) send({ cmd: "costs", key: ui.current }); };
setInterval(askCosts, 5 * 60000);
setInterval(() => send({ cmd: "limits" }), 5 * 60000);  // frische Nutzung alle 5 Minuten
$("export-btn").append(icon("export", 18));
$("export-btn").onclick = () => send({ cmd: "export" });

// --- Verdrahtung ---
$("side-toggle").append(icon("side", 18));
$("side-open").append(icon("side", 18));
$("link-deepseek").append(icon("deepseek", 18));
$("link-venice").append(icon("venice", 18));
$("new-btn").querySelector(".plus").append(icon("plus", 14));
const toggleSide = () => document.body.classList.toggle("side-hidden");
$("side-toggle").onclick = toggleSide;
$("side-open").onclick = toggleSide;
$("new-btn").onclick = () => ui.home();
$("input").addEventListener("input", () => { autoGrow(); ui.renderInput(); });
$("input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ui.submit(); }
});
$("send-btn").onclick = () => ui.submit();
$("model-chip").onclick = (e) => menu.open(e.currentTarget, modelMenu);
$("harness-chip").onclick = (e) => menu.open(e.currentTarget, harnessMenu);
$("mode-chip").onclick = (e) => menu.open(e.currentTarget, modeMenu);
$("add-btn").append(icon("plus", 16));
$("add-btn").onclick = (e) => menu.open(e.currentTarget, attach.menu);
$("stop-btn").append(icon("stop", 14));
$("stop-btn").onclick = () => { if (ui.current) ui.stop(ui.current); };
$("file-input").onchange = (e) => { attach.add([...e.target.files]); e.target.value = ""; };
$("input").addEventListener("paste", (e) => {
  const files = [...(e.clipboardData ? e.clipboardData.files : [])];
  if (files.length) { e.preventDefault(); attach.add(files); }
});
let dragDepth = 0;
const hasFiles = (e) => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
window.addEventListener("dragenter", (e) => { if (!hasFiles(e)) return; e.preventDefault(); dragDepth++; if (!$("input").disabled) $("drop").hidden = false; });
window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
window.addEventListener("dragleave", (e) => { if (!hasFiles(e)) return; dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) $("drop").hidden = true; });
window.addEventListener("drop", (e) => {
  e.preventDefault(); dragDepth = 0; $("drop").hidden = true;
  if (e.dataTransfer && e.dataTransfer.files.length && !$("input").disabled) { attach.add([...e.dataTransfer.files]); $("input").focus(); }
});
$("account").onclick = (e) => menu.open(e.currentTarget, accountMenu);
$("modal").addEventListener("mousedown", (e) => { if (e.target.id === "modal") modal.close(); });
$("modal").querySelector(".modal-x").onclick = () => modal.close();
$("cwd-chip").onclick = (e) => menu.open(e.currentTarget, cwdMenu);
document.addEventListener("mousedown", (e) => {
  if (!$("menu").hidden && !e.target.closest("#menu") && !e.target.closest(".chip") && !e.target.closest("#account") && !e.target.closest("#add-btn")) menu.close();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { menu.close(); modal.close(); }
  if (e.ctrlKey && e.key.toLowerCase() === "n") { e.preventDefault(); ui.home(); }
  if (e.ctrlKey && e.key === "b") { e.preventDefault(); toggleSide(); }
});
document.addEventListener("click", (e) => {
  const a = e.target.closest("a[href]");
  if (a) { e.preventDefault(); send({ cmd: "link", url: a.getAttribute("href") }); }
});
window.addEventListener("resize", () => menu.close());

// gespeicherte Einstellungen an das Backend geben
if (prefs.auth === "api") send({ cmd: "auth", value: "api" });
send({ cmd: "apikey", action: "info" });
send({ cmd: "venicekey", action: "info" });
send({ cmd: "deepseekkey", action: "info" });
send({ cmd: "ockey", action: "info" });
send({ cmd: "groqkey", action: "info" });
send({ cmd: "geminikey", action: "info" });
send({ cmd: "zaikey", action: "info" });
send({ cmd: "kilokey", action: "info" });
if (prefs.model) send({ cmd: "model", value: prefs.model });
if (prefs.mode !== "default") send({ cmd: "mode", value: prefs.mode });
send({ cmd: "project_free", value: !!prefs.projfree });
send({ cmd: "start" }); send({ cmd: "effort", value: prefs.effort });
applyLook();
send({ cmd: "harness", value: prefs.harness });
send({ cmd: "profile" });
send({ cmd: "limits" });
send({ cmd: "account" });
ui.home();
setInterval(() => send({ cmd: "list" }), 30000);
send({ cmd: "list" });

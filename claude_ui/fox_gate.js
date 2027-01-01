// Pi-Erweiterung der App: meldet den gewählten Anbieter an und fragt vor jedem Werkzeug bei der Oberfläche nach.
const E = process.env;
const cfg = { url: E.FOX_BASE_URL, key: E.FOX_KEY || "", api: E.FOX_API || "anthropic-messages",
  model: E.FOX_MODEL, ctx: Number(E.FOX_CONTEXT) || 65536, image: E.FOX_IMAGE === "1" };
for (const k of ["FOX_BASE_URL", "FOX_KEY", "FOX_API", "FOX_MODEL", "FOX_CONTEXT", "FOX_IMAGE"]) delete E[k];   // Befehle, die Pi startet, sollen den Schlüssel nicht erben

export default function (pi) {
  pi.registerProvider("fox", {
    name: "Fox", baseUrl: cfg.url, apiKey: cfg.key.replace(/\$/g, "$$$$") || "lokal", api: cfg.api,
    models: [{ type: "chat", id: cfg.model, name: cfg.model, reasoning: true, input: cfg.image ? ["text", "image"] : ["text"],
               cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: cfg.ctx, maxTokens: Math.min(16384, cfg.ctx / 4) }],
  });
  pi.on("tool_call", async (event, ctx) => {
    const ok = await ctx.ui.confirm("fox-gate", JSON.stringify({ tool: event.toolName, id: event.toolCallId, input: event.input }));
    if (!ok) return { block: true, reason: "Vom Nutzer abgelehnt" };
  });
}

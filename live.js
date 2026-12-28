// Browser helper used by every demo page for its "Try it with your own data" panel.
// Set the gateway address once in live-config.js: window.LIVE_AI_URL = "https://<name>.<account>.workers.dev".
// When it is empty or unreachable, pages fall back to their offline engine and say so.
(() => {
  const base = () => String(window.LIVE_AI_URL || "").replace(/\/+$/, "");
  let statusCache = null;
  async function status() {
    if (!base()) return { live: false, reason: "not_configured" };
    if (statusCache) return statusCache;
    try {
      const r = await fetch(base() + "/v1/status", { method: "GET" });
      statusCache = r.ok ? await r.json() : { live: false, reason: "http_" + r.status };
    } catch { statusCache = { live: false, reason: "unreachable" }; }
    return statusCache;
  }
  async function call(task, body) {
    if (!base()) return { ok: false, error: "not_configured", message: "Live AI is not connected on this copy of the demo." };
    try {
      const r = await fetch(base() + "/v1/" + task, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
      const j = await r.json().catch(() => ({}));
      return r.ok ? { ok: true, ...j } : { ok: false, status: r.status, error: j.error || "http_" + r.status, message: j.message || "The live AI could not answer." };
    } catch { return { ok: false, error: "unreachable", message: "Could not reach the live AI." }; }
  }
  window.LiveAI = { status, call, configured: () => Boolean(base()) };
})();

// Live panel test: a tiny DOM shim, LiveAI stubbed through window.fetch. Run: node --test tests/live.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const ROOT = new URL("..", import.meta.url);
const FILES = ["live-config.js", "live.js", "live-samples.js", "live-engine.js", "live-panel.js"];
function makeEl(id) {
  const h = {};
  return { id, value: "", innerHTML: "", textContent: "", disabled: false, dataset: {}, files: null, addEventListener(t, fn) { h[t] = fn; }, click() { if (h.click) return h.click({ target: this }); } };
}
function load({ url = "", fetch = async () => { throw new Error("fetch must not be called offline"); } } = {}) {
  const els = new Map();
  const document = { body: { dataset: {} }, getElementById: id => { if (!els.has(id)) els.set(id, makeEl(id)); return els.get(id); } };
  const calls = [];
  const ctx = { document, console, Promise, JSON, URL, FileReader: class {}, fetch: async (u, o) => { calls.push({ url: u, body: o && o.body ? JSON.parse(o.body) : null }); return fetch(u, o); } };
  ctx.window = ctx; vm.createContext(ctx);
  for (const f of FILES) vm.runInContext(readFileSync(new URL(f, ROOT), "utf8"), ctx, { filename: f });
  ctx.LIVE_AI_URL = url;
  return { ctx, L: ctx.SEO_LIVE, E: ctx.SeoEngine, el: id => document.getElementById(id), calls, body: document.body };
}
const reply = (status, json) => ({ ok: status < 400, status, json: async () => json });

test("engine port matches the Python tool on the sample export (cannibalization first, same click estimates)", () => {
  const { E } = load();
  const csv = readFileSync(new URL("data/gsc_queries.csv", ROOT), "utf8");
  const r = E.findOpportunities(E.parseGSC(csv).rows, { brandTerms: ["second tick"], minImpressions: 500, months: 3 });
  const o = r.opportunities;
  assert.equal(o[0].type, "cannibalization"); assert.equal(o[0].query, "rolex submariner price"); assert.equal(o[0].primary, "/blog/rolex-submariner-buying-guide");
  // values from python3 -m tools.cli find-topics (est_monthly_clicks)
  const est = Object.fromEntries(o.map(x => [x.query, x.est]));
  assert.equal(JSON.stringify([est["rolex submariner price"], est["rolex service cost"], est["fake rolex vs real"], est["rolex serial number lookup"], est["do watch papers matter"]]), "[478,177,130,219,31]");
  assert.ok(!o.some(x => x.query.startsWith("second tick")), "navigational skipped");
  assert.ok(!o.some(x => x.query === "moonwatch history"), "below the impressions threshold");
  for (const x of o) { assert.ok(x.formula.endsWith("= " + x.score)); assert.ok(x.score >= 0 && x.score <= 100); }
});

test("CSV parsing: any column order, CTR as '3.2%', quoted thousands, semicolon export with decimal commas", () => {
  const { E } = load();
  const a = E.parseGSC('Position,CTR,Top queries,Impressions,Clicks\n11.2,3.2%,"rolex, used","1,400",45\n');
  assert.equal(a.rows[0].query, "rolex, used"); assert.equal(a.rows[0].impressions, 1400); assert.equal(a.rows[0].ctr, 0.032); assert.equal(a.hasPages, false);
  const b = E.parseGSC("Query;Landing page;Clicks;Impressions;CTR;Position\nused rolex;/a;12;1.400;0,86 %;11,2\n");
  assert.equal(b.rows[0].impressions, 1400); assert.equal(b.rows[0].position, 11.2); assert.ok(Math.abs(b.rows[0].ctr - 0.0086) < 1e-9);
  assert.throws(() => E.parseGSC("Keyword,Volume\nx,1\n"), /Missing column/);
});

test("offline: notice shown, opportunities scored in code, template brief and code-only review render", async () => {
  const p = load();
  p.L.fillA(); p.L.findOps();
  assert.match(p.el("seo-ops").innerHTML, /Cannibalization/); assert.match(p.el("seo-ops").innerHTML, /100 x \(0\.50 x/);
  await p.L.brief("O01");
  assert.match(p.el("seo-notice-a").innerHTML, /Live AI isn&#39;t connected on this copy\. Showing the offline engine instead\./);
  assert.match(p.el("seo-brief").innerHTML, /Template \(code\)/); assert.match(p.el("seo-brief").innerHTML, /Make \/blog\/rolex-submariner-buying-guide the one page/);
  p.L.fillB(); await p.L.review();
  const r = p.el("seo-review-out").innerHTML;
  assert.match(r, /<mark class="f-ai"[^>]*>In today&#39;s fast-paced world<\/mark>/); assert.match(r, /<mark class="f-claim"[^>]*>300%<\/mark>/);
  assert.match(r, /needs live AI/); assert.equal(p.calls.length, 0);
});

test("live: only the chosen opportunity goes to Claude; brief and quoted review notes render with model and cost", async () => {
  const BRIEF = { working_title: "Rolex Service Cost in the UK", search_intent: "commercial", angle: "Answer the price question first.", outline: [{ h2: "What a Rolex service includes", h3s: ["Movement", "Case"], notes: "No prices without a source." }], faqs: ["How often should a Rolex be serviced?"], entities: ["Rolex", "service interval"], internal_link_ideas: ["Link from /blog/watch-servicing-cost"], what_not_to_do: ["Don't quote prices without a source."] };
  const REVIEW = { top_issues: [{ quote: "Submariner prices have risen 300% since 2015", problem: "Unsourced figure.", suggestion: "Cite a price index or cut it." }, { quote: "This sentence is not in the draft", problem: "x", suggestion: "y" }], tone_notes: "Generic and salesy.", missing_sections: ["How to check papers"] };
  const p = load({ url: "https://gw.test", fetch: async u => u.endsWith("/v1/seo-brief") ? reply(200, { output: BRIEF, model: "claude-opus-5-6", usage: { input_tokens: 700, output_tokens: 600 }, cost_usd: 0.0148 }) : reply(200, { output: REVIEW, model: "claude-opus-5-6", usage: { input_tokens: 900, output_tokens: 300 }, cost_usd: 0.0096 }) });
  p.L.fillA(); p.L.findOps();
  const id = p.L.state().ops.opportunities.find(x => x.query === "rolex service cost").id;
  await p.L.brief(id);
  const sent = p.calls[0].body;
  assert.equal(sent.opportunity.query, "rolex service cost"); assert.equal(sent.opportunity.type, "striking_distance");
  assert.ok(sent.related.length <= 10 && sent.related.length > 0); assert.ok(!("rows" in sent) && JSON.stringify(sent).length < 4000, "the export itself is not sent");
  const b = p.el("seo-brief").innerHTML;
  assert.match(b, /Rolex Service Cost in the UK/); assert.match(b, /claude-opus-5-6 · \$0\.0148/); assert.match(b, /H3 Movement/);
  p.L.fillB(); await p.L.review();
  const r = p.el("seo-review-out").innerHTML;
  assert.match(r, /class="f-claude[^"]*"[^>]*>[^<]*Submariner prices have risen/); assert.match(r, /<sup class="cnum">C1<\/sup>/);
  assert.match(r, /quote not found in the draft/); assert.match(r, /How to check papers/); assert.match(r, /<i class="tag by-code">Code<\/i>/);
});

test("live: an error answer shows the message and falls back to the offline engine", async () => {
  const p = load({ url: "https://gw.test", fetch: async () => reply(429, { error: "budget_reached", message: "Today's demo budget is used up. The offline example still works." }) });
  p.L.fillA(); p.L.findOps(); await p.L.brief("O01");
  assert.match(p.el("seo-notice-a").innerHTML, /budget is used up.*Showing the offline engine instead/);
  assert.match(p.el("seo-brief").innerHTML, /Template \(code\)/);
  p.L.fillB(); await p.L.review();
  assert.match(p.el("seo-notice-b").innerHTML, /budget is used up/); assert.match(p.el("seo-review-out").innerHTML, /f-ai/);
});

test("draft checks: sourced figures pass, unsourced ones and AI tells are flagged; short drafts rejected", async () => {
  const { E, L, el } = load();
  const c = E.checkDraft("# T\n\nAccording to our 2026 price index, the median price was £11,400. Prices rose 40% in a year. Let's delve into it.");
  assert.equal(JSON.stringify(c.flags.filter(f => f.type === "unsourced_claim").map(f => f.match)), '["40%"]');
  assert.ok(c.flags.some(f => f.type === "ai_tell" && f.match === "delve"));
  el("seo-draft").value = "Too short."; await L.review();
  assert.match(el("seo-notice-b").innerHTML, /at least 200 characters/);
});

// "Try it with your own data": (A) a Search Console export -> opportunities (code) -> a brief for one of them (Claude);
// (B) a pasted draft -> rule checks (code) + editor notes that quote the draft (Claude).
// Claude is reached through the shared demo-ai-gateway; without it the page runs the code checks and a template brief.
(() => {
  const E = window.SeoEngine, X = window.SEO_LIVE_SAMPLES || {};
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const OFFLINE = "Live AI isn't connected on this copy. Showing the offline engine instead.";
  const MAX_CSV = 2_000_000, MAX_DRAFT = 8000;
  const TYPE = { cannibalization: ["Cannibalization", "t-bad"], striking_distance: ["Striking distance", "t-blue"] };
  const FLAG = {
    ai_tell: ["AI-tell phrase", "f-ai"], banned_phrase: ["Banned phrase", "f-ai"], unsourced_claim: ["Claim with no source", "f-claim"],
    passive: ["Passive voice", "f-passive"], long_sentence: ["Long sentence", "f-long"], monotone: ["Uniform sentence length", "f-long"],
  };
  let S = { csv: null, csvName: "", parsed: null, ops: null, brief: null, review: null };
  const live = () => Boolean(window.LiveAI && LiveAI.configured());
  const by = b => b && b.who === "claude"
    ? `<i class="tag by-ai">Claude</i> <span class="mute small">${esc(b.model)} · $${Number(b.cost || 0).toFixed(4)}${b.usage ? ` · ${b.usage.input_tokens} in / ${b.usage.output_tokens} out tokens` : ""}</span>`
    : `<i class="tag by-code">Template (code)</i> <span class="mute small">no model call</span>`;
  const CODE = '<i class="tag by-code">Code in your browser</i>';
  const note = (id, msg, kind = "info") => { $(id).innerHTML = msg ? `<p class="lnote ${kind}">${esc(msg)}</p>` : ""; };
  const setStage = (k, v) => { document.body.dataset[k] = v; };
  const pct = x => (x * 100).toFixed(1) + "%";

  /* ---------- A: Search Console -> opportunities -> brief ---------- */
  function loadCSV(text, name) {
    if (text.length > MAX_CSV) { note("seo-notice-a", "That file is larger than 2 MB; export fewer rows (Search Console exports up to 1,000).", "warn"); return; }
    S.csv = text; S.csvName = name || "pasted.csv";
    $("seo-file-name").textContent = `${S.csvName} · ${text.length.toLocaleString("en-US")} characters`;
  }
  function fillA() {
    loadCSV(X.csv, X.csv_name); $("seo-brand").value = X.brand; $("seo-brandname").value = X.brand_name; $("seo-core").value = X.core_terms; $("seo-minimp").value = "500"; $("seo-months").value = "3";
    note("seo-notice-a", "Sample loaded: a 90-day query + page export for a fictional watch marketplace.");
  }
  function findOps() {
    if (!S.csv) { note("seo-notice-a", "Choose a Search Console export (CSV) or press \"Fill with an example\".", "warn"); return; }
    try { S.parsed = E.parseGSC(S.csv); } catch (e) { note("seo-notice-a", e.message, "warn"); $("seo-ops").innerHTML = ""; return; }
    const split = v => String(v || "").split(",").map(s => s.trim()).filter(Boolean);
    const minImp = Math.max(0, Number($("seo-minimp").value) || 0), months = Math.min(16, Math.max(1, Number($("seo-months").value) || 3));
    S.ops = E.findOpportunities(S.parsed.rows, { brandTerms: split($("seo-brandname").value), coreTerms: split($("seo-core").value), minImpressions: minImp, months });
    S.brief = null; $("seo-brief").innerHTML = "";
    const p = S.parsed, o = S.ops.opportunities;
    note("seo-notice-a", "");
    let h = `<div class="who"><span>Parsed and scored: ${CODE} <span class="mute small">${p.rows.length} rows, ${S.ops.queries} queries${p.skipped ? `, ${p.skipped} row(s) skipped` : ""} · columns: ${esc(Object.entries(p.columns).map(([k, v]) => `${k} = "${v}"`).join(", "))}</span></span></div>`;
    if (!p.hasPages) h += '<p class="lnote info">This export has no page column, so cannibalization (two of your URLs on one query) can\'t be checked. Export queries with pages (Search Console API or Looker Studio) to see it.</p>';
    if (!o.length) h += `<p class="empty">No query ranks at positions 8-20 with at least ${minImp} impressions, and no query is split between two pages. Lower the minimum impressions and try again.</p>`;
    else h += `<p class="small mute">Score = 100 × (0.50 × demand + 0.25 × value + 0.25 × ease): demand = extra clicks/month if the page reached position 3 (log scale), value = intent weight × relevance to your core terms, ease from the current position. Pick one row: only that query, its numbers and up to 10 related queries are sent to Claude.</p>
      <div class="scroll"><table class="ops"><tr><th>#</th><th>Opportunity</th><th>Query</th><th>Impr.</th><th>Pos.</th><th>CTR</th><th>+clicks/mo</th><th>Score</th><th></th></tr>${o.map(x => `<tr><td class="mono">${x.id}</td><td><i class="tag ${TYPE[x.type][1]}">${TYPE[x.type][0]}</i></td><td><b>${esc(x.query)}</b><div class="small mute mono">${x.pages.map(pg => `${esc(pg.url)}${x.type === "cannibalization" ? ` (${Math.round(pg.share * 100)}%, pos ${pg.position})` : ""}`).join("<br>")}</div><div class="small mute">${esc(x.formula)}</div></td><td>${x.impressions.toLocaleString("en-US")}</td><td>${x.position}</td><td>${pct(x.ctr)}</td><td>${x.est}</td><td><b>${x.score}</b></td><td><button type="button" data-o="${x.id}">Write brief</button></td></tr>`).join("")}</table></div>`;
    $("seo-ops").innerHTML = h;
    setStage("seoOps", "yes");
  }
  async function brief(id) {
    const o = S.ops && S.ops.opportunities.find(x => x.id === id); if (!o) return;
    setStage("seoBrief", "busy");
    const related = E.relatedQueries(S.parsed.rows, o.query, 10);
    const brand = String($("seo-brand").value || "").trim().slice(0, 600) || "Not stated";
    const payload = { brand: brand.length >= 3 ? brand : "Not stated", opportunity: { query: o.query.slice(0, 200), type: o.type, impressions: o.impressions, clicks: o.clicks, ctr: Math.min(1, o.ctr), position: o.position, score: o.score, pages: o.pages.slice(0, 5).map(p => ({ url: p.url.slice(0, 300), impressions: p.impressions, position: p.position })) }, related: related.map(r => ({ query: r.query.slice(0, 200), impressions: r.impressions, position: r.position })) };
    $("seo-brief").innerHTML = '<p class="mute">Writing the brief…</p>';
    let out = null, who = null;
    if (live()) {
      const res = await LiveAI.call("seo-brief", payload);
      if (res.ok && res.output && Array.isArray(res.output.outline)) { out = res.output; who = { who: "claude", model: res.model, cost: res.cost_usd, usage: res.usage }; note("seo-notice-a", ""); }
      else note("seo-notice-a", `${res.message || "The live AI could not answer."} Showing the offline engine instead.`, "warn");
    } else note("seo-notice-a", OFFLINE);
    if (!out) { out = E.templateBrief(o, related); who = { who: "template" }; }
    S.brief = { o, out, who, payload };
    renderBrief(); setStage("seoBrief", "yes");
  }
  function renderBrief() {
    const { o, out: b, who, payload } = S.brief;
    const li = a => (a || []).map(x => `<li>${esc(x)}</li>`).join("") || "<li class=\"mute\">none</li>";
    $("seo-brief").innerHTML = `<div class="who"><span>Brief: ${by(who)}</span><span>Opportunity and related queries: ${CODE}</span></div>
      <div class="bcard"><p class="small mute" style="margin:0">${esc(o.id)} · ${esc(TYPE[o.type][0])} · “${esc(o.query)}” · score ${o.score}</p><h3 style="margin:4px 0">${esc(b.working_title)}</h3><p style="margin:0 0 8px"><i class="tag">${esc(b.search_intent)} intent</i> ${esc(b.angle)}</p>
      <div class="grid2"><div><h4>Outline</h4><ol>${b.outline.map(s => `<li><b>H2 ${esc(s.h2)}</b>${s.h3s.length ? `<ul class="small">${s.h3s.map(x => `<li>H3 ${esc(x)}</li>`).join("")}</ul>` : ""}<div class="small mute">${esc(s.notes)}</div></li>`).join("")}</ol><h4>FAQs</h4><ul class="small">${li(b.faqs)}</ul></div>
      <div><h4>Entities to cover</h4><p>${(b.entities || []).map(e => `<i class="tag">${esc(e)}</i>`).join(" ") || "–"}</p><h4>Internal links</h4><ul class="small">${li(b.internal_link_ideas)}</ul><h4>What not to do</h4><ul class="small">${li(b.what_not_to_do)}</ul></div></div></div>
      ${who.who !== "claude" ? '<p class="lnote info">This is a template built by code from your export. With live AI connected, Claude writes the brief from the same data.</p>' : ""}
      <details><summary>What was sent to Claude</summary><pre class="json">${esc(JSON.stringify(payload, null, 2))}</pre></details><details><summary>Show JSON</summary><pre class="json">${esc(JSON.stringify(b, null, 2))}</pre></details>`;
  }

  /* ---------- B: draft review ---------- */
  function fillB() { $("seo-draft").value = X.draft; $("seo-kw").value = X.keyword; note("seo-notice-b", "Sample loaded: a guest writer's draft with typical AI-written problems."); }
  async function review() {
    const draft = String($("seo-draft").value || "");
    if (draft.trim().length < 200) { note("seo-notice-b", "Paste a draft of at least 200 characters.", "warn"); return; }
    if (draft.length > MAX_DRAFT) { note("seo-notice-b", `The draft has ${draft.length.toLocaleString("en-US")} characters; the demo takes up to 8,000.`, "warn"); return; }
    setStage("seoReview", "busy");
    const code = E.checkDraft(draft);
    $("seo-review-out").innerHTML = '<p class="mute">Reviewing…</p>';
    let ai = null, who = null;
    if (live()) {
      const res = await LiveAI.call("seo-draft-review", { draft, keyword: String($("seo-kw").value || "").trim().slice(0, 100), brand: String($("seo-brand").value || "").trim().slice(0, 600) });
      if (res.ok && res.output && Array.isArray(res.output.top_issues)) { ai = res.output; who = { who: "claude", model: res.model, cost: res.cost_usd, usage: res.usage }; note("seo-notice-b", ""); }
      else note("seo-notice-b", `${res.message || "The live AI could not answer."} Showing the offline engine instead.`, "warn");
    } else note("seo-notice-b", OFFLINE);
    const issues = ai ? ai.top_issues.map((x, i) => ({ ...x, n: i + 1, at: E.findQuote(draft, x.quote) })) : [];
    S.review = { draft, code, ai, who, issues };
    renderReview(); setStage("seoReview", "yes");
  }
  function marked(draft, code, issues) {
    const labels = Array.from({ length: draft.length }, () => null);
    const add = (a, b, lab) => { for (let i = Math.max(0, a); i < Math.min(draft.length, b); i++) (labels[i] = labels[i] || []).push(lab); };
    for (const f of code.flags) {
      const [name, cls] = FLAG[f.type];
      const tip = `Code: ${name}${f.match ? " (" + f.match + ")" : ""}`;
      if (f.type === "long_sentence") add(f.start, f.end, { cls, tip });
      else for (const s of f.spans || [f]) add(s.start, s.end, { cls, tip });
    }
    const ends = {};
    for (const x of issues) if (x.at) { add(x.at.start, x.at.end, { cls: "f-claude", tip: `Claude #${x.n}: ${x.problem}` }); (ends[x.at.end] = ends[x.at.end] || []).push(x.n); }
    let h = "", i = 0;
    const key = l => l ? l.map(x => x.cls + x.tip).join("|") : "";
    while (i < draft.length) {
      let j = i + 1; while (j < draft.length && key(labels[j]) === key(labels[i]) && !ends[j]) j++;
      const t = esc(draft.slice(i, j)), l = labels[i];
      h += l ? `<mark class="${[...new Set(l.map(x => x.cls))].join(" ")}" title="${esc([...new Set(l.map(x => x.tip))].join("\n"))}">${t}</mark>` : t;
      if (ends[j]) h += ends[j].map(n => `<sup class="cnum">C${n}</sup>`).join("");
      i = j;
    }
    return h;
  }
  function renderReview() {
    const { draft, code, ai, who, issues } = S.review;
    const st = code.stats;
    const codeList = [...code.flags, ...code.doc].map(f => `<li><i class="tag by-code">Code</i> <b>${esc(FLAG[f.type][0])}</b>: ${esc(f.type === "long_sentence" && f.start !== undefined ? draft.slice(f.start, f.start + 70) + "…" : f.match)} <span class="mute">${esc(f.suggestion)}</span></li>`).join("");
    const aiList = ai ? issues.map(x => `<li><i class="tag by-ai">Claude</i> <b>C${x.n}</b> “${esc(x.quote)}”${x.at ? "" : ' <i class="tag t-warn">quote not found in the draft, not highlighted</i>'}<br>${esc(x.problem)} <span class="mute">Fix: ${esc(x.suggestion)}</span></li>`).join("") : "";
    $("seo-review-out").innerHTML = `<div class="who"><span>Rule checks: ${CODE}</span><span>Editor notes: ${ai ? by(who) : '<i class="tag">not run</i> <span class="mute small">needs live AI</span>'}</span></div>
      <div class="meter"><div><b>${st.words}</b><span>words</span></div><div><b>${st.avg_sentence_words}</b><span>avg words / sentence</span></div><div><b>${st.passive_pct}%</b><span>passive sentences</span></div><div><b>${st.flesch_reading_ease}</b><span>reading ease (Flesch)</span></div><div><b>${code.blocking}</b><span>blocking flags (no source, banned)</span></div></div>
      <p class="legend small"><span><mark class="f-ai">&nbsp;AI tell / banned&nbsp;</mark></span><span><mark class="f-claim">&nbsp;claim, no source&nbsp;</mark></span><span><mark class="f-passive">&nbsp;passive&nbsp;</mark></span><span><mark class="f-long">&nbsp;long sentence&nbsp;</mark></span><span><mark class="f-claude">&nbsp;Claude's note&nbsp;</mark><sup class="cnum">C1</sup></span></p>
      <div class="grid2"><div class="rdoc">${marked(draft, code, issues)}</div>
      <div>${ai ? `<h4>Claude: top issues</h4><ol class="flist">${aiList}</ol><h4>Tone</h4><p class="small">${esc(ai.tone_notes)}</p><h4>Missing sections</h4><ul class="small">${ai.missing_sections.map(m => `<li>${esc(m)}</li>`).join("") || "<li class=\"mute\">none</li>"}</ul>` : ""}
      <h4>Code: ${code.flags.length + code.doc.length} flag(s)</h4><ol class="flist">${codeList || "<li>No flags.</li>"}</ol></div></div>
      ${ai ? `<details><summary>Show JSON</summary><pre class="json">${esc(JSON.stringify(ai, null, 2))}</pre></details>` : ""}`;
  }

  function reset() {
    S = { csv: null, csvName: "", parsed: null, ops: null, brief: null, review: null };
    for (const id of ["seo-brand", "seo-brandname", "seo-core", "seo-draft", "seo-kw"]) $(id).value = "";
    $("seo-minimp").value = "100"; $("seo-months").value = "3"; $("seo-file-name").textContent = "No file chosen";
    for (const id of ["seo-ops", "seo-brief", "seo-review-out", "seo-notice-a", "seo-notice-b"]) $(id).innerHTML = "";
    setStage("seoOps", "no"); setStage("seoBrief", "no"); setStage("seoReview", "no");
  }

  $("seo-file").addEventListener("change", e => {
    const f = e.target.files && e.target.files[0]; if (!f) return;
    if (f.size > MAX_CSV) { note("seo-notice-a", "That file is larger than 2 MB.", "warn"); return; }
    const r = new FileReader(); r.onload = () => { loadCSV(String(r.result), f.name); note("seo-notice-a", ""); }; r.onerror = () => note("seo-notice-a", "Could not read that file.", "warn"); r.readAsText(f);
  });
  $("seo-sample").addEventListener("click", fillA);
  $("seo-find").addEventListener("click", findOps);
  $("seo-ops").addEventListener("click", e => { const b = e.target && e.target.closest && e.target.closest("[data-o]"); if (b) brief(b.dataset.o); });
  $("seo-draft-sample").addEventListener("click", fillB);
  $("seo-review").addEventListener("click", review);
  $("seo-mode").innerHTML = live() ? '<i class="tag t-ok">Live AI connected</i>' : '<i class="tag">Offline copy: code checks and template brief</i>';
  window.SEO_LIVE = { fillA, fillB, loadCSV, findOps, brief, review, reset, state: () => S };
})();

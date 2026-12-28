// Deterministic part of the "Try it with your own data" panel. Runs in the browser (and in node tests).
// Ported from tools/topics.py (GSC aggregation, striking distance, cannibalization, score formula),
// tools/check.py + tools/style.py (AI-tell phrases, banned phrases, passive voice, sentence length, unsourced claims).
// Claude only writes the brief for the one opportunity the visitor picks and the editor's notes on a draft.
(function (root) {
  "use strict";

  // ---------- CSV ----------
  function detectDelimiter(line) {
    const count = ch => { let n = 0, q = false; for (const c of line) { if (c === '"') q = !q; else if (c === ch && !q) n++; } return n; };
    return [",", ";", "\t"].map(d => [d, count(d)]).sort((a, b) => b[1] - a[1])[0][0];
  }
  function parseCSV(text) {
    text = String(text).replace(/^\uFEFF/, "");
    const firstLine = text.split(/\r?\n/).find(l => l.trim()) || "";
    const d = detectDelimiter(firstLine);
    const rows = []; let row = [], cell = "", q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c; continue; }
      if (c === '"') q = true;
      else if (c === d) { row.push(cell); cell = ""; }
      else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cell); rows.push(row); row = []; cell = ""; }
      else cell += c;
    }
    if (cell || row.length) { row.push(cell); rows.push(row); }
    return { delimiter: d, rows: rows.filter(r => r.some(x => x.trim())) };
  }
  const ALIASES = {
    query: ["query", "queries", "top queries", "search query", "search queries", "keyword", "keywords"],
    page: ["page", "pages", "top pages", "landing page", "landing pages", "url", "address"],
    clicks: ["clicks", "url clicks", "site clicks"],
    impressions: ["impressions", "url impressions", "site impressions"],
    ctr: ["ctr", "url ctr", "site ctr", "click through rate", "click-through rate"],
    position: ["position", "average position", "avg. position", "avg position", "average pos", "site position"],
  };
  const normHead = h => String(h).trim().toLowerCase().replace(/\s+/g, " ").replace(/^"|"$/g, "");
  function num(s, decimalComma) {
    let t = String(s ?? "").trim().replace(/[\s\u00a0%]/g, "");
    if (!t || t === "-") return null;
    if (decimalComma) t = t.replace(/\.(?=\d{3}(\D|$))/g, "").replace(",", ".");
    else t = t.replace(/,/g, "");
    const v = Number(t);
    return Number.isFinite(v) ? v : null;
  }
  // Search Console "Performance" export (Queries.csv, or a query+page export from the API / Looker Studio)
  function parseGSC(text) {
    const { delimiter, rows } = parseCSV(text);
    if (rows.length < 2) throw new Error("The file has no data rows.");
    const head = rows[0].map(normHead);
    const col = {};
    for (const [k, names] of Object.entries(ALIASES)) { const i = head.findIndex(h => names.includes(h)); if (i >= 0) col[k] = i; }
    const missing = ["query", "impressions", "position"].filter(k => col[k] === undefined);
    if (missing.length) throw new Error(`Missing column(s): ${missing.join(", ")}. Found: ${rows[0].join(", ")}. Export the Queries tab from Search Console > Performance.`);
    const decimalComma = delimiter === ";";
    const out = []; let skipped = 0;
    for (const r of rows.slice(1)) {
      const query = String(r[col.query] ?? "").trim();
      const impressions = num(r[col.impressions], decimalComma), position = num(r[col.position], decimalComma);
      if (!query || impressions === null || !(impressions > 0) || position === null) { skipped++; continue; }
      const clicks = col.clicks !== undefined ? num(r[col.clicks], decimalComma) || 0 : 0;
      let ctr = col.ctr !== undefined ? num(r[col.ctr], decimalComma) : null;
      if (ctr !== null && (String(r[col.ctr]).includes("%") || ctr > 1)) ctr = ctr / 100;
      if (ctr === null) ctr = clicks / impressions;
      out.push({ query, page: col.page !== undefined ? String(r[col.page] ?? "").trim() : "", clicks, impressions, ctr, position });
    }
    if (!out.length) throw new Error("No usable rows (each needs a query, impressions above 0 and a position).");
    return { rows: out, skipped, hasPages: col.page !== undefined, columns: Object.fromEntries(Object.entries(col).map(([k, i]) => [k, rows[0][i]])), delimiter };
  }

  // ---------- topics.py ----------
  const CTR = { 1: 0.28, 2: 0.157, 3: 0.11, 4: 0.08, 5: 0.062, 6: 0.048, 7: 0.038, 8: 0.031, 9: 0.026, 10: 0.022 };
  const INTENT_WEIGHT = { commercial: 1.0, transactional: 0.9, informational: 0.7, navigational: 0.0 };
  const STRIKING_MIN = 8, STRIKING_MAX = 20, CANNIBAL_SHARE = 0.15, CANNIBAL_MAX_POS = 30;
  const STOP = new Set("a an the and or of to in on for with is are was be do does how what why when can should vs your you it its my".split(" "));
  const tokens = t => String(t).toLowerCase().match(/[a-z0-9]+/g) || [];
  const keyTokens = t => new Set(tokens(t).filter(w => !STOP.has(w)));
  function jaccard(a, b) { a = new Set(a); b = new Set(b); let i = 0; for (const x of a) if (b.has(x)) i++; const u = a.size + b.size - i; return u ? i / u : 0; }
  function expectedCtr(pos) {
    if (pos <= 1) return CTR[1];
    if (pos <= 10) { const lo = Math.floor(pos), hi = Math.min(lo + 1, 10); return CTR[lo] + (CTR[hi] - CTR[lo]) * (pos - lo); }
    return Math.max(0.004, 0.022 - (pos - 10) * 0.0016);
  }
  function intent(q, brandTerms = []) {
    const k = q.toLowerCase();
    if (brandTerms.some(t => t && k.includes(t))) return "navigational";
    if (/^(how|what|why|when|is|are|should|do|does|can)\b/.test(k)) return "informational";
    if (/\bfor sale\b|\bcheap\b|\bdeals?\b|\bshop\b|\bbuy now\b|\bnear me\b/.test(k)) return "transactional";
    if (/\bbest\b|\bvs\b|\bversus\b|\breview\b|\bprice\b|\bworth\b|\bcompare|\balternative|\btop\b|\bcost\b/.test(k)) return "commercial";
    return "informational";
  }
  const escRe = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const relevance = (q, core) => !core.length ? 1.0 : core.some(t => new RegExp("\\b" + escRe(t) + "\\b", "i").test(q)) ? 1.0 : 0.4;
  const r1 = x => Math.round(x * 10) / 10, r3 = x => Math.round(x * 1000) / 1000;

  function aggregate(rows) {
    const by = new Map();
    for (const r of rows) {
      const q = by.get(r.query) || { query: r.query, impressions: 0, clicks: 0, pages: [] };
      q.impressions += r.impressions; q.clicks += r.clicks;
      q.pages.push({ page: r.page, impressions: r.impressions, clicks: r.clicks, position: r.position });
      by.set(r.query, q);
    }
    for (const q of by.values()) {
      q.position = r1(q.pages.reduce((t, p) => t + p.position * p.impressions, 0) / q.impressions);
      q.ctr = q.clicks / q.impressions;
      for (const p of q.pages) p.share = r3(p.impressions / q.impressions);
      q.pages.sort((a, b) => b.impressions - a.impressions);
    }
    return [...by.values()];
  }

  // opts: {brandTerms:[], coreTerms:[], minImpressions, months}
  function findOpportunities(rows, opts = {}) {
    const brandTerms = (opts.brandTerms || []).map(s => s.toLowerCase().trim()).filter(Boolean);
    const core = (opts.coreTerms || []).map(s => s.toLowerCase().trim()).filter(Boolean);
    const minImp = opts.minImpressions ?? 500, months = opts.months || 3;
    const gsc = aggregate(rows);
    const ops = [];
    const cannibal = new Set();
    for (const q of gsc) {
      const competing = q.pages.filter(p => p.page && p.share >= CANNIBAL_SHARE && p.position <= CANNIBAL_MAX_POS);
      if (competing.length < 2) continue;
      // primary = the URL whose slug is closest to the query, then the better position
      competing.sort((a, b) => jaccard(keyTokens(q.query), keyTokens(b.page)) - jaccard(keyTokens(q.query), keyTokens(a.page)) || a.position - b.position);
      cannibal.add(q.query);
      ops.push({ type: "cannibalization", query: q.query, impressions: q.impressions, clicks: q.clicks, ctr: q.ctr, position: q.position, pages: competing.map(p => ({ url: p.page, impressions: p.impressions, position: p.position, share: p.share })),
        primary: competing[0].page, est: Math.round(q.impressions / months * Math.max(0, expectedCtr(3) - q.ctr)), ease: 0.8 });
    }
    for (const q of gsc) {
      const it = intent(q.query, brandTerms);
      if (cannibal.has(q.query) || it === "navigational") continue;
      if (q.position >= STRIKING_MIN && q.position <= STRIKING_MAX && q.impressions >= minImp) {
        ops.push({ type: "striking_distance", query: q.query, impressions: q.impressions, clicks: q.clicks, ctr: q.ctr, position: q.position, pages: q.pages.filter(p => p.page).slice(0, 5).map(p => ({ url: p.page, impressions: p.impressions, position: p.position, share: p.share })),
          primary: q.pages[0].page, est: Math.round(q.impressions / months * Math.max(0, expectedCtr(3) - q.ctr)), ease: Math.round(100 * (0.5 + 0.5 * Math.max(0, Math.min(1, (STRIKING_MAX - q.position) / 12)))) / 100 });
      }
    }
    const top = Math.max(1, ...ops.map(o => o.est));
    for (const o of ops) {
      o.intent = intent(o.query, brandTerms);
      const demand = Math.log10(1 + o.est) / Math.log10(1 + top);
      const value = INTENT_WEIGHT[o.intent] * relevance(o.query, core);
      o.components = { demand: r3(demand), value: r3(value), ease: o.ease };
      o.score = Math.round(100 * (0.5 * demand + 0.25 * value + 0.25 * o.ease));
      o.formula = `100 x (0.50 x ${demand.toFixed(2)} + 0.25 x ${value.toFixed(2)} + 0.25 x ${o.ease.toFixed(2)}) = ${o.score}`;
    }
    ops.sort((a, b) => (b.type === "cannibalization") - (a.type === "cannibalization") || b.score - a.score || a.query.localeCompare(b.query));
    ops.forEach((o, i) => { o.id = "O" + String(i + 1).padStart(2, "0"); });
    return { opportunities: ops, queries: gsc.length };
  }
  function relatedQueries(rows, query, max = 10) {
    const kt = keyTokens(query);
    return aggregate(rows).filter(q => q.query !== query).map(q => ({ q, shared: [...keyTokens(q.query)].filter(t => kt.has(t)).length }))
      .filter(x => x.shared > 0).sort((a, b) => b.shared - a.shared || b.q.impressions - a.q.impressions).slice(0, max)
      .map(x => ({ query: x.q.query, impressions: x.q.impressions, position: x.q.position }));
  }

  // template brief for the offline fallback (code only, no model)
  function templateBrief(o, related) {
    const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
    const qs = related.filter(r => /^(how|what|why|when|is|are|should|do|does|can|which)\b/i.test(r.query));
    const others = related.filter(r => !qs.includes(r));
    const freq = new Map();
    for (const t of [o.query, ...related.map(r => r.query)].flatMap(x => [...keyTokens(x)])) freq.set(t, (freq.get(t) || 0) + 1);
    const pageTxt = o.primary || "the ranking page";
    return {
      working_title: cap(o.query) + (intent(o.query) === "informational" ? ": a clear answer" : ": what to know before you choose"),
      search_intent: intent(o.query),
      angle: o.type === "cannibalization"
        ? `Make ${o.primary} the one page for "${o.query}" and answer it in the first paragraph; ${o.pages.length} of your URLs split ${o.impressions.toLocaleString("en-US")} impressions at average position ${o.position}.`
        : `Update ${pageTxt}: it ranks ${o.position} for "${o.query}" with ${o.impressions.toLocaleString("en-US")} impressions and ${(o.ctr * 100).toFixed(1)}% CTR. Answer the query directly near the top.`,
      outline: [
        { h2: cap(o.query) + ": the short answer", h3s: [], notes: "Two or three sentences that answer the query; figures only with a source." },
        ...others.slice(0, 3).map(r => ({ h2: cap(r.query), h3s: [], notes: `Related query in your export (${r.impressions.toLocaleString("en-US")} impressions).` })),
        ...(qs.length ? [{ h2: "Questions people ask", h3s: qs.slice(0, 4).map(r => cap(r.query) + "?"), notes: "Short direct answers." }] : []),
      ],
      faqs: (qs.length ? qs : related).slice(0, 5).map(r => cap(r.query).replace(/\?*$/, "?")),
      entities: [...freq.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10).map(([t]) => t),
      internal_link_ideas: o.type === "cannibalization"
        ? o.pages.slice(1).map(p => `On ${p.url}: drop "${o.query}" from the title and headings and link once to ${o.primary} with that anchor.`)
        : [`Add 2-3 internal links to ${pageTxt} from related posts with the anchor "${o.query}".`],
      what_not_to_do: [
        o.type === "cannibalization" ? "Don't write another page for this query; that splits it further." : `Don't publish a new page for "${o.query}"; ${pageTxt} already ranks for it.`,
        "Don't add figures, prices or dates without a source.",
        "Don't stuff the exact query into every heading.",
      ],
    };
  }

  // ---------- check.py / style.py ----------
  const AI_TELLS = ["delve", "in today's fast-paced world", "it's important to note", "it is important to note", "in conclusion", "unlock",
    "elevate", "a testament to", "navigating the world of", "navigate the world of", "whether you're a seasoned", "timeless elegance",
    "look no further", "game-changer", "game changer", "rich tapestry", "in the realm of", "seamlessly", "embark on",
    "ever-evolving", "plethora", "furthermore", "moreover", "stands as", "when it comes to", "let's dive", "dive into",
    "peace of mind", "collecting journey", "first-time buyer or a seasoned"];
  const BANNED = ["guaranteed to appreciate", "investment-grade", "best investment", "will rise in value", "once in a lifetime", "must-have", "act now", "luxury lifestyle", "dream watch"];
  const SUPERLATIVE = /\b(most desirable|best investments?|the best|always|never fails|widely considered|guaranteed|the most|number one|unbeatable)\b/i;
  const NUMBER_WORDS = /\b(one|two|three|four|five|six|seven|eight|nine|ten|dozens?|hundreds?|thousands?|millions?|billions?)\b/i;
  const NUM = /£?\$?€?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?/;
  const REF = /\b\d{4,6}[A-Z]{1,4}\b/;
  const ENUMERATION = /\b(two|three|four|five|six|seven|eight|nine|ten)\s+(things|steps|checks|questions|ways|points|routes|signs)\b/gi;
  const NEGATED = /(n't|not|never)\s+always/gi;
  const PASSIVE = /\b(is|are|was|were|be|been|being|gets|got)\s+(\w+ly\s+)?(\w+ed|made|done|set|sold|seen|known|given|taken|kept|held|built|worn|paid)\b/i;
  // a sentence counts as sourced when it links or names where the figure comes from
  const SOURCED = /\]\(https?:|https?:\/\/|\baccording to\b|\bsource[sd]?:|\(source|\[\d+\]|\bdata from\b|\breported by\b|\bsurvey by\b|\bstudy by\b|\bfigures from\b/i;
  const LONG = 30;

  function syllables(w) { w = w.toLowerCase().replace(/[^a-z]/g, ""); if (!w) return 0; const g = w.match(/[aeiouy]+/g) || []; return Math.max(1, g.length - (w.endsWith("e") && g.length > 1 ? 1 : 0)); }
  const wordsOf = t => String(t).match(/[A-Za-z0-9£$%'’.,-]+/g) || [];

  // sentences with offsets into the raw draft; headings, frontmatter and list markers are skipped
  function sentenceSpans(md) {
    const s = String(md), out = [];
    let body = 0;
    const fm = s.match(/^---\n[\s\S]*?\n---\n/); if (fm) body = fm[0].length;
    const re = /\n\s*\n/g; const paras = []; let last = body, m;
    re.lastIndex = body;
    while ((m = re.exec(s))) { paras.push([last, m.index]); last = m.index + m[0].length; }
    paras.push([last, s.length]);
    for (let [a, b] of paras) {
      // drop heading lines inside the paragraph
      const chunk = s.slice(a, b);
      let off = 0;
      for (const line of chunk.split("\n")) {
        const la = a + off; off += line.length + 1;
        if (/^\s*#/.test(line) || /^\s*<!--/.test(line) || !line.trim()) continue;
        let st = la + (line.match(/^\s*([-*]\s+|\d+\.\s+)?/)[0].length);
        const end = la + line.length;
        const piece = s.slice(st, end);
        const splitRe = /(?<=[.!?])\s+(?=[A-Z0-9"'£])/g; let p = 0, mm;
        while ((mm = splitRe.exec(piece))) { out.push({ start: st + p, end: st + mm.index, text: piece.slice(p, mm.index) }); p = mm.index + mm[0].length; }
        if (piece.slice(p).trim()) out.push({ start: st + p, end: end, text: piece.slice(p) });
      }
    }
    // join lines of one paragraph that were split mid-sentence (no end punctuation)
    const merged = [];
    for (const x of out) {
      const prev = merged[merged.length - 1];
      if (prev && !/[.!?:"')\]]\s*$/.test(prev.text) && s.slice(prev.end, x.start).indexOf("\n\n") < 0 && !/^\s*[-*\d]/.test(s.slice(prev.end, x.start).replace(/^\n/, ""))) { prev.end = x.end; prev.text = s.slice(prev.start, x.end); }
      else merged.push({ ...x });
    }
    return merged;
  }
  function findAll(hay, needle) { const out = []; const h = hay.toLowerCase(), n = needle.toLowerCase(); let i = h.indexOf(n); while (i >= 0) { out.push(i); i = h.indexOf(n, i + n.length); } return out; }

  function checkDraft(md) {
    const sents = sentenceSpans(md);
    const flags = [];
    sents.forEach((s, i) => {
      for (const p of AI_TELLS) for (const at of findAll(s.text, p)) flags.push({ type: "ai_tell", sentence: i, start: s.start + at, end: s.start + at + p.length, match: s.text.substr(at, p.length), suggestion: "Say it plainly." });
      for (const p of BANNED) for (const at of findAll(s.text, p)) flags.push({ type: "banned_phrase", sentence: i, start: s.start + at, end: s.start + at + p.length, match: s.text.substr(at, p.length), suggestion: "No investment promises or hype." });
      const plain = s.text.replace(ENUMERATION, m => " ".repeat(m.length)).replace(NEGATED, m => " ".repeat(m.length));
      const sup = plain.match(SUPERLATIVE);
      const m = sup || plain.match(NUM) || plain.match(REF) || plain.match(NUMBER_WORDS);
      if (m && !SOURCED.test(s.text)) {
        // highlight every figure, reference and superlative in the sentence, report it once
        const spans = [];
        for (const rx of [SUPERLATIVE, NUM, REF, NUMBER_WORDS]) for (const x of plain.matchAll(new RegExp(rx.source, "gi"))) spans.push({ start: s.start + x.index, end: s.start + x.index + x[0].length });
        spans.sort((a, b) => a.start - b.start);
        flags.push({ type: "unsourced_claim", sentence: i, start: spans[0].start, end: spans[0].end, spans, match: [...new Set(spans.map(x => md.slice(x.start, x.end)))].join(", "), suggestion: "Add a source (link or 'according to ...'), rephrase without the figure, or cut it." });
      }
      const pm = s.text.match(PASSIVE);
      if (pm) flags.push({ type: "passive", sentence: i, start: s.start + pm.index, end: s.start + pm.index + pm[0].length, match: pm[0], suggestion: "Name who does it." });
      const n = wordsOf(s.text).length;
      if (n > LONG) flags.push({ type: "long_sentence", sentence: i, start: s.start, end: s.end, match: `${n} words`, suggestion: "Split it in two." });
    });
    const lens = sents.map(s => wordsOf(s.text).length);
    const ws = sents.flatMap(s => wordsOf(s.text));
    const mean = lens.length ? lens.reduce((a, b) => a + b, 0) / lens.length : 0;
    const sd = lens.length ? Math.sqrt(lens.reduce((t, x) => t + (x - mean) ** 2, 0) / lens.length) : 0;
    const syl = ws.reduce((t, w) => t + syllables(w), 0);
    const stats = {
      words: ws.length, sentences: sents.length, avg_sentence_words: r1(mean), sentence_words_stdev: r1(sd),
      passive_pct: r1(100 * sents.filter(s => PASSIVE.test(s.text)).length / Math.max(1, sents.length)),
      flesch_reading_ease: r1(206.835 - 1.015 * (Math.max(1, ws.length) / Math.max(1, sents.length)) - 84.6 * (syl / Math.max(1, ws.length))),
    };
    const doc = [];
    if (stats.passive_pct > 20) doc.push({ type: "passive", match: `${stats.passive_pct}% of sentences are passive`, suggestion: "Keep it under about 20%." });
    if (stats.avg_sentence_words > 22) doc.push({ type: "long_sentence", match: `average sentence ${stats.avg_sentence_words} words`, suggestion: "Aim for 12-20 words on average." });
    if (stats.sentences >= 8 && stats.sentence_words_stdev < 4) doc.push({ type: "monotone", match: `sentence length spread ${stats.sentence_words_stdev} words`, suggestion: "Mix short and longer sentences." });
    const counts = {}; for (const f of [...flags, ...doc]) counts[f.type] = (counts[f.type] || 0) + 1;
    return { sentences: sents, flags, doc, counts, stats, blocking: flags.filter(f => f.type === "unsourced_claim" || f.type === "banned_phrase").length };
  }

  // locate a quote from Claude in the draft: exact first, then ignoring case, whitespace and curly quotes
  function findQuote(md, quote) {
    const q = String(quote || "").trim(); if (q.length < 4) return null;
    const i = md.indexOf(q); if (i >= 0) return { start: i, end: i + q.length };
    const map = []; let norm = ""; let sp = false;
    const nc = c => c.replace(/[\u2018\u2019]/g, "'").replace(/[\u201C\u201D]/g, '"').replace(/[\u2013\u2014]/g, "-").toLowerCase();
    for (let k = 0; k < md.length; k++) { const c = md[k]; if (/\s/.test(c)) { if (!sp && norm) { norm += " "; map.push(k); } sp = true; continue; } sp = false; norm += nc(c); map.push(k); }
    const nq = nc(q.replace(/\s+/g, " ").replace(/^[*_"'\s]+|[*_"'\s]+$/g, ""));
    const j = norm.indexOf(nq); if (j < 0 || !nq) return null;
    return { start: map[j], end: map[j + nq.length - 1] + 1 };
  }

  const api = { parseCSV, parseGSC, aggregate, findOpportunities, relatedQueries, templateBrief, expectedCtr, intent, checkDraft, sentenceSpans, findQuote, AI_TELLS, BANNED };
  root.SeoEngine = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);

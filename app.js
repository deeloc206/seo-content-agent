// SEO agent dashboard: renders the real tool outputs stored in site/data.js (window.SEO).
(() => {
const D = window.SEO;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const sleep = ms => new Promise(ok => setTimeout(ok, matchMedia('(prefers-reduced-motion: reduce)').matches ? 20 : ms));
const TYPE = { fix_cannibalization: ['Fix cannibalization', 't-bad'], refresh: ['Refresh page', 't-blue'], new_post: ['New post', 't-ok'], landing_page: ['Category page', 't-warn'] };
const ST = { pending: 't-warn', approved: 't-ok', rejected: 't-bad', changes_requested: 't-bad' };
const MOVES = { pending: ['approved', 'rejected', 'changes_requested'], changes_requested: ['pending', 'rejected'], approved: [], rejected: [] };
let filter = 'all', open = null, shown = false, which = 'agent', queue = [], exported = false;

/* ---------- 1. topics ---------- */
function renderFilters() {
  const counts = {}; D.topics.topics.forEach(t => { counts[t.type] = (counts[t.type] || 0) + 1; });
  $('#filters').innerHTML = [['all', `All (${D.topics.topics.length})`], ...Object.entries(TYPE).map(([k, [l]]) => [k, `${l} (${counts[k] || 0})`])]
    .map(([k, l]) => `<button type="button" data-f="${k}" class="${filter === k ? 'on' : ''}">${esc(l)}</button>`).join('');
}
function topicDetail(t) {
  const m = t.metrics, c = t.components;
  const facts = [];
  if (m.impressions_90d) facts.push(`${m.impressions_90d.toLocaleString()} impressions in 90 days`);
  if (m.position) facts.push(`average position ${m.position}`);
  if (m.ctr !== undefined) facts.push(`CTR ${(m.ctr * 100).toFixed(1)}%`);
  if (m.group_volume) facts.push(`${m.group_volume.toLocaleString()} searches/month across ${m.keywords.length} keyword(s)`);
  if (m.kd !== undefined) facts.push(`KD ${m.kd}`);
  if (m.competitor_best_position) facts.push(`best competitor at #${m.competitor_best_position}`);
  if (m.gsc_impressions_90d) facts.push(`we already show at #${m.gsc_position} with ${m.gsc_impressions_90d.toLocaleString()} impressions`);
  const pages = m.pages ? `<table style="margin-top:6px"><tr><th>Our URL</th><th>Share of impressions</th><th>Position</th></tr>${m.pages.map(p => `<tr><td class="mono">${esc(p.page)}</td><td>${Math.round(p.share * 100)}%</td><td>${p.position}</td></tr>`).join('')}</table>` : '';
  const kws = m.keywords ? `<div class="small mute" style="margin-top:6px">Keywords: ${m.keywords.map(k => `${esc(k.keyword)} (${k.volume.toLocaleString()}, KD ${k.kd})`).join(' · ')}</div>` : '';
  return `<tr class="detail"><td colspan="6"><b>What to do:</b> ${esc(t.action)}<div class="small" style="margin-top:4px">${esc(facts.join(' · '))}</div>${pages}${kws}
   <div class="comp"><div><span class="small mute">Demand (0.50)</span><b>${c.demand.toFixed(2)}</b><span class="small mute">~${t.est_monthly_clicks} extra clicks/month</span></div><div><span class="small mute">Value (0.25)</span><b>${c.value.toFixed(2)}</b><span class="small mute">${esc(t.intent)} intent × relevance</span></div><div><span class="small mute">Ease (0.25)</span><b>${c.ease.toFixed(2)}</b><span class="small mute">${t.type === 'new_post' || t.type === 'landing_page' ? '1 − KD/100' : t.type === 'refresh' ? 'from current position' : 'fixed for a cannibalization fix'}</span></div></div>
   <code>${esc(t.formula)}</code></td></tr>`;
}
async function renderTopics(animate) {
  const rows = D.topics.topics.filter(t => filter === 'all' || t.type === filter);
  const head = '<tr><th>#</th><th>Action</th><th>Keyword</th><th>Intent</th><th>Est. clicks/mo</th><th>Score</th></tr>';
  const row = t => `<tr class="click ${open === t.id ? 'sel' : ''}" data-t="${t.id}"><td class="mono">${t.id}</td><td><i class="tag ${TYPE[t.type][1]}">${TYPE[t.type][0]}</i></td><td><b>${esc(t.keyword)}</b>${t.page ? `<div class="small mute mono">${esc(t.page)}</div>` : ''}</td><td class="small">${esc(t.intent)}</td><td>${t.est_monthly_clicks}</td><td><span class="bar" style="width:${t.score * 0.6}px"></span><b>${t.score}</b></td></tr>${open === t.id ? topicDetail(t) : ''}`;
  if (!animate) { $('#topics').innerHTML = head + rows.map(row).join(''); return; }
  $('#topics').innerHTML = head;
  for (const t of rows) { $('#topics').insertAdjacentHTML('beforeend', row(t)); await sleep(70); }
}
$('#formula').innerHTML = `Score = 100 × (0.50 × demand + 0.25 × value + 0.25 × ease). Demand is estimated monthly clicks on a log scale (refresh: impressions × CTR gap to position 3; new post: volume × CTR at a realistic position for its difficulty). Skipped: ${D.topics.skipped.map(s => `${esc(s.keyword)} (${esc(s.reason)})`).join(', ')}.`;

/* ---------- 2. brief ---------- */
function renderBrief() {
  const b = D.brief;
  $('#brief-sub').innerHTML = `${esc(b.topic_id)} · primary keyword <b>${esc(b.primary_keyword)}</b> · ${esc(b.intent)} · target ${b.word_count_target.join('–')} words · SERP: ${esc(b.serp_features.join(', ') || 'n/a')}`;
  $('#brief-outline').innerHTML = `<h3 style="margin-top:0">H1: ${esc(b.h1)}</h3><div class="small mute">Title tag (${b.title_tag.length}/60): ${esc(b.title_tag)}<br>Meta (${b.meta_description.length}/155): ${esc(b.meta_description)}<br>URL: /blog/${esc(b.slug)}</div>
    <ol>${b.outline.map(o => `<li><b>H2 ${esc(o.h2)}</b>${o.h3.length ? `<ul class="small">${o.h3.map(x => `<li>H3 ${esc(x)}</li>`).join('')}</ul>` : ''}<div class="small mute">facts: ${o.facts.join(', ')}</div></li>`).join('')}</ol>
    <h3>FAQ block</h3><ul class="small">${b.faqs.map(f => `<li>${esc(f)}</li>`).join('')}</ul>`;
  $('#brief-side').innerHTML = `<h3 style="margin-top:0">Secondary keywords</h3><p class="small">${esc(b.secondary_keywords.join(' · '))}</p>
    <h3>Entities to cover</h3><p class="small">${b.entities.map(e => `<i class="tag">${esc(e)}</i>`).join(' ')}</p>
    <h3>Internal links</h3><ul class="small">${b.internal_links.map(l => `<li><span class="mono">${esc(l.url)}</span> with anchor “${esc(l.anchor)}”</li>`).join('')}</ul>
    <h3>Images (own photo library)</h3><ul class="small">${b.images.map(i => `<li><span class="mono">${esc(i.file)}</span><br>alt: ${esc(i.alt)}</li>`).join('')}</ul>
    <h3>Facts the draft may use</h3><ul class="small">${b.facts.map(f => `<li><b>${f.id}</b> ${esc(f.claim)} <span class="mute">(${esc(f.source)})</span></li>`).join('')}</ul>
    <h3>Notes</h3><ul class="small">${b.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul>`;
}

/* ---------- 3. draft with flags ---------- */
function mdToHtml(md) {
  md = md.replace(/^---\n[\s\S]*?\n---\n/, '');
  const out = [];
  for (const block of md.split(/\n\s*\n/)) {
    const b = block.trim(); if (!b) continue;
    const img = b.match(/^!\[([^\]]*)\]\(([^)]+)\)$/);
    if (img) { out.push(`<div class="img">Image: ${esc(img[2])}<br>alt: ${esc(img[1])}</div>`); continue; }
    const inline = s => esc(s).replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="#" title="$2">$1</a>');
    if (b.startsWith('### ')) out.push(`<h3>${inline(b.slice(4))}</h3>`);
    else if (b.startsWith('## ')) out.push(`<h2>${inline(b.slice(3))}</h2>`);
    else if (b.startsWith('# ')) out.push(`<h1>${inline(b.slice(2))}</h1>`);
    else out.push(`<p>${inline(b.replace(/\n/g, ' '))}</p>`);
  }
  return out.join('');
}
function renderDraft() {
  const src = which === 'agent' ? D.draft : D.guest;
  let html = mdToHtml(src.markdown);
  const order = { unverified_claim: 0, banned_phrase: 1, ai_tell: 2, passive: 3 };
  const seen = new Set();
  const flags = src.check.flags.filter(f => f.sentence !== null).sort((a, b) => order[a.type] - order[b.type]);
  for (const f of flags) {
    if (seen.has(f.sentence)) continue;
    const t = esc(f.text);
    if (html.includes(t)) { html = html.replace(t, `<mark class="${f.type}" title="${esc(f.type + ': ' + f.match)}">${t}</mark>`); seen.add(f.sentence); }
  }
  $('#doc').innerHTML = html;
  const s = src.check.stats, c = src.check.counts;
  $('#draft-stats').innerHTML = `<p class="small" style="margin-top:0">${s.words} words · ${s.avg_sentence_words} words per sentence (samples: ${D.style.avg_sentence_words}) · passive ${s.passive_pct}% (samples: ${D.style.passive_pct}%) · reading ease ${s.flesch_reading_ease}</p>
    <p>${Object.entries(c).map(([k, v]) => `<i class="tag ${['unverified_claim', 'banned_phrase', 'ai_tell'].includes(k) ? 't-bad' : 't-blue'}">${esc(k.replace('_', ' '))}: ${v}</i>`).join(' ') || '<i class="tag t-ok">no flags</i>'}</p>
    <p>${src.check.blocking ? `<i class="tag t-bad">${src.check.blocking} blocking: cannot be queued</i>` : '<i class="tag t-ok">no blocking flags: queued for approval</i>'}</p>`;
  $('#flags').innerHTML = src.check.flags.map(f => `<li><i class="tag ${['unverified_claim', 'banned_phrase', 'ai_tell'].includes(f.type) ? 't-bad' : 't-blue'}">${esc(f.type.replace('_', ' '))}</i> <b>${esc(f.match)}</b>${f.text ? `<div class="small mute">“${esc(f.text.slice(0, 120))}${f.text.length > 120 ? '…' : ''}”</div>` : ''}<div class="small">${esc(f.suggestion)}</div></li>`).join('');
  $('#btn-agent').classList.toggle('on', which === 'agent'); $('#btn-guest').classList.toggle('on', which === 'guest');
}

/* ---------- 4-6 ---------- */
function renderCarousel() {
  $('#slides').innerHTML = D.carousel.slides.map((s, i) => `<img src="${esc(s)}" alt="Slide ${i + 1} of ${D.carousel.slides.length}" loading="lazy" width="220" height="275">`).join('');
  $('#caption').textContent = D.carousel.caption.text;
}
function renderOutreach() {
  const P = D.prospects;
  $('#prospects').innerHTML = `<table><tr><th>Site</th><th>DR</th><th>Score</th></tr>${P.accepted.map(p => `<tr><td><b>${esc(p.domain)}</b><div class="small mute">${esc(p.topic)} · links to ${p.links_to_competitors} competitor(s)</div><div class="small mono mute">${esc(p.formula)}</div></td><td>${p.dr}</td><td><b>${p.score}</b></td></tr>`).join('')}</table>
   <details style="margin-top:8px"><summary>${P.excluded.length} excluded</summary><ul class="small">${P.excluded.map(p => `<li><b>${esc(p.domain)}</b>: ${esc(p.excluded.join('; '))}</li>`).join('')}</ul></details>`;
  $('#emails').innerHTML = P.emails.map(e => `<details><summary>${esc(e.subject)}</summary><pre>${esc(e.body)}</pre><p class="small mute">${esc(e.rules)}</p></details>`).join('');
}
function renderHaro() {
  $('#haro').innerHTML = D.haro.map(r => `<div style="border-bottom:1px solid var(--line);padding:8px 0"><div class="row"><b>${esc(r.outlet)}</b>${r.status === 'draft' ? `<i class="tag t-ok">reply drafted · ${esc(r.area)}</i>` : `<i class="tag">skipped</i>`}</div>
   <div class="small">${esc(r.query)}</div><div class="small mute">Deadline ${esc(r.deadline.slice(0, 16).replace('T', ' '))} UTC · ${r.hours_left > 0 ? r.hours_left + ' h left' : 'passed'}${r.reason ? ' · ' + esc(r.reason) : ''}</div>
   ${r.reply ? `<details><summary>Draft reply (${r.reply.words} words)</summary><pre>${esc(r.reply.body)}</pre></details>` : ''}</div>`).join('');
}

/* ---------- 7. queue + export ---------- */
function renderQueue() {
  $('#queue').innerHTML = '<tr><th>#</th><th>Item</th><th>Status</th><th>History</th><th>Your decision</th></tr>' + queue.map(q => `<tr><td>${q.id}</td><td><b>${esc(q.title)}</b><div class="small mute">${esc(q.kind)}</div></td><td><i class="tag ${ST[q.status]}">${esc(q.status.replace('_', ' '))}</i></td>
    <td><ol class="hist">${q.history.map(h => `<li>${esc(h.from_status || 'new')} → ${esc(h.to_status)} by ${esc(h.by)}${h.note ? `: “${esc(h.note)}”` : ''}</li>`).join('')}</ol></td>
    <td><div class="qact">${MOVES[q.status].map(m => `<button type="button" data-id="${q.id}" data-to="${m}">${m === 'approved' ? 'approve' : m === 'rejected' ? 'reject' : m === 'pending' ? 'resubmit' : 'request changes'}</button>`).join('')}${q.kind === 'post' ? `<button type="button" class="pri" data-export="${q.id}">Export to SvelteKit</button>` : ''}</div></td></tr>`).join('');
}
function move(id, to) {
  const q = queue.find(x => x.id === id); if (!q || !MOVES[q.status].includes(to)) return;
  q.history.push({ from_status: q.status, to_status: to, by: 'you', note: to === 'changes_requested' ? 'Please tighten the intro.' : '' }); q.status = to; renderQueue();
}
function doExport(id) {
  const q = queue.find(x => x.id === id);
  if (!q || q.status !== 'approved') {
    $('#export').innerHTML = `<div class="note"><i class="tag t-bad">refused</i> ${esc(D.export.refused_before_approval.replace("'pending'", `'${q ? q.status : '?'}'`))}</div>`; return;
  }
  exported = true;
  $('#export').innerHTML = `<div class="note"><i class="tag t-ok">exported</i> <span class="mono">${esc(D.export.path.replace(/^out\/sveltekit\//, ''))}</span></div><pre style="margin-top:8px;max-height:360px;overflow:auto">${esc(D.export.content)}</pre>`;
}

function reset() {
  filter = 'all'; open = null; shown = false; which = 'agent'; exported = false; document.body.dataset.topics = 'no';
  queue = D.queue.map(q => ({ id: q.id, kind: q.kind, title: q.title, status: q.history[0].to_status, history: [q.history[0]] }));
  renderFilters(); $('#topics').innerHTML = '<tr><td class="empty">Press "Find opportunities".</td></tr>';
  renderBrief(); renderDraft(); renderCarousel(); renderOutreach(); renderHaro(); renderQueue(); $('#export').innerHTML = '';
}

$('#btn-find').addEventListener('click', async () => { const b = $('#btn-find'); b.disabled = true; await renderTopics(true); shown = true; document.body.dataset.topics = 'yes'; b.disabled = false; });
$('#filters').addEventListener('click', e => { const b = e.target.closest('[data-f]'); if (!b) return; filter = b.dataset.f; renderFilters(); renderTopics(false); });
$('#topics').addEventListener('click', e => { const r = e.target.closest('[data-t]'); if (!r) return; open = open === r.dataset.t ? null : r.dataset.t; renderTopics(false); });
$('#btn-agent').addEventListener('click', () => { which = 'agent'; renderDraft(); });
$('#btn-guest').addEventListener('click', () => { which = 'guest'; renderDraft(); });
$('#queue').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.export) doExport(+b.dataset.export); else move(+b.dataset.id, b.dataset.to); });
reset();

window.APP = {
  reset,
  openTopic: type => { if (!shown) { renderTopics(false); shown = true; document.body.dataset.topics = 'yes'; } open = D.topics.topics.find(t => t.type === type).id; renderTopics(false); },
  showDraft: w => { which = w; renderDraft(); },
  approvePost: () => { const p = queue.find(q => q.kind === 'post'); if (p && p.status === 'pending') move(p.id, 'approved'); },
  exportPost: () => { const p = queue.find(q => q.kind === 'post'); if (p) doExport(p.id); },
};
})();

# SEO Content Agent

A Claude Code agent that runs most of a site's SEO with a person approving every output: it ranks topics from Google Search Console and Ahrefs, builds briefs, drafts posts in the brand's writing style, flags AI-sounding text and unsourced claims, turns posts into Instagram carousels, finds backlink prospects and drafts outreach, matches journalist (HARO-style) requests and drafts replies, and exports approved posts to a SvelteKit site.

**Live demo:** https://deeloc206.github.io/seo-content-agent/ (after publishing; locally open index.html)

> Demo project with sample data (a fictional pre-owned watch marketplace, "Second Tick", with fictional competitors, sites, journalists and sales figures). The Python tools run offline on exported CSV/JSON files. The draft shown was produced by a template writer (`tools/draft.py::StubWriter`) from the brief, not by Claude; in real use Claude Code writes the draft itself following `.claude/commands/draft-post.md`, or `ClaudeWriter` calls the API (request shape included, not run here: no API key). Search Console and Ahrefs are read from exports, not their APIs. Nothing is sent, posted or published anywhere. The **Try it with your own data** panel calls Claude through the shared demo gateway when a gateway URL is set (see Live mode); without one it runs the code checks and a template brief.

## The problem
SEO for a content-led marketplace is a lot of repetitive analysis (which queries to chase, which pages compete with each other), writing that has to sound like the brand and be factually right, and outreach that is easy to get wrong (paid links, networks, spammy emails). Generic AI tools speed up the writing and make the rest worse: bulk posts, invented figures, copy that reads like a machine.

## What it does
- **Finds topics** from GSC and Ahrefs exports and ranks them with a formula you can read:
  - fixes keyword **cannibalization** first (one query split across two of our URLs, each with at least 15% of impressions in the top 30), naming the primary page
  - **striking distance**: queries where a page ranks 8-20 with at least 500 impressions; recommends refreshing that page, not writing a new one
  - **content gaps** competitors rank for and we don't, grouped by Ahrefs parent topic so one post covers a keyword family
  - checks whether an existing post already covers a topic (same subject and same format) before proposing a new one; a "review" query ranking on a "vs" page becomes a new post
  - **intent** classification; transactional queries ("used rolex for sale") go to a category page, navigational and blocked topics (replicas) are dropped
  - `score = 100 x (0.50 x demand + 0.25 x value + 0.25 x ease)`, demand = estimated monthly clicks on a log scale (CTR curve by position), value = intent weight x relevance, ease = 1 - KD/100 or based on current position
- **Builds a brief**: H1, title tag and meta (length-checked), H2/H3 outline from real search questions, FAQ block, entities to cover, internal links with anchors, cannibalization risks, images from the brand's own photo library with alt text, and the facts the draft may use
- **Profiles the writers' samples** (sentence length and spread, contractions, "you"/"we" rate, passive share, reading ease, British vs American spelling) and turns them into style rules
- **Checks drafts**: AI-tell phrases, voice-guide banned phrases (no investment promises), passive voice, style drift against the samples, uniform sentence length, and **unverified claims** (any sentence with a number, year, price, reference number or superlative that no entry in `data/facts.json` supports). Unverified claims and banned phrases block a post from the queue
- **Makes an Instagram carousel**: 1080x1350 PNG slides (Pillow) from the post's sections, caption with a numbered hook, call to action and at most 5 relevant hashtags
- **Finds backlink prospects**: relevance + DR + links to competitors; excludes sites that already link to us, sell links, belong to networks, have 100+ outbound links per page, or have traffic far too low for their DR (PBN pattern). Drafts a short outreach email offering a useful page; no payment, swaps or anchor requests
- **Matches journalist requests** to the brand's real expertise; skips requests past their deadline, too close to it for approval (under 6 hours), or asking for credentials the brand doesn't have; drafts replies quoting only sourced facts
- **Approval queue** (SQLite) with status history; the agent cannot approve or reject its own work (code check plus a deny rule in `.claude/settings.json`)
- **SvelteKit export** of approved posts only: `src/routes/blog/<slug>/+page.md` with frontmatter (title, description, dates, tags, image, canonical, FAQ). Re-checks the draft at export and refuses if a blocking flag appeared after approval

## How it works
```mermaid
flowchart LR
  G[GSC export] --> T[find-topics<br>cannibalization, striking distance,<br>content gaps, intent, score]
  A[Ahrefs exports] --> T
  T --> B[brief<br>outline, links, images, facts]
  S[Writer samples] --> P[style profile]
  B --> D[draft<br>Claude Code / API / stub]
  P --> D
  D --> C{check<br>AI tells, claims, voice}
  C -->|blocking flags| D
  C -->|clean| Q[(Approval queue)]
  D --> K[carousel PNGs + caption] --> Q
  R[Prospects + referring domains] --> O[outreach drafts] --> Q
  H[Journalist requests] --> J[reply drafts] --> Q
  Q -->|person approves| E[SvelteKit export<br>+page.md -> pull request]
```

## Live mode
The page starts with a **Try it with your own data** panel in two parts.

**A · Content brief from Search Console.** The visitor uploads a Search Console Performance export (`Queries.csv`, or a query + page export; any column order, comma, semicolon or tab separated, CTR as `0.032` or `3.2%`) or presses **Fill with an example**. Code in the browser (`live-engine.js`, ported from `tools/topics.py`) aggregates it and builds the opportunity table: cannibalization (2+ of the site's URLs each with >= 15% of a query's impressions in the top 30; primary page = URL slug closest to the query, then best position) and striking distance (average position 8-20 with at least the chosen impressions), each with the same transparent score `100 x (0.50 x demand + 0.25 x value + 0.25 x ease)`. The visitor picks one row; only that query, its metrics, up to 10 related queries from the export and the brand/niche text are sent to Claude (gateway task `seo-brief`), which returns `{working_title, search_intent, angle, outline [{h2, h3s, notes}], faqs, entities, internal_link_ideas, what_not_to_do}`. The export itself never leaves the browser.

**B · Review a draft.** The visitor pastes a draft (up to 8,000 characters). Code runs the AI-tell and banned-phrase lists, passive voice, sentence length and the unsourced-claim flagger from `tools/check.py` / `tools/style.py`; Claude (gateway task `seo-draft-review`) adds 3-6 top issues, each quoting the draft exactly, plus tone notes and missing sections. Code locates every quote in the draft; a quote it can't find is shown as not found instead of being highlighted. The draft is rendered with highlights labelled by source (code or Claude).

Claude is reached through the shared `demo-ai-gateway` Cloudflare Worker (`live.js` + `live-config.js`); the API key lives only in the gateway as a secret. When `live-config.js` has no gateway URL, or a call fails, the page says so and shows a template brief built by code from the same export, and the code checks without Claude's notes. Differences from the Python tool, on purpose: without the site's post list the panel can't detect a format mismatch ("review" query on a "vs" page), so such queries stay "striking distance"; demand is normalised over the GSC opportunities only, so scores differ from the full table (the click estimates are identical); a claim counts as sourced when its sentence links or names a source ("according to", "source:", a footnote) instead of matching `data/facts.json`. The live path was tested with stubbed gateway answers, not against the real API.

## Stack
Claude Code (CLAUDE.md, slash commands, permission rules) · Python 3 tools · Pillow · SQLite · SvelteKit (mdsvex-style markdown routes) · Claude API (`claude-opus-5-6`) for unattended runs

## Repository
| Path | What |
|---|---|
| `CLAUDE.md` | Agent instructions: hard rules, approval rules, voice guide, SEO rules |
| `.claude/commands/*.md` | Slash commands `/find-topics`, `/draft-post`, `/carousel`, `/outreach`, `/haro` |
| `.claude/settings.json` | Example permissions: tools allowed, `queue approve`/`reject`, `git push`, `curl` and writes to `data/` denied |
| `tools/topics.py` | Topic finder and scoring |
| `tools/brief.py` | Brief / outline builder |
| `tools/style.py`, `tools/check.py` | Style profiler; draft checker |
| `tools/draft.py` | Template writer and Claude adapter (prompt + JSON schema) |
| `tools/carousel.py` | Slides and caption |
| `tools/backlinks.py`, `tools/haro.py` | Prospect scoring and outreach drafts; journalist request matching |
| `tools/queue.py`, `tools/export.py` | Approval queue; SvelteKit export |
| `tools/cli.py` | Command line used by the slash commands |
| `run_demo.py` | Offline end-to-end run that writes `out/` and `site/data.js` |
| `data/` | Sample GSC and Ahrefs exports, prospects, journalist requests, writer samples, existing posts, facts, photo library, a guest draft |
| `out/` | Last demo run: topics, brief, draft + check, carousel PNGs, outreach, replies, queue, SvelteKit export |
| `index.html`, `app.js`, `site/data.js`, `guide.js`, `guide.css` | Live demo page with the guided walkthrough |
| `live-panel.js`, `live-engine.js`, `live-samples.js` | "Try it with your own data" panel; browser port of the GSC scoring and draft checks; sample CSV and draft |
| `live.js`, `live-config.js` | Shared gateway client (copied from `demo-ai-gateway/client`); set the gateway URL in `live-config.js` |
| `tests/` | pytest suite; `tests/live.test.mjs` for the live panel (node) |
| `tools/fonts/` | DejaVu fonts for the slides (DejaVu licence in `DEJAVU-LICENSE.txt`) |

## Run it locally
```bash
pip install -r requirements.txt     # Pillow and pytest (often already installed)
python3 run_demo.py                 # writes out/ and site/data.js
python3 -m pytest -q
node --test tests/live.test.mjs
python3 -m http.server              # then open http://localhost:8000
```
Step by step, as the slash commands do it:
```bash
python3 -m tools.cli find-topics
python3 -m tools.cli draft T02
python3 -m tools.cli check out/drafts/how-to-buy-a-used-rolex.md
python3 -m tools.cli check data/incoming/guest-draft-submariner-price.md
python3 -m tools.cli queue-post how-to-buy-a-used-rolex
python3 -m tools.cli carousel how-to-buy-a-used-rolex
python3 -m tools.cli outreach --top 3
python3 -m tools.cli haro
python3 -m tools.cli queue list
python3 -m tools.cli queue approve 1 --by "Your name"     # a person runs this, not the agent
python3 -m tools.cli export 1
```
In Claude Code, open the folder and use `/find-topics`, then `/draft-post T02`, and so on.

## Results on the sample data
| Step | Result |
|---|---|
| Topics | 18 actions: 1 cannibalization fix, 8 page refreshes, 8 new posts, 1 category page; 1 blocked (replicas) |
| Top action | Fix "rolex submariner price", split between the Submariner guide and the investment post (score 92) |
| Top new post | "buying used rolex" group: 4 keywords, 6,500 searches/month, KD 9, ~715 clicks/month estimated (score 90) |
| Agent's draft | 657 words, 0 blocking flags, 4 passive sentences, below the brief's 1,400-1,900 word target (the template writer is short; see limits) |
| Guest draft | 6 blocking flags: "300% since 2015", "one million watches", "most desirable", "guaranteed to appreciate"; 18 AI-tell phrases |
| Carousel | 7 slides, 5 hashtags |
| Prospects | 5 accepted, 5 excluded (already linking, paid posts, link network, 140 outbound links, off-topic); 3 emails drafted |
| Journalist requests | 2 replies drafted; 4 skipped (deadline passed, 2 h left, needs an FCA adviser, needs a jeweller) |
| Export | Refused while pending; written after approval; agent self-approval refused |

**Limits.** The template writer only knows the sections of this sample brief; real drafts come from Claude. The CTR curve and the score weights are reasonable defaults, not fitted to this site; tune them on the client's own GSC data. Unverified-claim detection is pattern based (numbers, references, superlatives): it catches invented figures, not every wrong statement, so the editor still reads every post. The permission file is an example: for a hard guarantee, keep approvals in a system the agent has no credentials for (pull request review, Notion, Airtable).

## Tests
```bash
python3 -m pytest -q
node --test tests/live.test.mjs
```
Covers: striking-distance selection (position and impression thresholds); cannibalization detection and the share threshold; score order, formula consistency and action types (fix first, category page for transactional, new post on format mismatch, no false "covered"); intent and coverage rules; AI-tell and banned-phrase detection; unverified claims flagged while sourced figures pass; the agent's draft follows the brief (headings, links, images, title/meta lengths) with no blocking flags; Claude request built without network; carousel slide sizes and hashtag cap; style profile; prospects exclude already-linking, paid and PBN sites and outreach never offers payment; journalist deadline, requirement and relevance filters; no export without approval, no agent self-approval, re-check at export.

Live panel (`node --test tests/live.test.mjs`, DOM shim, `fetch` stubbed): the JS port gives the Python tool's click estimates on the sample export, cannibalization first, navigational and low-impression queries skipped; CSV parsing with any column order, "3.2%" CTR, quoted thousands and semicolon/decimal-comma exports; offline fallback notice, template brief and code-only review with highlights; with canned Claude answers only the chosen opportunity is sent, the brief and quoted notes render with model and cost, a quote not in the draft is reported, not highlighted; an error answer shows its message and falls back; sourced figures pass, unsourced ones are flagged.

Current result: **13 passed** (pytest) and **6 passed** (node).

## Deploy
1. Data: connect the Search Console API (service account with read access) and the Ahrefs API, or schedule weekly exports into `data/`. Keep `data/facts.json` as the team's source of truth for figures and claims.
2. Voice: replace `data/style_samples/` with 3-10 pieces by the writers you want to sound like; review `CLAUDE.md` with the content lead.
3. Agent: open the repo in Claude Code with `.claude/settings.json` adjusted to your environment. For unattended runs (e.g. a weekly topic report), call the API with `LLM_PROVIDER=claude`, `ANTHROPIC_API_KEY`, optional `CLAUDE_MODEL`.
4. Approval: keep the SQLite queue for a small team, or swap `tools/queue.py` for Notion/Airtable/GitHub pull requests.
5. Site: point `export` at the SvelteKit repository (`SVELTEKIT_ROOT`), use mdsvex for `+page.md` routes, and open each export as a pull request.
6. Instagram, outreach and journalist replies stay manual sends after approval.

## License
MIT

---
description: Brief, draft, check and queue one blog post. Argument: topic id from /find-topics
argument-hint: <topic id, e.g. T02>
---
Topic: $ARGUMENTS

1. Run `python3 -m tools.cli style` if `out/style_profile.json` is missing.
2. Run `python3 -m tools.cli draft $ARGUMENTS`. It writes the brief to `out/briefs/<slug>.json` and a first draft to `out/drafts/<slug>.md`.
3. Read the brief. Rewrite the draft yourself so it reads like the writer samples in `data/style_samples/` and follows the voice guide in CLAUDE.md:
   - keep the outline, headings, internal links (anchors as given) and images (alt text as given)
   - every number, price, date or claim must come from the brief's `facts`; otherwise write `[NEEDS SOURCE: ...]`
   - reach the brief's word count target with useful detail, not filler
4. Run `python3 -m tools.cli check out/drafts/<slug>.md`. Fix every `unverified_claim`, `banned_phrase` and `ai_tell`; reduce `passive`.
   Repeat until there are no blocking flags.
5. Run `python3 -m tools.cli queue-post <slug>`.
6. Report: queue id, word count, remaining non-blocking flags, any `[NEEDS SOURCE]` left for the editor.
Never run `queue approve` and never run `export` for an item that is not approved.

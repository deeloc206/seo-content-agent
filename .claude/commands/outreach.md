---
description: Score backlink prospects and draft outreach emails for approval
---
1. Run `python3 -m tools.cli outreach --top 3`.
2. Show the accepted prospects with score and formula, and the excluded ones with the reason (already linking, paid links, PBN signals, off-topic).
3. Open each draft in `out/outreach/`. Personalise the first line from the prospect's page title only; do not invent facts about the site.
4. Rules: no payment, no link exchange, no anchor-text requests, one follow-up at most. If a prospect asks for money, drop it.
5. Report queue ids. Sending is done by a person after approval.

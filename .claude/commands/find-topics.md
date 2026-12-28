---
description: Rank SEO opportunities from Search Console and Ahrefs exports
---
1. Run `python3 -m tools.cli find-topics`. It reads `data/gsc_queries.csv`, `data/ahrefs_keywords.csv` and `data/ahrefs_content_gap.csv`
   and writes `out/topics.json`.
2. Report the top five as a table: id, action type, keyword, estimated monthly clicks, score and its formula.
3. For each, one sentence on why, in plain words (e.g. "we rank 11th for this with 9,800 impressions; two of our pages compete for it").
4. Call out anything that should not become a post: cannibalization to fix first, transactional queries for category pages, blocked topics.
5. Ask which topic to draft. Do not start drafting on your own.

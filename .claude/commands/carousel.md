---
description: Turn a drafted post into an Instagram carousel (1080x1350) and caption
argument-hint: <post slug>
---
1. Run `python3 -m tools.cli carousel $ARGUMENTS`. Slides go to `out/carousel/<slug>/`, the caption to `caption.txt`, and the set is queued.
2. Look at each slide image. If a heading wraps badly or a point says more than one idea, shorten the H2 or first sentence in the draft and run it again.
3. Check the caption: hook line first, numbered points, one call to action, at most 5 hashtags, no banned phrases.
4. Report the queue id. Posting to Instagram is done by a person after approval.

---
description: Match journalist requests to our expertise and draft replies for approval
---
1. Run `python3 -m tools.cli haro`. It skips requests whose deadline has passed or is less than 6 hours away, requests whose
   requirements we don't meet (e.g. regulated financial advisers), and requests outside our expertise.
2. For each drafted reply in `out/haro/`, check the points are from `data/facts.json` and answer the journalist's actual question.
   Keep it under 250 words. The quote is from the spokesperson in `data/brand.json`; never invent credentials.
3. Report: request, outlet, deadline in UK time, queue id. Replies are sent by a person after approval.

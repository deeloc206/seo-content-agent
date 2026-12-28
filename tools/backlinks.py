"""Backlink prospects: relevant sites that link to competitors but not to us, scored, with link-scheme patterns excluded.

Excluded outright (never contacted):
- already links to us (Ahrefs referring domains)
- paid or scheme signals: sponsored-post or guest-post price lists, "network of N sites", or a page with > 100 outbound links
- traffic far too low for the domain rating (< 50 visits per DR point): a common sign of a private blog network
- off-topic sites (casino, crypto gadgets, ...): a link there is no use to readers and looks manipulative

score = 100 * (0.45 * relevance + 0.30 * DR / 100 + 0.25 * min(links to competitors, 3) / 3)
"""
import re

from .common import key_tokens, load_csv, load_json

RELEVANCE = {"watch news": 1.0, "watch forum": 1.0, "vintage watches": 1.0, "watch reviews": 1.0, "menswear": 0.7, "lifestyle": 0.6}
SCHEME = re.compile(r"sponsored|guest post price|price list|paid post|network of \d+|link insertion|\$\d+", re.I)


def assess(p, linking):
    reasons = []
    dr, traffic = int(p["dr"]), int(p["monthly_traffic"])
    if p["domain"] in linking:
        reasons.append("already links to us")
    if SCHEME.search(p.get("notes", "")):
        reasons.append(f"sells links or part of a network ({p['notes']})")
    if int(p["outbound_links_per_page"]) > 100:
        reasons.append(f"{p['outbound_links_per_page']} outbound links per page")
    if traffic < 50 * dr:
        reasons.append(f"traffic {traffic:,} is low for DR {dr} (possible PBN)")
    rel = RELEVANCE.get(p["topic"], 0.1)
    if rel < 0.5:
        reasons.append(f"off-topic ({p['topic']})")
    score = round(100 * (0.45 * rel + 0.30 * dr / 100 + 0.25 * min(int(p["links_to_competitors"]), 3) / 3))
    return {**p, "relevance": rel, "score": score, "excluded": reasons,
            "formula": f"100 x (0.45 x {rel} + 0.30 x {dr}/100 + 0.25 x {min(int(p['links_to_competitors']), 3)}/3) = {score}"}


def prospects(data=None):
    linking = {r["domain"] for r in load_csv("ahrefs_referring_domains.csv", data)}
    rows = [assess(p, linking) for p in load_csv("backlink_prospects.csv", data)]
    ok = sorted([r for r in rows if not r["excluded"]], key=lambda r: -r["score"])
    return {"accepted": ok, "excluded": [r for r in rows if r["excluded"]]}


def outreach_email(p, brand):
    words = key_tokens(p["page_title"] + " " + p["topic"])
    asset = max(brand["assets_for_outreach"], key=lambda a: sum(1 for f in a["fits"] for w in words if w.startswith(f)))
    s = brand["outreach_sender"]
    role = p["contact_role"]
    body = (f"Hi {role.lower() if 'team' in role.lower() else role.lower() + ' team'},\n\n"
            f"I read \"{p['page_title']}\" on {p['domain']}. It's one of the few pages that explains this properly for buyers.\n\n"
            f"We've just published {asset['title']}: {asset['url']}\n"
            f"It's written by our workshop team and based on what we see when we inspect watches. "
            f"If you think it would help your readers, it might be a useful addition to that page. If not, no problem at all.\n\n"
            f"Thanks for your time,\n{s['name']}\n{s['title']}, {brand['name']}\n{s['email']}")
    return {"to_domain": p["domain"], "to": f"{p['contact_role']} at {p['domain']} (find the address on their contact page)",
            "subject": f"A resource for your page \"{p['page_title'][:60]}\"", "body": body, "asset": asset["url"],
            "rules": "No payment, no link exchange, no request for specific anchor text. One follow-up at most."}

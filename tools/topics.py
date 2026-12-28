"""Topic finder: Search Console + Ahrefs exports -> ranked list of SEO actions.

Four kinds of action come out:
- fix_cannibalization: one query split between two of our URLs (each >= 15% of its impressions, both in the top 30)
- refresh: a page already ranks 8-20 for a query with real impressions (striking distance); update that page
- new_post: a keyword group competitors rank for and we don't (Ahrefs content gap), grouped by Ahrefs parent topic
- landing_page: transactional demand ("for sale") that belongs on a category page, not in the blog

Score (0-100) = 100 * (0.50 * demand + 0.25 * value + 0.25 * ease)
  demand = log10(1 + est. monthly clicks) / log10(1 + the largest est. monthly clicks in this run)
           new_post: group volume x expected CTR at a realistic position for its difficulty
           refresh / fix: monthly impressions x (expected CTR at position 3 - current CTR)
  value  = intent weight (commercial 1.0, transactional 0.9, informational 0.7) x relevance (1.0 if it names our core terms, else 0.4)
  ease   = new_post: 1 - KD/100;  refresh: 0.5 + 0.5 * (20 - position) / 12;  fix_cannibalization: 0.8
Blocked terms (e.g. replicas) and navigational queries never become topics.
"""
import math
import re

from .common import jaccard, key_tokens, load_csv, load_json, load_posts

# Approximate organic CTR by position (desktop+mobile blend). Used for estimates only.
CTR = {1: 0.28, 2: 0.157, 3: 0.11, 4: 0.08, 5: 0.062, 6: 0.048, 7: 0.038, 8: 0.031, 9: 0.026, 10: 0.022}
INTENT_WEIGHT = {"commercial": 1.0, "transactional": 0.9, "informational": 0.7, "navigational": 0.0}
PERIOD_MONTHS = 3  # the GSC export covers 90 days

STRIKING_MIN, STRIKING_MAX, MIN_IMPRESSIONS = 8.0, 20.0, 500
CANNIBAL_SHARE, CANNIBAL_MAX_POS = 0.15, 30


def expected_ctr(pos):
    if pos <= 1:
        return CTR[1]
    if pos <= 10:
        lo = int(pos)
        hi = min(lo + 1, 10)
        return CTR[lo] + (CTR[hi] - CTR[lo]) * (pos - lo)
    return max(0.004, 0.022 - (pos - 10) * 0.0016)


def intent(keyword, brand):
    k = keyword.lower()
    if any(t in k for t in brand["navigational_terms"]):
        return "navigational"
    if re.match(r"^(how|what|why|when|is|are|should|do|does|can)\b", k):
        return "informational"
    if re.search(r"\bfor sale\b|\bcheap\b|\bdeals?\b|\bshop\b|\bbuy now\b|\bnear me\b", k):
        return "transactional"
    if re.search(r"\bbest\b|\bvs\b|\bversus\b|\breview\b|\bprice\b|\bworth\b|\bcompare|\balternative|\btop\b|\bcost\b", k):
        return "commercial"
    return "informational"


def blocked(keyword, brand):
    return any(t in keyword.lower() for t in brand["blocked_terms"])


def relevance(keyword, brand):
    k = keyword.lower()
    return 1.0 if any(re.search(r"\b" + re.escape(t) + r"\b", k) for t in brand["core_terms"]) else 0.4


def _format(q):
    """Content format a query asks for. Used to tell a refresh from a new post."""
    if re.search(r"\bvs\b|\bversus\b", q):
        return "comparison"
    if re.search(r"\breview\b", q):
        return "review"
    return None


def aggregate_gsc(rows):
    by_q = {}
    for r in rows:
        q = by_q.setdefault(r["query"], {"query": r["query"], "impressions": 0, "clicks": 0, "pages": []})
        imp, clk, pos = int(r["impressions"]), int(r["clicks"]), float(r["position"])
        q["impressions"] += imp
        q["clicks"] += clk
        q["pages"].append({"page": r["page"], "impressions": imp, "clicks": clk, "position": pos})
    for q in by_q.values():
        q["position"] = round(sum(p["position"] * p["impressions"] for p in q["pages"]) / q["impressions"], 1)
        q["ctr"] = q["clicks"] / q["impressions"]
        for p in q["pages"]:
            p["share"] = round(p["impressions"] / q["impressions"], 3)
        q["pages"].sort(key=lambda p: -p["impressions"])
    return by_q


def find_cannibalization(gsc, posts):
    out = []
    for q in gsc.values():
        competing = [p for p in q["pages"] if p["share"] >= CANNIBAL_SHARE and p["position"] <= CANNIBAL_MAX_POS]
        if len(competing) < 2:
            continue
        # primary = the page whose target keyword is closest to the query, then the better position
        targets = {p["url"]: p.get("target_keyword", "") for p in posts}
        competing.sort(key=lambda p: (-jaccard(key_tokens(q["query"]), key_tokens(targets.get(p["page"], ""))), p["position"]))
        out.append({"query": q["query"], "impressions": q["impressions"], "position": q["position"], "ctr": q["ctr"],
                    "primary": competing[0]["page"], "secondary": [p["page"] for p in competing[1:]], "pages": competing})
    return out


def find_striking(gsc, brand, cannibal_queries):
    out = []
    for q in gsc.values():
        if q["query"] in cannibal_queries or intent(q["query"], brand) == "navigational" or blocked(q["query"], brand):
            continue
        if STRIKING_MIN <= q["position"] <= STRIKING_MAX and q["impressions"] >= MIN_IMPRESSIONS:
            out.append(q)
    return out


def find_gaps(gap_rows, kw_rows, brand, posts):
    kw = {r["keyword"]: r for r in kw_rows}
    groups = {}
    for r in gap_rows:
        ours = r.get(brand["domain"], "").strip()
        comp = [int(r[c]) for c in brand["competitors"] if r.get(c, "").strip()]
        if ours or not comp or min(comp) > 10:
            continue
        info = kw.get(r["keyword"], {})
        parent = info.get("parent_topic") or r["keyword"]
        g = groups.setdefault(parent, {"parent": parent, "keywords": [], "volume": 0, "kd": [], "competitor_best": 99, "serp_features": set()})
        g["keywords"].append({"keyword": r["keyword"], "volume": int(r["volume"]), "kd": int(r["kd"])})
        g["volume"] += int(r["volume"])
        g["kd"].append(int(r["kd"]))
        g["competitor_best"] = min(g["competitor_best"], min(comp))
        g["serp_features"] |= {s.strip() for s in info.get("serp_features", "").split(",") if s.strip()}
    out = []
    for g in groups.values():
        g["keywords"].sort(key=lambda k: -k["volume"])
        g["kd"] = round(max(g["kd"][0:1] + [0]) if len(g["kd"]) == 1 else sum(g["kd"]) / len(g["kd"]))
        g["serp_features"] = sorted(g["serp_features"])
        g["covered_by"] = covered_by(g["parent"], posts)
        out.append(g)
    return out


GENERIC = set("""buying buy guide review price prices cost vs versus best used pre owned how to a is it safe what check when should you
watch watches models explained meaning sizes list good bad investment the of for""".split())


def covered_by(keyword, posts):
    """An existing post covers a keyword when it targets the same specific things (brand, model, subject words)
    in the same format. 'rolex datejust buying guide' is not covered by 'rolex submariner buying guide'."""
    spec = key_tokens(keyword) - GENERIC
    if len(spec) < 2:  # a lone brand word ("rolex") is too broad to say a post covers the topic
        return None
    for p in posts:
        target = p.get("target_keyword", "")
        fk, fp = _format(keyword), _format(target)
        tspec = key_tokens(target) - GENERIC
        same_subject = spec == tspec or (spec <= tspec and len(spec) >= 2 and len(tspec - spec) <= 1)
        if same_subject and not (fk and fp and fk != fp):
            return p["url"]
    return None


def _target_position(kd):
    return 3 if kd < 20 else 5 if kd < 40 else 8


def find_topics(data=None):
    brand = load_json("brand.json", data)
    posts = load_posts(data)
    gsc = aggregate_gsc(load_csv("gsc_queries.csv", data))
    cannibal = find_cannibalization(gsc, posts)
    striking = find_striking(gsc, brand, {c["query"] for c in cannibal})
    gaps = find_gaps(load_csv("ahrefs_content_gap.csv", data), load_csv("ahrefs_keywords.csv", data), brand, posts)
    page_target = {p["url"]: p.get("target_keyword", "") for p in posts}

    topics, skipped = [], []
    for c in cannibal:
        monthly = c["impressions"] / PERIOD_MONTHS
        topics.append({"type": "fix_cannibalization", "keyword": c["query"], "intent": intent(c["query"], brand), "page": c["primary"],
                       "est_monthly_clicks": round(monthly * max(0.0, expected_ctr(3) - c["ctr"])), "ease": 0.8,
                       "metrics": {"impressions_90d": c["impressions"], "position": c["position"], "pages": c["pages"]},
                       "action": f"Make {c['primary']} the one page for \"{c['query']}\". On {', '.join(c['secondary'])}: drop the query from the title and headings, keep one contextual link to the primary page with this anchor. Merge and 301 only if the pages answer the same need."})
    gsc_new = {}
    for q in striking:
        page = q["pages"][0]["page"]
        fq, fp = _format(q["query"]), _format(page_target.get(page, ""))
        if fq and fp and fq != fp:  # page is a different format (e.g. a comparison ranking for a review query): write a new post
            gsc_new[q["query"]] = q
            continue
        monthly = q["impressions"] / PERIOD_MONTHS
        topics.append({"type": "refresh", "keyword": q["query"], "intent": intent(q["query"], brand), "page": page,
                       "est_monthly_clicks": round(monthly * max(0.0, expected_ctr(3) - q["ctr"])),
                       "ease": round(0.5 + 0.5 * max(0.0, min(1.0, (STRIKING_MAX - q["position"]) / 12)), 2),
                       "metrics": {"impressions_90d": q["impressions"], "clicks_90d": q["clicks"], "position": q["position"], "ctr": round(q["ctr"], 4)},
                       "action": f"Update {page}: add a section that answers \"{q['query']}\" directly, use the phrase in an H2 and the title tag if it fits, and add 2-3 internal links to the page with this anchor."})
    for g in gaps:
        kw0 = g["keywords"][0]["keyword"]
        it = intent(g["parent"], brand)
        if blocked(g["parent"], brand) or any(blocked(k["keyword"], brand) for k in g["keywords"]):
            skipped.append({"keyword": g["parent"], "reason": "blocked term (brand safety)"}); continue
        if it == "navigational":
            skipped.append({"keyword": g["parent"], "reason": "navigational (someone else's brand)"}); continue
        pos = _target_position(g["kd"])
        extra = gsc_new.pop(g["parent"], None) or next((gsc_new.pop(k["keyword"]) for k in g["keywords"] if k["keyword"] in gsc_new), None)
        typ = "landing_page" if it == "transactional" else ("refresh" if g["covered_by"] else "new_post")
        topics.append({"type": typ, "keyword": g["parent"], "intent": it, "page": g["covered_by"],
                       "est_monthly_clicks": round(g["volume"] * expected_ctr(pos)), "ease": round(1 - g["kd"] / 100, 2),
                       "metrics": {"group_volume": g["volume"], "kd": g["kd"], "keywords": g["keywords"], "competitor_best_position": g["competitor_best"],
                                   "serp_features": g["serp_features"], "target_position": pos,
                                   **({"gsc_impressions_90d": extra["impressions"], "gsc_position": extra["position"]} if extra else {})},
                       "action": {"landing_page": "Transactional intent: build or improve a category page with live listings; a blog post will not rank for this.",
                                  "refresh": f"Covered by {g['covered_by']}: extend that page instead of writing a competing post.",
                                  "new_post": f"New post targeting \"{g['parent']}\" plus {len(g['keywords']) - 1} related keyword(s); competitors rank from position {g['competitor_best']}."}[typ]})
    for q in gsc_new.values():  # format mismatch with no Ahrefs data
        topics.append({"type": "new_post", "keyword": q["query"], "intent": intent(q["query"], brand), "page": None,
                       "est_monthly_clicks": round(q["impressions"] / PERIOD_MONTHS * expected_ctr(3)), "ease": 0.6,
                       "metrics": {"impressions_90d": q["impressions"], "position": q["position"]},
                       "action": f"Our page {q['pages'][0]['page']} ranks {q['position']} but is a different format; a dedicated post fits the query better."})

    top = max(t["est_monthly_clicks"] for t in topics) or 1
    for i, t in enumerate(topics):
        demand = math.log10(1 + t["est_monthly_clicks"]) / math.log10(1 + top)
        value = INTENT_WEIGHT[t["intent"]] * relevance(t["keyword"], brand)
        t["components"] = {"demand": round(demand, 3), "value": round(value, 3), "ease": t.pop("ease")}
        t["score"] = round(100 * (0.50 * demand + 0.25 * value + 0.25 * t["components"]["ease"]))
        t["formula"] = f"100 x (0.50 x {demand:.2f} + 0.25 x {value:.2f} + 0.25 x {t['components']['ease']:.2f}) = {t['score']}"
    topics.sort(key=lambda t: (-t["score"], t["keyword"]))
    for i, t in enumerate(topics, 1):
        t["id"] = f"T{i:02d}"
    return {"topics": topics, "skipped": skipped, "cannibalization": cannibal,
            "striking_distance": [{"query": q["query"], "position": q["position"], "impressions": q["impressions"]} for q in striking]}

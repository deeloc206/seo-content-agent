"""Brief / outline builder: topic -> H1, H2/H3 outline, entities, FAQs, internal links, images, facts to use."""
import re

from .common import jaccard, key_tokens, load_json, load_posts, slugify
from .topics import GENERIC

QUESTION = re.compile(r"^(how|what|why|when|is|are|should|do|does|can)\b", re.I)

# H3 checklist items for buying guides, each tied to fact tags so the draft can cite a source
CHECKLIST = [
    ("Serial number and rehaut engraving", ["serial"]),
    ("Box, papers and the warranty card", ["papers", "box"]),
    ("Service history", ["service"]),
    ("Replaced or undisclosed parts", ["inspection"]),
    ("Bracelet stretch and case condition", []),
]
GLOSSARY = ["rehaut", "warranty card", "service history", "escrow", "full set", "bracelet stretch", "movement", "reference number", "lugs", "crystal"]


def _heading(keyword, primary):
    k = _cap(keyword.strip())
    return k + "?" if QUESTION.match(k) and not re.match(r"^(how|what) to\b", k, re.I) else k


def _cap(s):
    out = " ".join(w.capitalize() if w in ("rolex", "omega", "tudor", "cartier", "seiko") else w for w in s.split())
    return out[0].upper() + out[1:]


def build_brief(topic, data=None):
    brand = load_json("brand.json", data)
    facts = load_json("facts.json", data)
    images = load_json("images.json", data)
    posts = load_posts(data)
    kws = topic["metrics"].get("keywords") or [{"keyword": topic["keyword"], "volume": topic["metrics"].get("impressions_90d", 0)}]
    primary = topic["keyword"]
    secondary = [k["keyword"] for k in kws if k["keyword"] != primary]
    all_kw_tokens = set().union(*(key_tokens(k["keyword"]) for k in kws))

    # H1 / title: primary keyword up front, a concrete promise, under 60 characters for the title tag
    h1 = {"buying used rolex": "How to buy a used Rolex safely: what to check before you pay"}.get(
        primary, _cap(primary) + (": a buyer's guide" if topic["intent"] == "informational" else ": which to buy"))
    title_tag = (h1 if len(h1) <= 60 else h1.split(":")[0])[:60]

    outline = []
    questions = [k for k in secondary if QUESTION.match(k)]
    for q in questions:
        h3 = []
        if "check" in q:
            h3 = [c[0] for c in CHECKLIST]
        outline.append({"h2": _heading(q, primary), "h3": h3,
                        "facts": [f["id"] for f in facts if set(f["tags"]) & ({"safe", "escrow", "returns", "warranty"} if "safe" in q else {"inspection", "serial", "papers"} if "check" in q else {"buying"})][:3]})
    if not any(o["h3"] for o in outline):
        outline.append({"h2": "What to check before you buy", "h3": [c[0] for c in CHECKLIST], "facts": ["F7", "F5", "F8"]})
    outline.append({"h2": "Dealer, marketplace or private seller?", "h3": [], "facts": ["F3", "F4", "F2"]})
    outline.append({"h2": "Price: what a fair deal looks like", "h3": [], "facts": ["F6", "F5"]})
    # questions also asked in "people also ask" go to the FAQ block, phrased the way people search
    faqs = ["Do I need the original box and papers?", "Can I return a watch if it isn't what I expected?", "What does a full set mean?"]

    # entities: brand terms and glossary terms that a complete answer should mention
    entities = sorted({t for t in brand["core_terms"] if (t in all_kw_tokens or t in primary) and t not in GENERIC} | {g for g in GLOSSARY if g in " ".join(c[0].lower() for c in CHECKLIST) or g in ("escrow", "reference number")})

    # internal links: existing posts on related subjects; never link with the exact anchor we are targeting here
    links = []
    for p in posts:
        score = jaccard(all_kw_tokens | {"buying", "check", "papers", "service", "authentic", "fake"}, key_tokens(p.get("title", "") + " " + p.get("target_keyword", "")))
        if score > 0.08:
            links.append({"url": p["url"], "anchor": p["target_keyword"], "score": round(score, 3)})
    links.sort(key=lambda x: -x["score"])
    spec = key_tokens(primary) - GENERIC
    risks = [p["url"] for p in posts if len(spec) >= 2 and jaccard(spec, key_tokens(p.get("target_keyword", "")) - GENERIC) >= 0.6]

    tags = {t for f in facts for t in f["tags"]} & ({"buying", "inspection", "serial", "papers", "authentic"})
    imgs = [i for i in images if set(i["tags"]) & tags][:3]
    used = sorted({fid for o in outline for fid in o["facts"]})
    return {
        "topic_id": topic["id"], "type": topic["type"], "intent": topic["intent"],
        "h1": h1, "title_tag": title_tag, "slug": slugify(re.sub(r"\bbuying\b", "how to buy a", primary) if primary.startswith("buying") else primary),
        "meta_description": "Buying a pre-owned Rolex? The checks our watchmakers run, how to pay safely and what papers to ask for, before you hand over any money."[:155],
        "primary_keyword": primary, "secondary_keywords": secondary,
        "word_count_target": [1400, 1900] if topic["intent"] == "informational" else [1200, 1600],
        "serp_features": topic["metrics"].get("serp_features", []),
        "outline": outline, "faqs": faqs, "entities": entities,
        "internal_links": links[:4], "cannibalization_risk": risks,
        "images": imgs, "facts": [f for f in facts if f["id"] in used],
        "notes": ["Answer the main question in the first 100 words (featured snippet in the SERP).",
                  "Use FAQ headings for the 'people also ask' questions; add FAQ structured data on export.",
                  "Every number, price or claim must come from the facts list or a cited source.",
                  "No investment language: never say a watch will rise in value."],
    }

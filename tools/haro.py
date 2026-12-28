"""Journalist requests (HARO-style): match to the brand's real expertise, respect requirements and deadlines, draft replies.

A request is answered only when all hold:
- the deadline has not passed and leaves at least MIN_LEAD_HOURS for a human to approve the reply
- the request's requirements don't ask for something we are not (e.g. a regulated financial adviser)
- at least two of an expertise area's terms appear in the query
"""
from datetime import datetime

from .common import load_json

MIN_LEAD_HOURS = 6


def match(requests, brand, facts, now):
    now_dt = datetime.fromisoformat(now)
    out = []
    for r in requests:
        rec = {**r, "status": None, "reason": "", "area": None}
        hours = (datetime.fromisoformat(r["deadline"]) - now_dt).total_seconds() / 3600
        rec["hours_left"] = round(hours, 1)
        req = (r.get("requirements", "") + " " + r["query"]).lower()
        hits = []
        for area in brand["expertise"]:
            n = sum(1 for t in area["terms"] if t in r["query"].lower())
            hits.append((n, area["area"]))
        hits.sort(reverse=True)
        if hours <= 0:
            rec.update(status="skipped", reason="deadline passed")
        elif hours < MIN_LEAD_HOURS:
            rec.update(status="skipped", reason=f"only {hours:.1f} h left; replies need at least {MIN_LEAD_HOURS} h for approval")
        elif any(t in req for t in brand["cannot_claim"]):
            rec.update(status="skipped", reason="requirement we don't meet: " + next(t for t in brand["cannot_claim"] if t in req))
        elif hits[0][0] < 2:
            rec.update(status="skipped", reason="not our expertise")
        else:
            rec.update(status="draft", area=hits[0][1], match_terms=hits[0][0], reply=draft_reply(r, hits[0][1], brand, facts))
        out.append(rec)
    out.sort(key=lambda x: (x["status"] != "draft", x["hours_left"]))
    return out


AREA_FACTS = {"authentication": ["F7", "F8", "F1"], "pre-owned market data": ["F5", "F6", "F8"], "servicing": ["F9", "F1"], "buying advice": ["F3", "F5", "F4"]}


def draft_reply(r, area, brand, facts):
    sp = brand["spokesperson"]
    fx = {f["id"]: f for f in facts}
    points = [fx[i] for i in AREA_FACTS[area] if i in fx]
    lines = [f"Hi {r['journalist']},", "", f"Re: {r['query'][:90]}", "",
             f"{sp['name']}, {sp['title']}, can comment. Three points you're welcome to quote:", ""]
    for i, f in enumerate(points, 1):
        lines.append(f"{i}. {f['claim']}")
    lines += ["", f"About {sp['name'].split()[0]}: {sp['bio']}",
              f"Happy to answer follow-ups before your deadline ({r['deadline'][:16].replace('T', ' ')} UTC).", "",
              f"{brand['outreach_sender']['name']}, {brand['name']}"]
    return {"subject": f"{r['outlet']}: comment from {sp['name']} ({brand['name']})", "body": "\n".join(lines),
            "sources": [f"{f['id']}: {f['source']}" for f in points], "words": len(" ".join(lines).split())}

"""Command line used by the Claude Code slash commands (and by people).

    python3 -m tools.cli find-topics
    python3 -m tools.cli style
    python3 -m tools.cli draft T02            # brief + draft + check for a topic id from find-topics
    python3 -m tools.cli check out/drafts/<slug>.md
    python3 -m tools.cli queue-post <slug>    # only if the draft has no blocking flags
    python3 -m tools.cli carousel <slug>
    python3 -m tools.cli outreach --top 3
    python3 -m tools.cli haro
    python3 -m tools.cli queue list | approve <id> --by NAME | reject <id> --by NAME | changes <id> --by NAME --note "..."
    python3 -m tools.cli export <id>          # approved posts only -> out/sveltekit/src/routes/blog/<slug>/+page.md
Outputs go to out/ (or $SEO_OUT).
"""
import argparse
import json
import sys
from pathlib import Path

from . import backlinks, carousel, haro
from .brief import build_brief
from .check import check_draft
from .common import DATA, OUT, load_json, now
from .draft import get_writer
from .export import export_post
from .queue import Queue
from .style import profile
from .topics import find_topics


def _q():
    OUT.mkdir(parents=True, exist_ok=True)
    return Queue(OUT / "queue.db")


def rel(p):
    """Store paths relative to the repo so the queue and the demo page don't depend on where it was run."""
    from .common import ROOT
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def _save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) if not isinstance(obj, str) else obj)
    return path


def cmd_find_topics():
    r = find_topics()
    _save(OUT / "topics.json", r)
    return r


def cmd_style():
    p = profile([f.read_text() for f in sorted((DATA / "style_samples").glob("*.md"))])
    _save(OUT / "style_profile.json", p)
    return p


def _style():
    f = OUT / "style_profile.json"
    return json.loads(f.read_text()) if f.exists() else cmd_style()


def cmd_draft(topic_id, provider=None):
    topics = json.loads((OUT / "topics.json").read_text())["topics"] if (OUT / "topics.json").exists() else cmd_find_topics()["topics"]
    topic = next(t for t in topics if t["id"] == topic_id)
    brief = build_brief(topic)
    _save(OUT / "briefs" / f"{brief['slug']}.json", brief)
    style = _style()
    voice = (DATA.parent / "CLAUDE.md").read_text() if (DATA.parent / "CLAUDE.md").exists() else ""
    w = get_writer(provider)
    d = w.write(brief, style, voice) if w.provider != "stub" else w.write(brief, style)
    path = _save(OUT / "drafts" / f"{brief['slug']}.md", d["markdown"])
    check = check_draft(d["markdown"], load_json("facts.json"), style, brief["word_count_target"])
    _save(OUT / "drafts" / f"{brief['slug']}.check.json", check)
    return {"brief": brief, "draft_path": rel(path), "check": check, "facts_used": d["facts_used"]}


def cmd_check(path):
    md = open(path).read()
    return check_draft(md, load_json("facts.json"), _style())


def cmd_queue_post(slug):
    brief = json.loads((OUT / "briefs" / f"{slug}.json").read_text())
    path = OUT / "drafts" / f"{slug}.md"
    check = check_draft(path.read_text(), load_json("facts.json"), _style())
    if check["blocking"]:
        raise SystemExit(f"not queued: {check['blocking']} blocking flag(s). Run check and fix them first.")
    return _q().add("post", brief["h1"], slug, {"draft_path": rel(path), "brief": brief, "flags": check["counts"]})


def cmd_carousel(slug):
    brand = load_json("brand.json")
    md = (OUT / "drafts" / f"{slug}.md").read_text()
    deck = carousel.slides_from_post(md)
    files = [rel(f) for f in carousel.render(deck, OUT / "carousel" / slug, f"https://{brand['domain']}/blog/{slug}")]
    cap = carousel.caption(deck, brand, slug.replace("-", " "))
    _save(OUT / "carousel" / slug / "caption.txt", cap["text"])
    qid = _q().add("carousel", f"Instagram carousel: {deck['title']}", slug, {"slides": files, "caption": cap})
    return {"slides": files, "caption": cap, "queue_id": qid, "deck": deck}


def cmd_outreach(top=3):
    brand = load_json("brand.json")
    r = backlinks.prospects()
    emails = []
    q = _q()
    for p in r["accepted"][:top]:
        e = backlinks.outreach_email(p, brand)
        _save(OUT / "outreach" / f"{p['domain']}.md", f"To: {e['to']}\nSubject: {e['subject']}\n\n{e['body']}\n")
        e["queue_id"] = q.add("outreach", f"Outreach: {p['domain']}", p["domain"], e)
        emails.append(e)
    _save(OUT / "prospects.json", r)
    return {**r, "emails": emails}


def cmd_haro():
    brand, facts = load_json("brand.json"), load_json("facts.json")
    res = haro.match(load_json("haro_requests.json"), brand, facts, now())
    q = _q()
    for r in res:
        if r["status"] == "draft":
            _save(OUT / "haro" / f"{r['id']}.md", f"Subject: {r['reply']['subject']}\n\n{r['reply']['body']}\n")
            r["queue_id"] = q.add("haro", f"Journalist reply: {r['outlet']}", r["id"], {**r["reply"], "deadline": r["deadline"]})
    _save(OUT / "haro.json", res)
    return res


def cmd_export(item_id):
    import os
    root = Path(os.environ.get("SVELTEKIT_ROOT", OUT / "sveltekit"))
    return export_post(_q(), item_id, root, load_json("facts.json"), _style(), now()[:10])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tools.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("find-topics"); sub.add_parser("style"); sub.add_parser("haro")
    d = sub.add_parser("draft"); d.add_argument("topic_id"); d.add_argument("--provider")
    c = sub.add_parser("check"); c.add_argument("path")
    qp = sub.add_parser("queue-post"); qp.add_argument("slug")
    ca = sub.add_parser("carousel"); ca.add_argument("slug")
    o = sub.add_parser("outreach"); o.add_argument("--top", type=int, default=3)
    e = sub.add_parser("export"); e.add_argument("id", type=int)
    q = sub.add_parser("queue"); q.add_argument("action", choices=["list", "approve", "reject", "changes"]); q.add_argument("id", nargs="?", type=int)
    q.add_argument("--by"); q.add_argument("--note", default="")
    a = ap.parse_args(argv)
    if a.cmd == "find-topics":
        r = cmd_find_topics()
        for t in r["topics"][:12]:
            print(f"{t['id']}  {t['score']:>3}  {t['type']:<20} {t['keyword']:<40} ~{t['est_monthly_clicks']} clicks/mo  {t['formula']}")
        print(f"skipped: {r['skipped']}")
    elif a.cmd == "style":
        print(json.dumps(cmd_style(), indent=2))
    elif a.cmd == "draft":
        r = cmd_draft(a.topic_id, a.provider)
        print(f"draft: {r['draft_path']}  flags: {r['check']['counts']}  blocking: {r['check']['blocking']}")
    elif a.cmd == "check":
        r = cmd_check(a.path)
        for f in r["flags"]:
            print(f"[{f['type']}] {f['match']}: {f['text'][:100]}")
        print(f"blocking: {r['blocking']}")
    elif a.cmd == "queue-post":
        print(f"queued as item {cmd_queue_post(a.slug)}")
    elif a.cmd == "carousel":
        r = cmd_carousel(a.slug)
        print(f"{len(r['slides'])} slides, queued as item {r['queue_id']}\n\n{r['caption']['text']}")
    elif a.cmd == "outreach":
        r = cmd_outreach(a.top)
        for p in r["accepted"]:
            print(f"{p['score']:>3}  {p['domain']}")
        for p in r["excluded"]:
            print(f"  excluded {p['domain']}: {'; '.join(p['excluded'])}")
    elif a.cmd == "haro":
        for r in cmd_haro():
            print(f"{r['id']}  {r['status']:<8} {r['outlet']:<22} {r['reason'] or r['area']}")
    elif a.cmd == "export":
        print(cmd_export(a.id))
    elif a.cmd == "queue":
        qu = _q()
        if a.action == "list":
            for it in qu.all():
                print(f"{it['id']:>3}  {it['status']:<18} {it['kind']:<9} {it['title']}")
        else:
            if not a.by:
                sys.exit("--by NAME is required")
            qu.set_status(a.id, {"approve": "approved", "reject": "rejected", "changes": "changes_requested"}[a.action], a.by, a.note)
            print(f"item {a.id}: {qu.get(a.id)['status']}")


if __name__ == "__main__":
    from .export import ExportRefused
    from .queue import TransitionError
    try:
        main()
    except (ExportRefused, TransitionError) as e:
        sys.exit(f"refused: {e}")

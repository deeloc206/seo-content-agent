"""Offline end-to-end demo of the agent's tools on the sample data.

Finds topics, profiles the writer samples, drafts the top new post, checks it (and a guest draft full of AI tells),
makes the Instagram carousel, scores backlink prospects and drafts outreach, matches journalist requests, queues it all,
then plays a human editor: approves the post and exports it to SvelteKit, and shows that an unapproved item is refused.

    python3 run_demo.py
"""
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DEMO_NOW", "2026-12-26T12:00:00+00:00")

from tools import cli  # noqa: E402
from tools.check import check_draft  # noqa: E402
from tools.common import DATA, OUT, load_json  # noqa: E402
from tools.export import ExportRefused  # noqa: E402


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    topics = cli.cmd_find_topics()
    style = cli.cmd_style()
    top_new = next(t for t in topics["topics"] if t["type"] == "new_post")
    d = cli.cmd_draft(top_new["id"])
    slug = d["brief"]["slug"]
    guest_md = (DATA / "incoming" / "guest-draft-submariner-price.md").read_text()
    guest = check_draft(guest_md, load_json("facts.json"), style)
    post_id = cli.cmd_queue_post(slug)
    car = cli.cmd_carousel(slug)
    out = cli.cmd_outreach(3)
    har = cli.cmd_haro()

    q = cli._q()
    refused_before = None
    try:
        cli.cmd_export(post_id)
    except ExportRefused as e:
        refused_before = str(e)
    q.set_status(post_id, "approved", "editor (demo)", "Read it, facts match the sources.")
    exported = cli.cmd_export(post_id)
    outreach_ids = [e["queue_id"] for e in out["emails"]]
    q.set_status(outreach_ids[-1], "changes_requested", "editor (demo)", "Mention their authentication guide by name.")
    try:
        cli.cmd_export(car["queue_id"])
    except ExportRefused as e:
        refused_carousel = str(e)
    agent_self_approve = None
    try:
        q.set_status(car["queue_id"], "approved", "agent")
    except Exception as e:  # noqa: BLE001
        agent_self_approve = str(e)

    data = {
        "brand": load_json("brand.json"), "now": os.environ["DEMO_NOW"],
        "topics": topics, "style": style, "brief": d["brief"],
        "draft": {"slug": slug, "markdown": (ROOT / d["draft_path"]).read_text(), "check": d["check"], "facts_used": d["facts_used"]},
        "guest": {"markdown": guest_md, "check": guest},
        "carousel": {"slides": car["slides"], "caption": car["caption"], "deck": car["deck"]},
        "prospects": {"accepted": out["accepted"], "excluded": out["excluded"], "emails": out["emails"]},
        "haro": har,
        "queue": q.all(),
        "export": {"path": str(Path(exported).relative_to(ROOT)), "content": Path(exported).read_text(),
                   "refused_before_approval": refused_before, "refused_non_post": refused_carousel, "agent_self_approve": agent_self_approve},
        "facts": load_json("facts.json"),
    }
    (ROOT / "site").mkdir(exist_ok=True)
    (ROOT / "site" / "data.js").write_text("window.SEO = " + json.dumps(data, ensure_ascii=False, default=str) + ";\n")
    (OUT / "run.json").write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str))

    print(f"Topics: {len(topics['topics'])} (top: {topics['topics'][0]['keyword']} [{topics['topics'][0]['type']}], score {topics['topics'][0]['score']})")
    print(f"Draft: {slug}  flags {d['check']['counts']}  blocking {d['check']['blocking']}")
    print(f"Guest draft: flags {guest['counts']}  blocking {guest['blocking']}")
    print(f"Carousel: {len(car['slides'])} slides, {len(car['caption']['hashtags'])} hashtags")
    print(f"Prospects: {len(out['accepted'])} accepted, {len(out['excluded'])} excluded; {len(out['emails'])} emails drafted")
    print(f"Journalist requests: {sum(1 for r in har if r['status'] == 'draft')} drafted, {sum(1 for r in har if r['status'] != 'draft')} skipped")
    print(f"Export before approval: {refused_before}")
    print(f"Exported after approval: {exported}")
    print(f"Agent self-approval: {agent_self_approve}")


if __name__ == "__main__":
    main()

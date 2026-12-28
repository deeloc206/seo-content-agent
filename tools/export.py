"""Export an approved post to the SvelteKit site (mdsvex-style src/routes/blog/<slug>/+page.md).

Refuses unless the queue item is a post, its status is 'approved', and the draft has no blocking flags.
Writes files only; committing and deploying stay with the site's normal review (pull request).
"""
import json
from pathlib import Path

from .check import check_draft
from .common import ROOT, frontmatter


class ExportRefused(Exception):
    pass


def export_post(queue, item_id, site_root, facts, style_profile, today):
    item = queue.get(item_id)
    if item["kind"] != "post":
        raise ExportRefused(f"item {item_id} is a {item['kind']}, not a post")
    if item["status"] != "approved":
        raise ExportRefused(f"item {item_id} is '{item['status']}'; only approved posts are exported")
    p = item["payload"]
    path = Path(p["draft_path"])
    md = (path if path.is_absolute() else ROOT / path).read_text()
    check = check_draft(md, facts, style_profile)
    if check["blocking"]:
        raise ExportRefused(f"draft has {check['blocking']} blocking flag(s); fix them and approve again")
    meta, body = frontmatter(md)
    brief = p["brief"]
    fm = {"title": meta.get("title", brief["h1"]), "description": meta.get("description", brief["meta_description"]),
          "date": today, "updated": today, "author": "Second Tick workshop", "keyword": brief["primary_keyword"],
          "tags": brief["secondary_keywords"][:4], "image": "/" + brief["images"][0]["file"] if brief["images"] else "",
          "imageAlt": brief["images"][0]["alt"] if brief["images"] else "", "canonical": f"https://secondtick.example/blog/{brief['slug']}",
          "faq": brief["faqs"]}
    lines = ["---"] + [f"{k}: {json.dumps(v)}" for k, v in fm.items()] + ["---", ""]
    body = "\n".join(l for l in body.splitlines() if not l.startswith("# "))  # the layout renders the title as H1
    out = Path(site_root) / "src" / "routes" / "blog" / brief["slug"] / "+page.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + body.strip() + "\n")
    return str(out)

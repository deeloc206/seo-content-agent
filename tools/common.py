"""Shared helpers: paths, loaders, tokens, sentences, frontmatter."""
import csv
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("SEO_DATA", ROOT / "data"))
OUT = Path(os.environ.get("SEO_OUT", ROOT / "out"))

STOP = set("a an the and or of to in on for with is are was be do does how what why when can should vs your you it its my".split())


def now():
    return os.environ.get("DEMO_NOW") or datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_csv(name, data=None):
    with open((data or DATA) / name, newline="") as f:
        return list(csv.DictReader(f))


def load_json(name, data=None):
    return json.loads(((data or DATA) / name).read_text())


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower())]


def key_tokens(text):
    return {w for w in tokens(text) if w not in STOP}


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def slugify(text, n=70):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n].rstrip("-")


def frontmatter(md):
    """Split '---' frontmatter (simple key: value lines) from the body."""
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", md, re.S)
    if not m:
        return {}, md
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip().strip('"')
    return meta, m.group(2)


def load_posts(data=None):
    posts = []
    for p in sorted(((data or DATA) / "site" / "posts").glob("*.md")):
        meta, body = frontmatter(p.read_text())
        posts.append({**meta, "url": f"/blog/{meta.get('slug', p.stem)}", "body": body.strip()})
    return posts


def strip_md(md):
    md = re.sub(r"^---\n.*?\n---\n", "", md, flags=re.S)
    md = re.sub(r"^#+\s.*$", "", md, flags=re.M)          # headings are not prose
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)            # images
    md = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md)        # links -> text
    md = re.sub(r"^\s*[-*]\s+", "", md, flags=re.M)
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    return re.sub(r"[*_`>]", "", md)


def sentences(md):
    text = strip_md(md)
    out = []
    for para in re.split(r"\n\s*\n", text):
        para = " ".join(para.split())
        if not para:
            continue
        out += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'£])", para) if s.strip()]
    return out


def words(text):
    return re.findall(r"[A-Za-z0-9£$%'’.,-]+", text)

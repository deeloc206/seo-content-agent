"""Instagram carousel from a post: 1080x1350 slides (Pillow) + caption with a capped, relevant hashtag set."""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .common import frontmatter, key_tokens

W, H = 1080, 1350
NAVY, CREAM, GOLD, INK = (20, 33, 61), (245, 241, 232), (214, 160, 44), (35, 35, 35)
FONTS = Path(__file__).resolve().parent / "fonts"
MAX_CAPTION = 2200  # Instagram caption limit


def _font(name, size):
    for p in (FONTS / name, Path("/usr/share/fonts/truetype/dejavu") / name):
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _wrap(draw, text, font, width):
    lines, line = [], ""
    for w in text.split():
        test = (line + " " + w).strip()
        if draw.textlength(test, font=font) <= width:
            line = test
        else:
            lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def slides_from_post(md, max_points=5):
    meta, body = frontmatter(md)
    title = meta.get("title") or re.search(r"^# (.+)$", body, re.M).group(1)
    points = []
    for m in re.finditer(r"^## (.+?)\n+(.+?)(?=\n## |\Z)", body, re.S | re.M):
        head = m.group(1).strip()
        if head.lower().startswith(("frequently", "before you pay")):
            continue
        para = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[([^\]]+)\]\([^)]*\)|^#+.*$", lambda x: x.group(1) or "", m.group(2), flags=re.M)
        first = re.split(r"(?<=[.!?])\s+", " ".join(para.split()))
        text = " ".join(first[:2])
        if len(text) > 150:
            text = first[0]
        bullets = re.findall(r"^### (.+)$", m.group(2), re.M)
        points.append({"heading": head, "text": text[:180], "bullets": bullets[:5]})
    return {"title": title, "points": points[:max_points]}


def render(deck, out_dir, url):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    serif, sans = _font("DejaVuSerif-Bold.ttf", 76), _font("DejaVuSans.ttf", 42)
    small, head = _font("DejaVuSans.ttf", 30), _font("DejaVuSerif-Bold.ttf", 58)
    total = len(deck["points"]) + 2
    files = []

    def frame(i, bg):
        img = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(img)
        fg = CREAM if bg == NAVY else NAVY
        d.text((80, 80), "SECOND TICK", font=small, fill=GOLD)
        d.text((W - 80, 80), f"{i}/{total}", font=small, fill=fg, anchor="ra")
        d.line((80, H - 130, W - 80, H - 130), fill=GOLD, width=3)
        d.text((80, H - 100), url.replace("https://", ""), font=small, fill=fg)
        return img, d, fg

    img, d, fg = frame(1, NAVY)
    y = 380
    for line in _wrap(d, deck["title"], serif, W - 160):
        d.text((80, y), line, font=serif, fill=CREAM); y += 96
    d.text((80, y + 40), "Swipe for the checklist →", font=sans, fill=GOLD)
    files.append(out_dir / "slide-01.png"); img.save(files[-1], optimize=True)

    for n, p in enumerate(deck["points"], start=2):
        img, d, fg = frame(n, CREAM)
        d.ellipse((80, 220, 180, 320), fill=GOLD)
        d.text((130, 270), str(n - 1), font=sans, fill=NAVY, anchor="mm")
        y = 380
        for line in _wrap(d, p["heading"], head, W - 160):
            d.text((80, y), line, font=head, fill=NAVY); y += 74
        y += 40
        if p.get("bullets"):
            for b in p["bullets"]:
                d.ellipse((84, y + 20, 100, y + 36), fill=GOLD)
                for k, line in enumerate(_wrap(d, b, sans, W - 220)):
                    d.text((130, y), line, font=sans, fill=INK); y += 58
                y += 26
        else:
            for line in _wrap(d, p["text"], sans, W - 160):
                d.text((80, y), line, font=sans, fill=INK); y += 58
        files.append(out_dir / f"slide-{n:02d}.png"); img.save(files[-1], optimize=True)

    img, d, fg = frame(total, NAVY)
    y = 460
    for line in _wrap(d, "Read the full guide, with every check our watchmakers use.", serif, W - 160):
        d.text((80, y), line, font=serif, fill=CREAM); y += 96
    d.text((80, y + 40), "Link in bio", font=sans, fill=GOLD)
    files.append(out_dir / f"slide-{total:02d}.png"); img.save(files[-1], optimize=True)
    return [str(f) for f in files]


def caption(deck, brand, keyword):
    words = key_tokens(keyword + " " + deck["title"])
    ranked = sorted(brand["hashtags"], key=lambda h: -sum(1 for w in words if w in h.lower()))
    tags = ranked[: brand.get("max_hashtags", 5)]
    lines = [deck["title"], "", "Save this for your next watch hunt:"]
    lines += [f"{i}. {p['heading']}" for i, p in enumerate(deck["points"], 1)]
    lines += ["", "Full guide with every check: link in bio.", "", " ".join(tags)]
    text = "\n".join(lines)
    return {"text": text[:MAX_CAPTION], "hashtags": tags, "length": len(text)}

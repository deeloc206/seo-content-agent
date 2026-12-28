"""Draft writer.

- StubWriter (default, offline): fills the brief's outline from fixed paragraphs written in the house style and the
  brief's facts. It shows the shape of a draft; it is not meant to read like a finished article.
- ClaudeWriter: the real call (raw HTTPS, urllib) with the voice guide, the style profile and the brief. Not run in this demo.
Inside Claude Code the agent itself writes the draft from the brief (see .claude/commands/draft-post.md); either way the
result goes through tools.check before it can be queued.
"""
import json
import os
import urllib.request

from .common import ROOT

CHECK_TEXT = {
    "Serial number and rehaut engraving": "Start with the rehaut. {F7} The number there should match the papers. If it doesn't, ask why before you go any further.",
    "Box, papers and the warranty card": "Papers make a watch easier to sell later, and they help you trace where it was first sold. {F5} Check that the serial on the card matches the case.",
    "Service history": "Ask when the watch was last serviced and by whom. A receipt from a known workshop tells you more than a seller's memory does.",
    "Replaced or undisclosed parts": "Non-original parts aren't always a problem, but they should be disclosed. {F8}",
    "Bracelet stretch and case condition": "Hold the watch by the case and let the bracelet hang. A tired bracelet sags. Then look at the lugs: sharp edges suggest a case that hasn't been polished much.",
}

SECTION_TEXT = {
    "How to buy a used Rolex": "Start with the seller, not the watch. You want someone who lets you inspect it, explains its history and offers a way back if it isn't right. {F1} That's the standard we'd ask you to hold any seller to.\n\nThen narrow down the model. Decide on the reference, the size and the budget before you browse. It's much easier to say no to a tempting listing when you know exactly what you're after.",
    "Is it safe to buy a used Rolex?": "Yes, if you pay in a way that protects you. Most problems start when money changes hands before anyone has checked the watch.\n\n{F3} {F4} {F2} If a seller refuses every form of buyer protection, walk away.",
    "Dealer, marketplace or private seller?": "Each route has trade-offs. A private sale can be cheaper, but you carry all the risk. A dealer usually costs more and adds a warranty. A marketplace sits in between, as long as it checks the watch and holds the money until you're happy.\n\nWhatever you choose, ask the same questions: who has inspected it, what happens if it's not as described, and how you'll pay.",
    "Price: what a fair deal looks like": "Compare like with like. The same reference can sell for very different amounts depending on condition, papers and service history.\n\n{F6} Use recent sale prices, not asking prices, to judge a deal. A price far below the market is a warning, not a bargain.",
}

FAQ_TEXT = {
    "Do I need the original box and papers?": "No, but they help when you sell. {F5}",
    "Can I return a watch if it isn't what I expected?": "On Second Tick, yes. {F4}",
    "What does a full set mean?": "It means the watch comes with its original box, warranty card and booklets. Some sellers also include old service receipts.",
}


def _fill(text, facts):
    for f in facts:
        text = text.replace("{" + f["id"] + "}", f["claim"])
    return text.replace("{F1}", "").replace("{F2}", "").replace("{F3}", "").replace("{F4}", "").replace("{F5}", "").replace("{F6}", "").replace("{F7}", "").replace("{F8}", "")


class StubWriter:
    provider = "stub"

    def write(self, brief, style_profile=None):
        facts = brief["facts"]
        allf = json.loads((ROOT / "data" / "facts.json").read_text())
        links = {l["url"]: l["anchor"] for l in brief["internal_links"]}
        parts = [f"---\ntitle: \"{brief['h1']}\"\ndescription: \"{brief['meta_description']}\"\nkeyword: {brief['primary_keyword']}\n---\n",
                 f"# {brief['h1']}\n",
                 "Buying a used Rolex is safe when you check three things before you pay: who inspected the watch, whether the serial matches the papers, "
                 "and how your money is protected. Get those right and most of the risk goes away.\n",
                 "This guide is the checklist our workshop uses, written for you as a buyer.\n"]
        for i, o in enumerate(brief["outline"]):
            parts.append(f"## {o['h2']}\n")
            body = SECTION_TEXT.get(o["h2"])
            if body:
                parts.append(_fill(body, allf) + "\n")
            if o["h3"]:
                parts.append("Here's what our watchmakers look at, in order.\n")
                for h in o["h3"]:
                    parts.append(f"### {h}\n\n{_fill(CHECK_TEXT.get(h, ''), allf)}\n")
                if "/blog/how-to-spot-a-fake-rolex" in links:
                    parts.append(f"For the full authentication routine, see our guide on [{links['/blog/how-to-spot-a-fake-rolex']}](/blog/how-to-spot-a-fake-rolex).\n")
            if i < len(brief["images"]):
                img = brief["images"][i]
                parts.append(f"![{img['alt']}](/{img['file']})\n")
            if o["h2"].startswith("Price") and "/blog/rolex-submariner-buying-guide" in links:
                parts.append(f"Looking at a diver? Our [{links['/blog/rolex-submariner-buying-guide']}](/blog/rolex-submariner-buying-guide) goes through each reference.\n")
        parts.append("## Frequently asked questions\n")
        for q in brief["faqs"]:
            parts.append(f"### {q}\n\n{_fill(FAQ_TEXT.get(q, ''), allf)}\n")
        parts.append("## Before you pay\n\nTake your time. A good seller will wait while you ask questions, and a good watch will still be good next week. "
                     "If you'd like a second opinion on a listing, send it to our workshop and we'll tell you what we'd check.\n")
        md = "\n".join(parts)
        return {"markdown": md, "facts_used": sorted({f["id"] for f in allf if f["claim"] in md}), "provider": "stub"}


DRAFT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "meta_description", "body_markdown", "facts_used", "images_used"],
    "properties": {"title": {"type": "string"}, "meta_description": {"type": "string"}, "body_markdown": {"type": "string"},
                   "facts_used": {"type": "array", "items": {"type": "string"}}, "images_used": {"type": "array", "items": {"type": "string"}}},
}


class ClaudeWriter:
    provider = "claude"
    url = "https://api.anthropic.com/v1/messages"

    def __init__(self, model=None, api_key=None):
        self.model = model or os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")

    def build_request(self, brief, style_profile, voice_guide):
        system = ("You draft blog posts for Second Tick, a pre-owned watch marketplace. Follow the voice guide and style profile exactly. "
                  "Use only facts from the brief's facts list for any number, price, date, reference or claim about Second Tick; if you need "
                  "another fact, write [NEEDS SOURCE: ...] instead of inventing it. Follow the outline and headings. Add the internal links "
                  "with the given anchors and place the given images with their alt text. No investment language. Return JSON only.\n\n"
                  "VOICE GUIDE:\n" + voice_guide + "\n\nSTYLE PROFILE:\n" + json.dumps({k: v for k, v in style_profile.items() if k != "banned_phrases"}, indent=1)
                  + "\nBANNED PHRASES: " + ", ".join(style_profile["banned_phrases"]))
        body = {"model": self.model, "max_tokens": 16000, "system": system,
                "messages": [{"role": "user", "content": "Write the draft for this brief.\n\n" + json.dumps(brief, indent=1)}],
                "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
                "fallbacks": "default"}
        headers = {"content-type": "application/json", "x-api-key": self.api_key, "anthropic-version": "2026-10-21",
                   "anthropic-beta": "server-side-fallback-2026-07-01"}
        return self.url, headers, body

    def write(self, brief, style_profile, voice_guide=""):
        url, headers, body = self.build_request(brief, style_profile, voice_guide)
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read())
        if data.get("stop_reason") != "end_turn":
            raise ValueError(f"stopped with {data.get('stop_reason')}")
        out = json.loads([b["text"] for b in data["content"] if b.get("type") == "text"][-1])
        md = f"---\ntitle: \"{out['title']}\"\ndescription: \"{out['meta_description']}\"\n---\n\n{out['body_markdown']}"
        return {"markdown": md, "facts_used": out["facts_used"], "provider": "claude"}


def get_writer(provider=None):
    p = (provider or os.environ.get("LLM_PROVIDER", "stub")).lower()
    if p == "claude":
        return ClaudeWriter()
    if p == "stub":
        return StubWriter()
    raise ValueError(f"unknown LLM_PROVIDER '{p}'")

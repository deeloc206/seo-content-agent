"""Draft checker: flags what reads like AI, breaks the voice guide, or states something we can't back up.

Flag types
- ai_tell          stock phrases that make copy read machine-written ("delve", "in today's fast-paced world", ...)
- banned_phrase    phrases the brand's voice guide rules out (investment promises, hype)
- unverified_claim a sentence with a number, year, price, reference number or superlative that no fact in facts.json supports
- passive          passive voice; reported per sentence, and as a document flag when the share is well above the samples
- style_drift      average sentence length far from the writer samples
- length           outside the brief's word-count target (informational)
- monotone         sentence lengths too uniform compared with the samples (a common sign of generated text)
Blocking flags (unverified_claim, banned_phrase) must be fixed before a post can be exported.
"""
import re

from .common import sentences, words
from .style import PASSIVE, VOICE_BANNED, measure

AI_TELLS = ["delve", "in today's fast-paced world", "it's important to note", "it is important to note", "in conclusion", "unlock",
            "elevate", "a testament to", "navigating the world of", "navigate the world of", "whether you're a seasoned", "timeless elegance",
            "look no further", "game-changer", "game changer", "rich tapestry", "in the realm of", "seamlessly", "embark on",
            "ever-evolving", "plethora", "furthermore", "moreover", "stands as", "when it comes to", "let's dive", "dive into",
            "peace of mind", "collecting journey", "first-time buyer or a seasoned"]
SUPERLATIVE = re.compile(r"\b(most desirable|best investments?|the best|always|never fails|widely considered|guaranteed|the most|number one|unbeatable)\b", re.I)
NUMBER_WORDS = re.compile(r"\b(one|two|three|four|five|six|seven|eight|nine|ten|dozens?|hundreds?|thousands?|millions?|billions?)\b", re.I)
NUM = re.compile(r"£?\$?\d[\d,]*(?:\.\d+)?%?")
REF = re.compile(r"\b\d{4,6}[A-Z]{1,4}\b")
BLOCKING = {"unverified_claim", "banned_phrase"}


def _nums(text):
    return {n.replace(",", "").replace("£", "").replace("$", "").rstrip(".") for n in NUM.findall(text)}


def _supported(sentence, facts):
    """A sentence is supported when one fact contains every number/reference in it (number words included)."""
    nums = _nums(sentence) | set(REF.findall(sentence))
    nwords = {w.lower() for w in NUMBER_WORDS.findall(sentence)}
    for f in facts:
        fn = _nums(f["claim"]) | set(REF.findall(f["claim"]))
        fw = {w.lower() for w in NUMBER_WORDS.findall(f["claim"])}
        if nums <= fn and nwords <= fw:
            return f["id"]
    return None


ENUMERATION = re.compile(r"\b(two|three|four|five|six|seven|eight|nine|ten)\s+(things|steps|checks|questions|ways|points|routes|signs)\b", re.I)
NEGATED = re.compile(r"(n't|not|never)\s+always", re.I)


def check_draft(md, facts, style_profile, word_target=None):
    sents = sentences(md)
    flags = []
    for i, s in enumerate(sents):
        low = s.lower()
        for p in AI_TELLS:
            if p in low:
                flags.append({"type": "ai_tell", "sentence": i, "text": s, "match": p, "suggestion": "Say it plainly, the way the workshop would explain it."})
        for p in VOICE_BANNED:
            if p in low:
                flags.append({"type": "banned_phrase", "sentence": i, "text": s, "match": p, "suggestion": "Voice guide: no investment promises or hype."})
        plain = NEGATED.sub("", ENUMERATION.sub("", s))  # "three things:" is structure, "isn't always" is not a claim
        sup = SUPERLATIVE.search(plain)
        has_claim = bool(_nums(plain) or REF.search(plain) or NUMBER_WORDS.search(plain) or sup)
        if has_claim:
            fid = None if sup else _supported(plain, facts)
            if fid is None:
                m = sup or NUM.search(plain) or REF.search(plain) or NUMBER_WORDS.search(plain)
                flags.append({"type": "unverified_claim", "sentence": i, "text": s, "match": m.group(0),
                              "suggestion": "Add a source to facts.json, rephrase without the figure, or cut it."})
        if PASSIVE.search(s):
            flags.append({"type": "passive", "sentence": i, "text": s, "match": PASSIVE.search(s).group(0), "suggestion": "Name who does it: 'our watchmaker checks...'."})
    m = measure(md)
    ref = style_profile
    if m["passive_pct"] > ref["passive_pct"] + 10:
        flags.append({"type": "passive", "sentence": None, "text": "", "match": f"{m['passive_pct']}% passive sentences vs {ref['passive_pct']}% in the samples",
                      "suggestion": "Rewrite the flagged passive sentences."})
    if abs(m["avg_sentence_words"] - ref["avg_sentence_words"]) > 0.35 * ref["avg_sentence_words"]:
        flags.append({"type": "style_drift", "sentence": None, "text": "", "match": f"average sentence {m['avg_sentence_words']} words vs {ref['avg_sentence_words']} in the samples",
                      "suggestion": "Split long sentences; the house style is short and direct."})
    if m["sentences"] >= 8 and m["sentence_words_stdev"] < 0.6 * ref["sentence_words_stdev"]:
        flags.append({"type": "monotone", "sentence": None, "text": "", "match": f"sentence length spread {m['sentence_words_stdev']} vs {ref['sentence_words_stdev']} in the samples",
                      "suggestion": "Mix short and longer sentences."})
    if word_target and not word_target[0] <= m["words"] <= word_target[1]:
        flags.append({"type": "length", "sentence": None, "text": "", "match": f"{m['words']} words vs brief target {word_target[0]}-{word_target[1]}",
                      "suggestion": "Expand the thinnest sections from the brief, with sources."})
    counts = {}
    for f in flags:
        counts[f["type"]] = counts.get(f["type"], 0) + 1
    return {"sentences": sents, "flags": flags, "counts": counts, "stats": m,
            "blocking": sum(1 for f in flags if f["type"] in BLOCKING), "ok_to_queue": not any(f["type"] in BLOCKING for f in flags)}

"""Style profiler: measure the brand's writer samples so drafts can be checked against them."""
import re
import statistics

from .common import sentences, words

# phrases the voice guide in CLAUDE.md rules out for this brand (compliance + tone)
VOICE_BANNED = ["guaranteed to appreciate", "investment-grade", "best investment", "will rise in value", "once in a lifetime",
                "must-have", "act now", "luxury lifestyle", "dream watch"]

BRITISH = re.compile(r"\b(colour|favour|jewellery|centre|organis\w+|realis\w+|grey|cheque|tyre|programme|catalogue)\b", re.I)
AMERICAN = re.compile(r"\b(color|favor|jewelry|center|organiz\w+|realiz\w+|gray|check(?=s? payment)|program\b|catalog\b)\b", re.I)
CONTRACTION = re.compile(r"\b\w+'(s|t|re|ve|ll|d|m)\b", re.I)
PASSIVE = re.compile(r"\b(is|are|was|were|be|been|being|gets|got)\s+(\w+ly\s+)?(\w+ed|made|done|set|sold|seen|known|given|taken|kept|held|built|worn|paid)\b", re.I)


def syllables(word):
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups) - (1 if w.endswith("e") and len(groups) > 1 else 0)
    return max(1, n)


def measure(md):
    sents = sentences(md)
    lens = [len(words(s)) for s in sents] or [0]
    ws = [w for s in sents for w in words(s)]
    n = max(1, len(ws))
    syl = sum(syllables(w) for w in ws)
    paras = [p for p in re.split(r"\n\s*\n", re.sub(r"^#.*$", "", md, flags=re.M)) if p.strip()]
    return {
        "sentences": len(sents), "words": len(ws),
        "avg_sentence_words": round(statistics.mean(lens), 1),
        "sentence_words_stdev": round(statistics.pstdev(lens), 1),
        "short_sentence_pct": round(100 * sum(1 for x in lens if x <= 8) / max(1, len(lens)), 1),
        "question_pct": round(100 * sum(1 for s in sents if s.endswith("?")) / max(1, len(sents)), 1),
        "contractions_per_100w": round(100 * len(CONTRACTION.findall(" ".join(sents))) / n, 1),
        "you_per_100w": round(100 * sum(1 for w in ws if w.lower() in ("you", "your", "you're", "you'll")) / n, 1),
        "we_per_100w": round(100 * sum(1 for w in ws if w.lower() in ("we", "our", "we'd", "we'll", "we're", "us")) / n, 1),
        "passive_pct": round(100 * sum(1 for s in sents if PASSIVE.search(s)) / max(1, len(sents)), 1),
        "flesch_reading_ease": round(206.835 - 1.015 * (n / max(1, len(sents))) - 84.6 * (syl / n), 1),
        "sentences_per_paragraph": round(len(sents) / max(1, len(paras)), 1),
        "spelling": "British" if len(BRITISH.findall(md)) >= len(AMERICAN.findall(md)) else "American",
    }


def profile(samples):
    """samples: list of markdown strings -> one profile (measured on all samples together) + voice rules."""
    p = measure("\n\n".join(samples))
    p["banned_phrases"] = VOICE_BANNED
    p["rules"] = [
        f"Short sentences: aim for about {p['avg_sentence_words']} words on average, mixing very short ones ({p['short_sentence_pct']}% are 8 words or fewer).",
        f"Talk to the reader ('you' about {p['you_per_100w']} times per 100 words) and speak as the workshop ('we').",
        "Use contractions (it's, don't, we'd).",
        "Ask the reader a question now and then, then answer it straight away.",
        f"{p['spelling']} spelling.",
        "Plain words. No hype, no investment promises.",
    ]
    return p

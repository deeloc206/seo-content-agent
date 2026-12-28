from tools.brief import build_brief
from tools.carousel import caption, render, slides_from_post
from tools.check import check_draft
from tools.common import DATA
from tools.draft import ClaudeWriter, StubWriter, get_writer
from tools.topics import find_topics

GUEST = (DATA / "incoming" / "guest-draft-submariner-price.md").read_text()


def _brief():
    t = next(x for x in find_topics()["topics"] if x["type"] == "new_post")
    return build_brief(t)


def test_ai_tells_and_banned_phrases_are_flagged(facts, style):
    r = check_draft(GUEST, facts, style)
    tells = {f["match"] for f in r["flags"] if f["type"] == "ai_tell"}
    assert {"delve", "in today's fast-paced world", "timeless elegance", "look no further", "in conclusion"} <= tells
    assert {f["match"] for f in r["flags"] if f["type"] == "banned_phrase"} >= {"guaranteed to appreciate"}
    assert any(f["type"] == "passive" and f["sentence"] is None for f in r["flags"])   # 31% passive vs 11% in samples
    assert not r["ok_to_queue"]


def test_unverified_claims_are_flagged_and_sourced_ones_pass(facts, style):
    r = check_draft(GUEST, facts, style)
    claims = [f["text"] for f in r["flags"] if f["type"] == "unverified_claim"]
    assert any("300%" in s for s in claims)
    assert any("one million" in s for s in claims)
    assert any("most desirable" in s for s in claims)
    # the £11,400 median comes from facts.json (F6): not flagged
    assert not any("11,400" in s for s in claims)
    ok = check_draft("Our watchmakers rejected 1 in 9 watches offered in 2026.", [{"id": "X", "claim": "In 2026 our watchmakers rejected 1 in 9 watches offered."}], style)
    assert ok["blocking"] == 0


def test_agent_draft_follows_the_brief_and_passes_blocking_checks(facts, style):
    b = _brief()
    md = StubWriter().write(b)["markdown"]
    r = check_draft(md, facts, style, b["word_count_target"])
    assert r["blocking"] == 0
    for o in b["outline"]:
        assert f"## {o['h2']}" in md
    for link in b["internal_links"][:2]:
        assert f"]({link['url']})" in md
    assert all(img["alt"] in md for img in b["images"])
    assert b["primary_keyword"].split()[-1] in md.lower()[:400]  # main topic answered at the top
    assert len(b["title_tag"]) <= 60 and len(b["meta_description"]) <= 155


def test_claude_adapter_builds_request_without_sending(monkeypatch, style):
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network")))
    url, headers, body = ClaudeWriter(api_key="x").build_request(_brief(), style, "VOICE")
    assert url.endswith("/v1/messages") and body["model"] == "claude-opus-5-6"
    assert body["output_config"]["format"]["type"] == "json_schema" and "NEEDS SOURCE" in body["system"]
    assert isinstance(get_writer("stub"), StubWriter)


def test_carousel_slides_and_caption(tmp_path, brand):
    md = StubWriter().write(_brief())["markdown"]
    deck = slides_from_post(md)
    files = render(deck, tmp_path, "https://secondtick.example/blog/x")
    from PIL import Image
    assert len(files) == len(deck["points"]) + 2 and 3 <= len(deck["points"]) <= 5
    assert all(Image.open(f).size == (1080, 1350) for f in files)
    cap = caption(deck, brand, "buying used rolex")
    assert len(cap["hashtags"]) <= brand["max_hashtags"] and cap["length"] <= 2200
    assert "#rolex" in cap["hashtags"]


def test_style_profile_measures_the_samples(style):
    assert 7 <= style["avg_sentence_words"] <= 13          # short, direct sentences
    assert style["spelling"] == "British"
    assert style["contractions_per_100w"] > 2 and style["you_per_100w"] > 1
    assert "guaranteed to appreciate" in style["banned_phrases"]
    from tools.style import measure
    assert measure(GUEST)["passive_pct"] > style["passive_pct"] + 10

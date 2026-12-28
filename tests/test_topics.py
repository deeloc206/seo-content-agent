from tools.common import load_csv, load_posts
from tools.topics import aggregate_gsc, covered_by, expected_ctr, find_cannibalization, find_striking, find_topics, intent


def test_striking_distance_selects_positions_8_to_20_with_real_impressions(brand):
    gsc = aggregate_gsc(load_csv("gsc_queries.csv"))
    picked = {q["query"] for q in find_striking(gsc, brand, set())}
    assert {"fake rolex vs real", "rolex serial number lookup", "rolex service cost", "do watch papers matter"} <= picked
    assert "moonwatch history" not in picked            # position 24
    assert "submariner 16610 vs 14060" not in picked    # 90 impressions
    assert "watch servicing cost" not in picked          # position 7.8, already on page one
    assert "how to spot a fake rolex" not in picked      # position 2.4


def test_cannibalization_needs_two_pages_with_real_share(brand):
    gsc = aggregate_gsc(load_csv("gsc_queries.csv"))
    found = find_cannibalization(gsc, load_posts())
    assert [c["query"] for c in found] == ["rolex submariner price"]
    c = found[0]
    assert c["primary"] == "/blog/rolex-submariner-buying-guide" and c["secondary"] == ["/blog/rolex-as-an-investment"]
    # "full set watch meaning" also hits two URLs, but the second has 9% of impressions: not cannibalization
    assert "full set watch meaning" not in {x["query"] for x in found}


def test_scores_order_and_formula_are_consistent():
    r = find_topics()
    t = r["topics"]
    assert [x["score"] for x in t] == sorted((x["score"] for x in t), reverse=True)
    for x in t:
        c = x["components"]
        assert x["score"] == round(100 * (0.5 * c["demand"] + 0.25 * c["value"] + 0.25 * c["ease"])) or abs(
            x["score"] - 100 * (0.5 * c["demand"] + 0.25 * c["value"] + 0.25 * c["ease"])) <= 1
    by_kw = {x["keyword"]: x for x in t}
    assert t[0]["type"] == "fix_cannibalization"                       # fix the split page first
    assert by_kw["buying used rolex"]["type"] == "new_post"
    assert by_kw["used rolex for sale"]["type"] == "landing_page"      # transactional -> category page
    assert by_kw["tudor black bay 58 review"]["type"] == "new_post"    # ranks on a comparison page: different format
    assert by_kw["rolex datejust buying guide"]["type"] == "new_post"  # not covered by the Submariner guide
    assert "cheap replica rolex" not in by_kw and r["skipped"][0]["keyword"] == "cheap replica rolex"
    assert "tickertrade" not in by_kw                                  # competitor's brand name


def test_intent_and_coverage_rules(brand):
    assert intent("used rolex for sale", brand) == "transactional"
    assert intent("is it safe to buy a used rolex", brand) == "informational"
    assert intent("grand seiko vs rolex", brand) == "commercial"
    assert intent("second tick reviews", brand) == "navigational"
    posts = load_posts()
    assert covered_by("rolex submariner price", posts) == "/blog/rolex-submariner-buying-guide"
    assert covered_by("buying used rolex", posts) is None
    assert expected_ctr(3) > expected_ctr(8) > expected_ctr(15)

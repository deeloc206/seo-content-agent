import re

import pytest

from tools.backlinks import outreach_email, prospects
from tools.export import ExportRefused, export_post
from tools.haro import match
from tools.common import load_json
from tools.queue import Queue, TransitionError


def test_prospects_exclude_already_linking_paid_and_pbn_sites(brand):
    r = prospects()
    ok = [p["domain"] for p in r["accepted"]]
    ex = {p["domain"]: p["excluded"] for p in r["excluded"]}
    assert "timepiece-review.example" in ex and "already links to us" in ex["timepiece-review.example"]
    assert any("sells links" in x for x in ex["luxury-casino-tips.example"])
    assert any("network" in x for x in ex["link-network-hub.example"])
    assert any("outbound" in x for x in ex["best-watch-deals-2026.example"])
    assert set(ok).isdisjoint(ex)
    assert [p["score"] for p in r["accepted"]] == sorted((p["score"] for p in r["accepted"]), reverse=True)
    assert ok[0] in ("watchjournal-weekly.example", "horology-forum.example")
    e = outreach_email(r["accepted"][0], brand)
    body = e["body"].lower()
    assert "secondtick.example" in body and not re.search(r"\bpaid\b|payment|sponsor|link exchange|anchor text|\bfee\b", body)


def test_haro_deadline_requirement_and_relevance_filters(brand, facts):
    res = {r["id"]: r for r in match(load_json("haro_requests.json"), brand, facts, "2026-12-26T12:00:00+00:00")}
    assert res["q-104"]["reason"] == "deadline passed"
    assert "only 2.0 h left" in res["q-105"]["reason"]
    assert "certified financial adviser" in res["q-102"]["reason"]
    assert res["q-101"]["status"] == "draft" and res["q-101"]["area"] == "authentication"
    assert res["q-106"]["status"] == "draft" and res["q-106"]["area"] == "pre-owned market data"
    assert res["q-101"]["reply"]["words"] < 250
    # the same request a day later is past its deadline
    later = {r["id"]: r for r in match(load_json("haro_requests.json"), brand, facts, "2026-12-28T12:00:00+00:00")}
    assert later["q-101"]["status"] == "skipped"


def test_no_export_without_approval_and_agent_cannot_approve(tmp_path, facts, style):
    from tools.brief import build_brief
    from tools.draft import StubWriter
    from tools.topics import find_topics
    b = build_brief(next(x for x in find_topics()["topics"] if x["type"] == "new_post"))
    draft = tmp_path / "d.md"
    draft.write_text(StubWriter().write(b)["markdown"])
    q = Queue(tmp_path / "q.db")
    pid = q.add("post", b["h1"], b["slug"], {"draft_path": str(draft), "brief": b})
    with pytest.raises(ExportRefused):
        export_post(q, pid, tmp_path / "site", facts, style, "2026-12-26")
    assert not (tmp_path / "site").exists()
    with pytest.raises(TransitionError):
        q.set_status(pid, "approved", "agent")
    q.set_status(pid, "approved", "Maria (editor)")
    out = export_post(q, pid, tmp_path / "site", facts, style, "2026-12-26")
    assert out.endswith(f"src/routes/blog/{b['slug']}/+page.md")
    text = open(out).read()
    assert text.startswith("---\ntitle:") and "canonical:" in text and "\n# " not in text
    with pytest.raises(TransitionError):          # approved is final
        q.set_status(pid, "pending", "Maria (editor)")
    # a post whose draft gained a blocking flag after approval is still refused
    draft.write_text(draft.read_text() + "\n\nThis watch is guaranteed to appreciate.\n")
    with pytest.raises(ExportRefused):
        export_post(q, pid, tmp_path / "site2", facts, style, "2026-12-26")

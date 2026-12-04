import json

import pytest

from epf import links
from epf.data import DataError, _official


def test_collect_finds_sources_in_all_files():
    urls = links.collect(links.load_docs())
    assert "https://www.bpost.be/en/faq/how-are-import-costs-calculated" in urls
    yeu = urls["https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm"]
    assert len(yeu["where"]) == 27  # every country cites the VAT table
    assert urls["https://www.bpost.be/en/faq/how-are-import-costs-calculated"]["expect"] == [
        "21.5 euros", "40 euros"]
    assert all(u.startswith("https://") for u in urls)


def test_every_expect_belongs_to_an_official_source():
    for label, doc in links.load_docs():
        def walk(n):
            if isinstance(n, dict):
                if "expect" in n:
                    assert n.get("type") == "official", (label, n.get("url"))
                for v in n.values():
                    walk(v)
            elif isinstance(n, list):
                for v in n:
                    walk(v)
        walk(doc)


def test_page_text_handles_double_escaped_html():
    body = b"<p>21.5&amp;nbsp;euros<sup>(2)</sup></p><script>var x='7,50'</script>"
    t = links.page_text(body)
    assert "21.5 euros" in t
    assert "7,50" not in t


def test_validator_rejects_bad_expect():
    src = {"url": "https://x.eu", "type": "official", "checked": "2026-12-04"}
    _official(dict(src, expect=["€2"]), "ok")
    with pytest.raises(DataError):
        _official(dict(src, expect="€2"), "bad")
    with pytest.raises(DataError):
        _official(dict(src, expect=[""]), "bad")


def test_compare_flaky_then_down_then_recovered():
    u = "https://a.eu"
    st, ev = links.compare({}, u, {"ok": False, "error": "TimeoutError"}, "d1")
    assert ev == "flaky"
    st, ev = links.compare({u: st}, u, {"ok": False, "error": "TimeoutError"}, "d2")
    assert ev == "down" and st["fails"] == 2
    st, ev = links.compare({u: st}, u, {"ok": False, "error": "TimeoutError"}, "d3")
    assert ev == "still_down"
    st, ev = links.compare({u: st}, u, {"ok": True, "status": 200}, "d4")
    assert ev == "recovered" and st["fails"] == 0


def test_compare_blocked_is_silent_and_keeps_state():
    u = "https://a.eu"
    prev = {u: {"fails": 1, "sha256": "abc"}}
    st, ev = links.compare(prev, u, {"ok": False, "blocked": True, "status": 403}, "d")
    assert ev is None and st["fails"] == 1 and st["sha256"] == "abc" and st["blocked"]


def test_compare_pdf_changed():
    u = "https://a.eu/x.pdf"
    st, ev = links.compare({}, u, {"ok": True, "pdf": True, "sha256": "aaa"}, "d1")
    assert ev is None
    st, ev = links.compare({u: st}, u, {"ok": True, "pdf": True, "sha256": "bbb"}, "d2")
    assert ev == "pdf_changed" and st["changed"] == "d2"


def test_figure_missing_reported_once():
    u = "https://a.eu"
    st, ev = links.compare({}, u, {"ok": True, "missing": ["21.5 euros"]}, "d1")
    assert ev == "figure_missing"
    st, ev = links.compare({u: st}, u, {"ok": True, "missing": ["21.5 euros"]}, "d2")
    assert ev is None and st["missing"] == ["21.5 euros"]
    st, ev = links.compare({u: st}, u, {"ok": True, "missing": []}, "d3")
    assert ev is None and "missing" not in st


def test_run_writes_state_and_report(tmp_path):
    calls = []

    def fake(url, expect):
        calls.append(url)
        if "bpost" in url:
            return {"ok": True, "status": 200, "pdf": False, "missing": ["40 euros"]}
        return {"ok": True, "status": 200, "pdf": False, "missing": []}

    state_path = tmp_path / "links.json"
    state, events = links.run(fetcher=fake, state_path=state_path, today="2026-12-09", pause=0)
    assert len(calls) == len(set(calls)) == len(state) - 2  # two browser_only sources skipped
    assert [e["event"] for e in events] == ["figure_missing"]
    body = links.report(events, "2026-12-09")
    assert "`40 euros`" in body and "carriers:" in body
    assert json.loads(state_path.read_text())  # valid JSON
    # second run, nothing new to say
    _, events = links.run(fetcher=fake, state_path=state_path, today="2026-12-16", pause=0)
    assert events == [] and links.report(events, "x") == ""


def test_browser_only_sources_are_not_fetched(tmp_path):
    seen = []

    def fake(url, expect):
        seen.append(url)
        return {"ok": True, "status": 200, "pdf": False, "missing": []}

    state, events = links.run(fetcher=fake, state_path=tmp_path / "l.json", today="d", pause=0)
    dp = "https://www.deutschepost.de/de/hilfe-kundenservice/post-international/zollinformation/fragen-zu-kosten.html"
    assert dp not in seen and state[dp]["skipped"] == "browser_only"
    assert events == []

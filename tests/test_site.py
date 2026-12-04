import json
import xml.etree.ElementTree as ET

from epf import site

TODAY = "2026-12-04"


def test_site_data_has_27_countries_and_carriers():
    s = site.build_data(TODAY)
    assert len(s["countries"]) == 27
    assert {k["id"] for k in s["carriers"]} >= {"deutsche-post", "bpost", "an-post"}
    json.dumps(s)  # everything serialisable (dates as ISO strings)
    it = [c for c in s["countries"] if c["country"] == "IT"][0]
    assert it["national_fees"][0]["from"] == "2026-12-01"


def test_country_rows_today():
    rows = {r["country"]: r for r in site.country_rows(site.build_data(TODAY), TODAY)}
    assert rows["IT"]["national_fee_eur"] == 2
    assert rows["RO"]["national_fee_eur"] == 0 and "ended" in rows["RO"]["past_or_pending_fees"]
    assert rows["FR"]["national_fee_eur"] == 0
    assert "bpost" in rows["BE"]["carriers_with_published_fee"]
    # on a past date the Romanian fee was in force
    rows_oct = {r["country"]: r for r in site.country_rows(site.build_data(TODAY), "2026-10-01")}
    assert rows_oct["RO"]["national_fee_eur"] == 4.68
    csv = site.rows_csv(list(rows.values()))
    assert csv.splitlines()[0].startswith("country,name,coverage,vat_standard")


def test_events_first_run_then_change(tmp_path):
    s = site.build_data(TODAY)
    e, n = tmp_path / "e.json", tmp_path / "s.json"
    assert site.update_events(s, TODAY, e, n) == []
    assert site.update_events(s, "2026-12-05", e, n) == []
    snap = json.loads(n.read_text())
    snap["IT/fee:Contributo amministrativo sulle spedizioni di modico valore/from"] = "2026-10-01"
    del snap["IE/vat"]
    n.write_text(json.dumps(snap))
    ev = site.update_events(s, "2026-12-06", e, n)
    assert [(x["kind"], x["key"].split("/")[0]) for x in ev] == [("added", "IE"), ("changed", "IT")]
    assert ev[1]["old"] == "2026-10-01" and ev[1]["new"] == "2026-12-01"


def test_feed_is_valid_rss():
    ev = [{"date": "2026-12-06", "key": "IT/fee:x/from", "old": "2026-10-01", "new": "2026-12-01", "kind": "changed"},
          {"date": "2026-12-06", "key": "carrier:bpost/tiers", "old": None, "new": "21.5 up to 150 / 40", "kind": "added"}]
    root = ET.fromstring(site.render_feed(ev))
    items = root.findall("./channel/item")
    assert len(items) == 2
    assert "→" in items[1].find("title").text


def test_cases_fixture_matches_python_calculator():
    """calc_cases.json is what calc.js is tested against; it must match calc.py today.
    If this fails after changing the data or calc.py, run `python -m epf.site --cases`."""
    stored = json.loads(site.CASES.read_text(encoding="utf-8"))
    assert stored == site.make_cases()
    by_door = {c["expected"]["at_the_door"] for c in stored[-3:]}
    assert {"121.47", "22.65", "36.27"} == by_door


def test_build_writes_site(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "EVENTS", tmp_path / "events.json")
    monkeypatch.setattr(site, "SNAPSHOT", tmp_path / "snapshot.json")
    out = tmp_path / "_site"
    site.build(out, TODAY)
    for f in ("index.html", "app.js", "calc.js", "style.css", "site.json", "countries.json",
              "countries.csv", "feed.xml", "events.json"):
        assert (out / f).exists(), f
    html = (out / "index.html").read_text()
    assert "not customs advice" in html

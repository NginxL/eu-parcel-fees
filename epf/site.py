"""Build the static site: data for the browser, exports, change feed.

`python -m epf.site [out_dir]` validates the data and writes into out_dir (default `_site/`):
- `site.json`: everything the page and `calc.js` need (EU rules, 27 countries, carriers);
- `countries.json` and `countries.csv`: one row per country with what applies today;
- `feed.xml`: RSS of changes to amounts, dates and statuses, recorded in `data/events.json`
  by comparing with `data/snapshot.json`.

`python -m epf.site --cases` rewrites `tests/fixtures/calc_cases.json`, the cases that the
Python and JavaScript calculators must both reproduce.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import random
import shutil
from pathlib import Path
from xml.sax.saxutils import escape

from . import data
from .calc import Line, calculate
from .carriers import load_carriers_file

ROOT = data.ROOT
SITE_SRC = ROOT / "site"
EVENTS = ROOT / "data" / "events.json"
SNAPSHOT = ROOT / "data" / "snapshot.json"
CASES = ROOT / "tests" / "fixtures" / "calc_cases.json"
SITE_URL = "https://jesusborobia3.github.io/eu-parcel-fees/"


def _iso(v):
    return v.isoformat() if isinstance(v, dt.date) else v


def _jsonable(obj):
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(v) for v in obj]
    return _iso(obj)


def _active(f: dict, day: str) -> bool:
    if f.get("status") not in data.COUNTED:
        return False
    a, b = _iso(f.get("from")), _iso(f.get("to"))
    return (a is None or day >= a) and (b is None or day < b)


def build_data(today: str) -> dict:
    eu = data.load_eu()
    countries = data.load_countries()
    carriers = load_carriers_file()
    out_c = []
    for code in sorted(countries):
        c = countries[code]
        out_c.append(_jsonable({
            "country": code,
            "name": c["name"],
            "coverage": c["coverage"],
            "updated": c.get("updated"),
            "vat": c.get("vat") or {},
            "national_fees": c.get("national_fees") or [],
            "national_fees_note": c.get("national_fees_note"),
            "customs_source": (c.get("customs_source") or {}).get("url"),
            "unconfirmed": [{"claim": u["claim"], "source": u["source"]["url"]}
                            for u in c.get("unconfirmed") or []],
            "gaps": list(c.get("gaps") or []),
        }))
    return {
        "generated": today,
        "eu": _jsonable({"updated": eu.get("updated"),
                         "low_value_threshold_eur": eu["low_value_threshold_eur"],
                         "rules": eu["rules"]}),
        "countries": out_c,
        "carriers": _jsonable(carriers["carriers"]),
        "carriers_unconfirmed": _jsonable(carriers.get("unconfirmed") or []),
        "carriers_gaps": _jsonable(carriers.get("gaps") or []),
    }


def country_rows(site: dict, today: str) -> list[dict]:
    """One flat row per country: what applies on `today`."""
    by_country: dict[str, list[str]] = {}
    for k in site["carriers"]:
        by_country.setdefault(k["country"], []).append(k["name"])
    rows = []
    for c in site["countries"]:
        fees = [f for f in c["national_fees"] if _active(f, today)]
        rows.append({
            "country": c["country"],
            "name": c["name"],
            "coverage": c["coverage"],
            "vat_standard": c["vat"].get("standard"),
            "national_fee_eur": sum(f["amount_eur"] for f in fees) if fees else 0,
            "national_fee_name": "; ".join(f["name"] for f in fees),
            "national_fee_per": "; ".join(f["per"] for f in fees),
            "national_fee_source": "; ".join(f["source"]["url"] for f in fees),
            "past_or_pending_fees": "; ".join(
                f"{f['name']} ({f['status']}, {f.get('from') or '?'} to {f.get('to') or 'open'})"
                for f in c["national_fees"] if f not in fees),
            "carriers_with_published_fee": "; ".join(by_country.get(c["country"], [])),
            "unconfirmed": len(c["unconfirmed"]),
            "updated": c["updated"],
        })
    return rows


def rows_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


# ---- change feed -----------------------------------------------------------

def snapshot(site: dict) -> dict:
    """Flat key -> value of the fields worth an RSS item."""
    s = {}
    for r in site["eu"]["rules"]:
        for k in ("amount_eur", "from", "to"):
            s[f"EU/{r['id']}/{k}"] = r.get(k)
    for c in site["countries"]:
        s[f"{c['country']}/coverage"] = c["coverage"]
        s[f"{c['country']}/vat"] = c["vat"].get("standard")
        for f in c["national_fees"]:
            for k in ("amount_eur", "status", "from", "to"):
                s[f"{c['country']}/fee:{f['name']}/{k}"] = f.get(k)
    for k in site["carriers"]:
        s[f"carrier:{k['id']}/tiers"] = " / ".join(
            f"{t['amount_eur']}" + (f" up to {t['value_max_eur']}" if t.get("value_max_eur") is not None else "")
            for t in k["tiers"])
        for f in ("from", "to", "vat", "applies_if"):
            s[f"carrier:{k['id']}/{f}"] = k.get(f)
    return s


def diff(old: dict, new: dict, when: str) -> list[dict]:
    ev = []
    for key in sorted(set(old) | set(new)):
        if key not in old:
            ev.append({"date": when, "key": key, "old": None, "new": new[key], "kind": "added"})
        elif key not in new:
            ev.append({"date": when, "key": key, "old": old[key], "new": None, "kind": "removed"})
        elif old[key] != new[key]:
            ev.append({"date": when, "key": key, "old": old[key], "new": new[key], "kind": "changed"})
    return ev


def update_events(site: dict, today: str, events_path: Path | None = None,
                  snapshot_path: Path | None = None) -> list[dict]:
    events_path = events_path or EVENTS
    snapshot_path = snapshot_path or SNAPSHOT
    events = json.loads(events_path.read_text(encoding="utf-8")) if events_path.exists() else []
    new = snapshot(site)
    if snapshot_path.exists():
        events += diff(json.loads(snapshot_path.read_text(encoding="utf-8")), new, today)
    snapshot_path.write_text(json.dumps(new, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                             encoding="utf-8")
    events_path.write_text(json.dumps(events, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return events


def _title(e: dict) -> str:
    key = e["key"].replace("/", " · ")
    if e["kind"] == "added":
        return f"{key}: {e['new']} (new)"
    if e["kind"] == "removed":
        return f"{key}: removed (was {e['old']})"
    return f"{key}: {e['old']} → {e['new']}"


def render_feed(events: list[dict], limit: int = 100) -> str:
    items = []
    for e in reversed(events[-limit:]):
        pub = dt.datetime.fromisoformat(e["date"]).replace(tzinfo=dt.timezone.utc)
        anchor = e["key"].split("/")[0].lower()
        items.append(
            "<item>"
            f"<title>{escape(_title(e))}</title>"
            f"<link>{SITE_URL}#{escape(anchor)}</link>"
            f"<guid isPermaLink=\"false\">{escape(e['date'] + ' ' + e['key'] + ' ' + str(e['new']))}</guid>"
            f"<pubDate>{pub.strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>"
            "</item>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>'
            "<title>EU parcel fees: changes</title>"
            f"<link>{SITE_URL}</link>"
            "<description>Changes to EU and national fees on low-value parcels, VAT rates and carrier "
            "clearance fees, each with an official source.</description>"
            + "".join(items) + "</channel></rss>\n")


# ---- shared test cases for calc.py and calc.js -------------------------------

def make_cases(seed: int = 7, n: int = 60) -> list[dict]:
    """Deterministic cases computed with calc.py; calc.js must give the same numbers."""
    rnd = random.Random(seed)
    eu = data.load_eu()
    countries = data.load_countries()
    carriers = {c["id"]: c for c in load_carriers_file()["carriers"]}
    days = ["2026-06-01", "2026-08-01", "2026-11-15", "2026-12-04", "2026-02-10", "2028-08-01"]
    codes = ["IE", "IT", "RO", "FR", "BE", "DE", "NL", "PL"]
    cases = []
    for i in range(n):
        code = rnd.choice(codes)
        lines = []
        for _ in range(rnd.randint(1, 4)):
            ln = {"category": rnd.choice(["a", "b", "c", "d"]),
                  "value": round(rnd.uniform(1, 120), 2)}
            if rnd.random() < 0.2:
                ln["vat_rate"] = rnd.choice([0, 5.5, 9, 13.5])
            if rnd.random() < 0.5:
                ln["duty_rate"] = rnd.choice([0, 2.7, 12, 16.9])
            lines.append(ln)
        inp = {"country": code, "day": rnd.choice(days), "lines": lines,
               "transport": rnd.choice([0, 3.5, 5, 7, 12.99, 15])}
        own = [k for k in carriers.values() if k["country"] == code]
        if own and rnd.random() < 0.6:
            inp["carrier"] = rnd.choice(own)["id"]
        elif rnd.random() < 0.3:
            inp["carrier_fee"] = rnd.choice([5, 10, 12.5])
        cases.append({"input": inp, "expected": run_case(inp, eu, countries, carriers)})
    # the published worked examples, fixed
    cases += [
        {"input": {"country": "IE", "day": "2026-11-15", "transport": 15, "carrier_fee": 10,
                   "lines": [{"category": "jeans", "value": 150, "duty_rate": 12},
                             {"category": "runners", "value": 100, "duty_rate": 16.9}]}},
        {"input": {"country": "IE", "day": "2026-11-15", "transport": 5,
                   "lines": [{"category": "jumper", "value": 15}, {"category": "jumper", "value": 15},
                             {"category": "backpack", "value": 10}]}},
        {"input": {"country": "BE", "day": "2026-12-04", "transport": 0, "carrier": "bpost",
                   "lines": [{"category": "mug", "value": 20}]}},
    ]
    for c in cases[-3:]:
        c["expected"] = run_case(c["input"], eu, countries, carriers)
    return cases


def run_case(inp: dict, eu=None, countries=None, carriers=None) -> dict:
    eu = eu or data.load_eu()
    countries = countries or data.load_countries()
    carriers = carriers or {c["id"]: c for c in load_carriers_file()["carriers"]}
    r = calculate([Line(l["category"], l["value"], l.get("vat_rate"), l.get("duty_rate", 0))
                   for l in inp["lines"]],
                  transport=inp["transport"], country=countries[inp["country"]], eu=eu,
                  day=dt.date.fromisoformat(inp["day"]), carrier_fee=inp.get("carrier_fee", 0),
                  carrier=carriers[inp["carrier"]] if inp.get("carrier") else None)
    keys = ("intrinsic_value", "duty", "uhf", "national", "vat", "import_charges", "carrier_fee",
            "at_the_door")
    out = {k: str(getattr(r, k)) for k in keys}
    out["low_value"] = r.low_value
    return out


def build(out: Path, today: str | None = None) -> dict:
    today = today or dt.date.today().isoformat()
    site = build_data(today)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE_SRC, out)
    rows = country_rows(site, today)
    (out / "site.json").write_text(json.dumps(site, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "countries.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8")
    (out / "countries.csv").write_text(rows_csv(rows), encoding="utf-8")
    events = update_events(site, today)
    (out / "events.json").write_text(json.dumps(events[-50:], ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8")
    (out / "feed.xml").write_text(render_feed(events), encoding="utf-8")
    return site


if __name__ == "__main__":
    import sys

    if "--cases" in sys.argv:
        CASES.write_text(json.dumps(make_cases(), indent=1) + "\n", encoding="utf-8")
        print(f"wrote {CASES}")
    else:
        s = build(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "_site"))
        print(f"site built: {len(s['countries'])} countries, {len(s['carriers'])} carriers")

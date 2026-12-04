"""Standard VAT rates of the 27 from the European Commission's Your Europe table.

    python -m epf.vat page.html            # print the parsed rates
    python -m epf.vat page.html --write    # update vat.standard in every country file,
                                           # creating a skeleton file for missing countries

Download the page first (keep it outside the repo):
    curl -sSL -o /tmp/yer.html https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm
"""
from __future__ import annotations

import datetime as dt
import html
import re
import sys

import yaml

from .data import DATA, EU27

SOURCE_URL = "https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm"
CODE_FIX = {"EL": "GR"}  # the Commission writes EL for Greece

NAMES = {
    "AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "HR": "Croatia", "CY": "Cyprus",
    "CZ": "Czechia", "DK": "Denmark", "EE": "Estonia", "FI": "Finland", "FR": "France",
    "DE": "Germany", "GR": "Greece", "HU": "Hungary", "IE": "Ireland", "IT": "Italy",
    "LV": "Latvia", "LT": "Lithuania", "LU": "Luxembourg", "MT": "Malta", "NL": "Netherlands",
    "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SK": "Slovakia", "SI": "Slovenia",
    "ES": "Spain", "SE": "Sweden",
}


def _cells(row: str) -> list[str]:
    return [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
            for c in re.findall(r"<t[hd][^>]*>.*?</t[hd]>", row, re.S)]


def parse(page: str) -> tuple[dict[str, float], str | None]:
    """Return ({ISO: standard rate}, 'last checked' date as ISO or None)."""
    rates: dict[str, float] = {}
    for table in re.findall(r"<table.*?</table>", page, re.S):
        for row in re.findall(r"<tr.*?</tr>", table, re.S):
            c = _cells(row)
            if len(c) < 3 or not re.fullmatch(r"[A-Z]{2}", c[0]):
                continue
            code = CODE_FIX.get(c[0], c[0])
            try:
                rate = float(c[2].replace(",", "."))
            except ValueError:
                continue
            rates[code] = int(rate) if rate.is_integer() else rate
        if rates:
            break
    m = re.search(r"Last checked:\s*(\d{2})/(\d{2})/(\d{4})", page)
    checked = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
    return rates, checked


def check(rates: dict) -> None:
    missing = EU27 - set(rates)
    extra = set(rates) - EU27
    if missing or extra:
        raise ValueError(f"VAT table: missing {sorted(missing)}, unexpected {sorted(extra)}")


def write(rates: dict, page_checked: str | None, today: dt.date) -> list[str]:
    changed = []
    for code in sorted(EU27):
        p = DATA / "countries" / f"{code.lower()}.yaml"
        if p.exists():
            d = yaml.safe_load(p.read_text(encoding="utf-8"))
        else:
            d = {"country": code, "name": NAMES[code], "updated": today, "coverage": "skeleton",
                 "national_fees": [], "unconfirmed": [],
                 "gaps": ["National fees on low-value parcels not researched yet.",
                          "Carrier clearance fees."]}
        vat = d.get("vat") or {}
        if vat.get("standard") != rates[code] or not p.exists():
            changed.append(f"{code}: {vat.get('standard')} -> {rates[code]}")
            d["updated"] = today
        vat["standard"] = rates[code]
        vat["source"] = {"url": SOURCE_URL, "type": "official", "checked": today,
                         **({"page_last_checked": dt.date.fromisoformat(page_checked)} if page_checked else {})}
        vat.setdefault("note", "Reduced rates exist; pass the rate per item if yours is not the standard one.")
        d["vat"] = vat
        p.write_text(yaml.safe_dump(d, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")
    return changed


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    page = open(argv[0], encoding="utf-8", errors="replace").read()
    rates, checked = parse(page)
    check(rates)
    if "--write" in argv:
        for line in write(rates, checked, dt.datetime.now(dt.timezone.utc).date()):
            print(line)
    else:
        for k in sorted(rates):
            print(k, rates[k])
    print(f"page last checked: {checked}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

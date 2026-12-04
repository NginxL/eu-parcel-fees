"""National fees and the VAT table (piece 2)."""
import copy
import datetime as dt
import pathlib
from decimal import Decimal as D

import pytest

from epf import vat
from epf.calc import Line, calculate
from epf.data import EU27, DataError, load_countries, load_eu, validate_country

EU = load_eu()
C = load_countries()
FIX = pathlib.Path(__file__).parent / "fixtures" / "youreurope_vat.html"


def test_all_27_with_official_vat():
    assert set(C) == EU27
    for code, d in C.items():
        assert d["vat"]["standard"] >= 15, code  # EU minimum standard rate
        assert d["vat"]["source"]["type"] == "official"


def test_vat_parser_on_saved_page():
    rates, checked = vat.parse(FIX.read_text(encoding="utf-8"))
    vat.check(rates)
    assert checked == "2026-07-13"
    assert rates["GR"] == 24 and "EL" not in rates
    assert rates["FI"] == 25.5 and rates["HU"] == 27 and rates["LU"] == 17
    assert rates["RO"] == 21 and rates["EE"] == 24


def test_vat_check_rejects_incomplete_table():
    with pytest.raises(ValueError):
        vat.check({"DE": 19})


def test_repo_vat_matches_saved_page():
    rates, _ = vat.parse(FIX.read_text(encoding="utf-8"))
    assert {k: d["vat"]["standard"] for k, d in C.items()} == rates


# douane.gouv.fr "Petits colis : ce qui change" examples (duty + handling fee, VAT excluded)
@pytest.mark.parametrize("lines,total", [
    ([Line("t-shirt", 20)], "5.00"),
    ([Line("t-shirt", 20), Line("t-shirt", 20)], "5.00"),     # two identical T-shirts = one category
    ([Line("jouet", 15)], "5.00"),
    ([Line("t-shirt", 20), Line("jouet", 15)], "10.00"),
])
def test_douane_fr_examples(lines, total):
    r = calculate(lines, transport=0, country=C["FR"], eu=EU, day=dt.date(2026, 12, 1))
    assert r.duty + r.uhf == D(total)
    assert r.national == 0  # French national tax abrogated on 1 Jul 2026


def test_douane_fr_example_headphones_above_150():
    r = calculate([Line("casque", 250)], transport=0, country=C["FR"], eu=EU, day=dt.date(2026, 12, 1))
    assert not r.low_value and r.uhf == D("2.00") and r.duty == 0  # duty_rate not given: TEC applies


def test_fr_national_tax_counted_only_march_to_june():
    one = [Line("t-shirt", 20)]
    assert calculate(one, 0, C["FR"], EU, dt.date(2026, 4, 1)).national == D("2.00")
    assert calculate(one, 0, C["FR"], EU, dt.date(2026, 7, 1)).national == 0


def test_italy_contribution_from_1_december_per_parcel():
    two = [Line("t-shirt", 20), Line("toy", 15)]
    before = calculate(two, 5, C["IT"], EU, dt.date(2026, 11, 30))
    after = calculate(two, 5, C["IT"], EU, dt.date(2026, 12, 1))
    assert before.national == 0
    assert after.national == D("2.00")                    # per parcel, not per category
    assert after.import_charges - before.import_charges == D("2.00")  # kept out of the VAT base


def test_italy_contribution_not_above_150():
    r = calculate([Line("coat", 200, duty_rate=12)], 0, C["IT"], EU, dt.date(2026, 12, 2))
    assert r.national == 0


def test_romania_fee_ended_31_october():
    one = [Line("t-shirt", 20)]
    assert calculate(one, 0, C["RO"], EU, dt.date(2026, 10, 31)).national == D("4.68")
    assert calculate(one, 0, C["RO"], EU, dt.date(2026, 11, 1)).national == 0


def test_ended_fee_needs_end_date():
    d = copy.deepcopy(C["RO"])
    d["national_fees"][0]["to"] = None
    with pytest.raises(DataError):
        validate_country(d, "ro.yaml")


def test_local_amount_needs_fx():
    d = copy.deepcopy(C["RO"])
    del d["national_fees"][0]["fx"]
    with pytest.raises(DataError):
        validate_country(d, "ro.yaml")


def test_postponed_fee_never_counted():
    d = copy.deepcopy(C["IT"])
    d["national_fees"][0]["status"] = "postponed"
    r = calculate([Line("t-shirt", 20)], 0, d, EU, dt.date(2026, 12, 2))
    assert r.national == 0

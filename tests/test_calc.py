import datetime as dt
from decimal import Decimal as D

import pytest

from epf.calc import Line, calculate
from epf.data import load_countries, load_eu

EU = load_eu()
IE = load_countries()["IE"]
NOV = dt.date(2026, 11, 15)


# The four worked examples on revenue.ie "How the fee applies" (published 11 Nov 2026).

def test_revenue_example_1_above_150():
    r = calculate([Line("jeans", 150, duty_rate=12), Line("runners", 100, duty_rate=16.9)],
                  transport=15, country=IE, eu=EU, day=NOV, carrier_fee=10)
    assert not r.low_value
    assert r.duty == D("37.07")          # 18.90 + 18.17
    assert r.uhf == D("4.00")
    assert r.vat == D("70.40")
    assert r.import_charges == D("111.47")
    assert r.at_the_door == D("121.47")  # + €10 courier fee


def test_revenue_example_2_two_items_under_150():
    r = calculate([Line("t-shirt", 10), Line("notebook", 5)], transport=7,
                  country=IE, eu=EU, day=NOV, carrier_fee=10)
    assert r.low_value
    assert (r.duty, r.uhf, r.vat, r.import_charges) == (D("6.00"), D("4.00"), D("7.36"), D("17.36"))


def test_revenue_example_3_same_item_counts_once():
    r = calculate([Line("jumper", 15), Line("jumper", 15), Line("backpack", 10)], transport=5,
                  country=IE, eu=EU, day=NOV)
    assert (r.duty, r.uhf, r.vat, r.import_charges) == (D("6.00"), D("4.00"), D("12.65"), D("22.65"))


def test_revenue_example_4_zero_rated():
    r = calculate([Line("childrens-jumper", 30, vat_rate=0)], transport=10,
                  country=IE, eu=EU, day=NOV)
    assert (r.duty, r.uhf, r.vat, r.import_charges) == (D("3.00"), D("2.00"), D("0.00"), D("5.00"))


def test_before_uhf_only_flat_duty():
    r = calculate([Line("t-shirt", 10), Line("notebook", 5)], transport=7,
                  country=IE, eu=EU, day=dt.date(2026, 8, 1))
    assert r.duty == D("6.00") and r.uhf == D("0.00")
    assert r.vat == D("6.44")  # 23 % of 28


def test_before_july_2026_no_duty_under_150():
    r = calculate([Line("t-shirt", 10)], transport=5, country=IE, eu=EU, day=dt.date(2026, 6, 1))
    assert r.duty == D("0.00") and r.uhf == D("0.00")


def test_national_fee_per_parcel_and_status():
    c = dict(IE, national_fees=[
        {"name": "fee A", "amount_eur": 2, "per": "parcel", "applies_if": "intrinsic_value_le_threshold",
         "status": "in_force", "from": dt.date(2026, 1, 1), "to": None},
        {"name": "fee B", "amount_eur": 5, "per": "category", "applies_if": "always",
         "status": "postponed", "from": dt.date(2026, 1, 1), "to": None},
    ])
    r = calculate([Line("a", 10), Line("b", 10)], transport=0, country=c, eu=EU, day=NOV)
    assert r.national == D("2.00")


def test_no_lines():
    with pytest.raises(ValueError):
        calculate([], transport=0, country=IE, eu=EU, day=NOV)

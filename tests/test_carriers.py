"""Carrier clearance fees (piece 3)."""
import copy
import datetime as dt
from decimal import Decimal as D

import pytest

from epf.calc import Line, calculate
from epf.carriers import carrier_fee, load_carriers, load_carriers_file, validate_carriers
from epf.data import DataError, load_countries, load_eu

EU = load_eu()
C = load_countries()
K = load_carriers()
DEC4 = dt.date(2026, 12, 4)


def test_file_valid_and_official():
    d = load_carriers_file()
    assert {"deutsche-post", "bpost", "an-post"} <= set(K)
    for c in d["carriers"]:
        assert c["source"]["type"] == "official"
        assert c["source"]["url"].startswith("https://")
    for u in d["unconfirmed"]:
        assert u["source"]["type"] != "official"


def test_bpost_tiers_and_start():
    b = K["bpost"]
    assert carrier_fee(b, 150, DEC4, True) == D("21.5")
    assert carrier_fee(b, 150.01, DEC4, True) == D("40")
    assert carrier_fee(b, 20, dt.date(2025, 12, 31), True) == 0


def test_an_post_from_3_feb_2026():
    a = K["an-post"]
    assert carrier_fee(a, 20, dt.date(2026, 2, 2), True) == 0
    assert carrier_fee(a, 20, dt.date(2026, 2, 3), True) == D("6.95")
    assert carrier_fee(a, 20, DEC4, False) == 0


def test_bpost_fee_goes_into_vat_base():
    # one €20 item to Belgium: duty 3 + UHF 2; VAT 21 % on 20+3+2+21.50 = 46.50 -> 9.77
    r = calculate([Line("mug", 20)], 0, C["BE"], EU, DEC4, carrier=K["bpost"])
    assert (r.duty, r.uhf, r.vat) == (D("3.00"), D("2.00"), D("9.77"))
    assert r.carrier_fee == D("21.50")
    assert r.import_charges == D("14.77") and r.at_the_door == D("36.27")


def test_deutsche_post_vat_included_not_in_base():
    r = calculate([Line("mug", 20)], 0, C["DE"], EU, DEC4, carrier=K["deutsche-post"])
    assert r.vat == D("4.75") and r.import_charges == D("9.75")
    assert r.at_the_door == D("17.25")


def test_deutsche_post_nothing_due_no_fee():
    # before 1 Jul 2026, a zero-rated €10 item paid nothing, so no Auslagepauschale
    r = calculate([Line("book", 10, vat_rate=0)], 0, C["DE"], EU, dt.date(2026, 3, 1),
                  carrier=K["deutsche-post"])
    assert r.import_charges == 0 and r.carrier_fee == 0


def test_an_post_unknown_vat_adds_fee_only():
    r = calculate([Line("mug", 20)], 0, C["IE"], EU, DEC4, carrier=K["an-post"])
    assert r.vat == D("5.75") and r.at_the_door == D("17.70")


def test_correos_online_and_office_tiers():
    online = K["correos-online"]
    assert carrier_fee(online, 25, DEC4, True) == D("2.99")
    assert carrier_fee(online, 150, DEC4, True) == D("2.99")
    assert carrier_fee(online, 150.01, DEC4, True) == 0

    office = K["correos-office"]
    assert carrier_fee(office, 25, DEC4, True) == D("6.05")
    assert carrier_fee(office, 25.01, DEC4, True) == D("9.24")
    assert carrier_fee(office, 50.01, DEC4, True) == D("13.52")
    assert carrier_fee(office, 100.01, DEC4, True) == D("16.76")
    assert carrier_fee(office, 150, DEC4, True) == D("16.76")
    assert carrier_fee(office, 150.01, DEC4, True) == 0


def test_correos_published_price_includes_iva_and_is_not_added_to_vat_base():
    r = calculate([Line("mug", 20)], 0, C["ES"], EU, DEC4, carrier=K["correos-online"])
    assert r.vat == D("5.25")
    assert r.carrier_fee == D("2.99")
    assert r.import_charges == D("10.25") and r.at_the_door == D("13.24")


def test_not_both_fee_and_carrier():
    with pytest.raises(ValueError):
        calculate([Line("mug", 20)], 0, C["IE"], EU, DEC4, carrier_fee=1, carrier=K["an-post"])


def _base():
    return copy.deepcopy(load_carriers_file())


@pytest.mark.parametrize("mut", [
    lambda d: d["carriers"][0]["source"].update(type="press"),
    lambda d: d["carriers"][0].update(vat="maybe"),
    lambda d: d["carriers"][1]["tiers"].reverse(),
    lambda d: d["carriers"][1]["tiers"][-1].update(value_max_eur=500),
    lambda d: d["carriers"].append(dict(d["carriers"][0])),
    lambda d: d["carriers"][0].update(country="GB"),
])
def test_validator_rejects(mut):
    d = _base()
    mut(d)
    with pytest.raises(DataError):
        validate_carriers(d)

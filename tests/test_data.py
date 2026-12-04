import copy

import pytest

from epf.data import DataError, load_countries, load_eu, validate_country, validate_eu

GOOD = {
    "country": "IE", "name": "Ireland", "updated": "2026-12-04", "coverage": "partial",
    "vat": {"standard": 23, "source": {"url": "https://www.revenue.ie/x", "type": "official", "checked": "2026-12-04"}},
    "national_fees": [{"name": "x", "amount_eur": 2, "per": "parcel", "applies_if": "always",
                       "status": "in_force", "from": "2026-01-01",
                       "source": {"url": "https://www.revenue.ie/y", "type": "official", "checked": "2026-12-04"}}],
}


def test_repo_data_is_valid():
    assert load_eu()["rules"]
    assert "IE" in load_countries()


def test_good_country():
    validate_country(copy.deepcopy(GOOD))


@pytest.mark.parametrize("path,value", [
    (("country",), "UK"),
    (("coverage",), "full"),
    (("vat", "standard"), 45),
    (("vat", "source", "type"), "consultancy"),
    (("national_fees", 0, "per"), "kg"),
    (("national_fees", 0, "status"), "rumour"),
    (("national_fees", 0, "source", "url"), "http://insecure"),
    (("national_fees", 0, "source", "type"), "blog"),
])
def test_bad_country(path, value):
    d = copy.deepcopy(GOOD)
    t = d
    for k in path[:-1]:
        t = t[k]
    t[path[-1]] = value
    with pytest.raises(DataError):
        validate_country(d)


def test_wrong_filename():
    with pytest.raises(DataError):
        validate_country(copy.deepcopy(GOOD), "fr.yaml")


def test_eu_rule_needs_official_source():
    eu = load_eu()
    eu["rules"][0]["sources"][0]["type"] = "blog"
    with pytest.raises(DataError):
        validate_eu(eu)

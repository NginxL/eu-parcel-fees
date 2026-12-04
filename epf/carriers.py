"""Carrier clearance fees: what the delivering carrier adds on top of import charges.

Only fees the carrier publishes on its own site go in `data/carriers.yaml`.
Run `python -m epf.carriers` to validate the file.
"""
from __future__ import annotations

import datetime as dt
import sys
from decimal import Decimal

import yaml

from .data import DATA, EU27, DataError, _date, _official

VAT_MODES = {
    "included",            # published price already includes VAT
    "exempt_in_vat_base",  # no VAT on the fee itself, but it is added to the import VAT base
    "plus_vat",            # VAT is charged on top of the published amount
    "unknown",             # the carrier's page does not say
}
APPLIES = {"always", "import_charges_due"}


def validate_carriers(d: dict) -> dict:
    ids = set()
    for i, c in enumerate(d.get("carriers") or []):
        w = f"carriers[{i}]"
        if not c.get("id") or c["id"] in ids:
            raise DataError(f"{w}: missing or duplicate id")
        ids.add(c["id"])
        if c.get("country") not in EU27:
            raise DataError(f"{w}: country must be the EU27 country where the carrier delivers")
        if c.get("vat") not in VAT_MODES:
            raise DataError(f"{w}: vat must be one of {sorted(VAT_MODES)}")
        if c.get("applies_if") not in APPLIES:
            raise DataError(f"{w}: applies_if must be one of {sorted(APPLIES)}")
        c["from"] = _date(c.get("from"), w + ".from")
        c["to"] = _date(c.get("to"), w + ".to")
        tiers = c.get("tiers") or []
        if not tiers:
            raise DataError(f"{w}: at least one tier")
        last = -1.0
        for j, t in enumerate(tiers):
            tw = f"{w}.tiers[{j}]"
            if not isinstance(t.get("amount_eur"), (int, float)) or t["amount_eur"] < 0:
                raise DataError(f"{tw}: amount_eur must be a number >= 0")
            mx = t.get("value_max_eur")
            if mx is not None:
                if not isinstance(mx, (int, float)) or mx <= last:
                    raise DataError(f"{tw}: value_max_eur must grow from tier to tier")
                last = float(mx)
            elif j != len(tiers) - 1:
                raise DataError(f"{tw}: only the last tier can be open-ended")
        if tiers[-1].get("value_max_eur") is not None:
            raise DataError(f"{w}: the last tier must be open-ended (no value_max_eur)")
        _official(c.get("source"), w + ".source")
    for i, u in enumerate(d.get("unconfirmed") or []):
        if not u.get("claim") or not str((u.get("source") or {}).get("url", "")).startswith("https://"):
            raise DataError(f"unconfirmed[{i}]: claim and source url required")
    return d


def load_carriers() -> dict[str, dict]:
    d = validate_carriers(yaml.safe_load((DATA / "carriers.yaml").read_text(encoding="utf-8")))
    return {c["id"]: c for c in d["carriers"]}


def load_carriers_file() -> dict:
    return validate_carriers(yaml.safe_load((DATA / "carriers.yaml").read_text(encoding="utf-8")))


def carrier_fee(carrier: dict, intrinsic_value, day: dt.date, charges_due: bool) -> Decimal:
    """Fee for one parcel. Returns 0 when the fee is not in force or does not apply."""
    start, end = carrier.get("from"), carrier.get("to")
    if (start and day < start) or (end and day >= end):
        return Decimal(0)
    if carrier["applies_if"] == "import_charges_due" and not charges_due:
        return Decimal(0)
    v = Decimal(str(intrinsic_value))
    for t in carrier["tiers"]:
        mx = t.get("value_max_eur")
        if mx is None or v <= Decimal(str(mx)):
            return Decimal(str(t["amount_eur"]))
    raise AssertionError("unreachable: the last tier is open-ended")


def main() -> int:
    try:
        d = load_carriers_file()
    except DataError as e:
        print(f"ERROR {e}")
        return 1
    print(f"ok: {len(d['carriers'])} carriers, {len(d.get('unconfirmed') or [])} unconfirmed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

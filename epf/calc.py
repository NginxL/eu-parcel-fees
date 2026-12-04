"""What a B2C parcel from outside the EU pays on import.

Follows the worked examples on revenue.ie (Union Handling Fee pages):
- intrinsic value (goods only, no transport) <= threshold: flat duty per distinct category;
- above the threshold: normal duty rate per line on (line value + share of transport);
- UHF per distinct category whatever the value;
- VAT on goods + transport + duty + UHF (national fees are kept out of the VAT base);
- national fees count only between their from and to dates, whatever the status says today;
- the carrier's own clearance fee is outside import charges, but when the carrier says its fee is\n  added to the import VAT base (bpost), the VAT on it is counted in import VAT.
Transport is split equally between distinct lines, as in revenue.ie example 1.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from .data import COUNTED


def _d(x) -> Decimal:
    return Decimal(str(x))


def _r(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class Line:
    category: str            # tariff classification (HS heading) or any label for "same kind of item"
    value: float             # total value of this line in EUR (all units)
    vat_rate: float | None = None   # % ; None = country standard rate
    duty_rate: float = 0.0   # % ; only used above the low-value threshold


@dataclass
class Result:
    intrinsic_value: Decimal
    low_value: bool
    duty: Decimal
    uhf: Decimal
    national: Decimal
    vat: Decimal
    import_charges: Decimal
    carrier_fee: Decimal
    at_the_door: Decimal
    breakdown: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in self.__dict__.items()}


def _active(rule: dict, day: dt.date) -> bool:
    if rule.get("status") in {"postponed", "withdrawn"}:
        return False
    start, end = rule.get("from"), rule.get("to")
    return (start is None or day >= start) and (end is None or day < end)


def calculate(lines: list[Line], transport: float, country: dict, eu: dict,
              day: dt.date, carrier_fee: float = 0, carrier: dict | None = None) -> Result:
    """`carrier_fee` is a fee you already know (added as is, outside VAT).
    `carrier` is an entry of data/carriers.yaml; its fee is worked out from the tiers and,
    if the carrier says so, added to the import VAT base. Pass one or the other."""
    if carrier is not None and carrier_fee:
        raise ValueError("pass carrier_fee or carrier, not both")
    if not lines:
        raise ValueError("at least one line")
    # merge lines of the same category (two jumpers = one distinct item)
    merged: dict[str, Line] = {}
    for ln in lines:
        if ln.category in merged:
            m = merged[ln.category]
            m.value = float(_d(m.value) + _d(ln.value))
        else:
            merged[ln.category] = Line(ln.category, ln.value, ln.vat_rate, ln.duty_rate)
    cats = list(merged.values())
    n = len(cats)
    intrinsic = sum((_d(c.value) for c in cats), Decimal(0))
    low = intrinsic <= _d(eu["low_value_threshold_eur"])
    std_vat = (country.get("vat") or {}).get("standard")
    rules = {r["id"]: r for r in eu["rules"]}
    breakdown = []

    def applies(rule) -> bool:
        if not _active(rule, day):
            return False
        return rule["applies_if"] == "always" or low

    flat = rules.get("flat_duty")
    flat_on = flat is not None and applies(flat)
    uhf_rule = rules.get("union_handling_fee")
    uhf_on = uhf_rule is not None and applies(uhf_rule)
    share = _d(transport) / n

    duty_total = uhf_total = vat_total = Decimal(0)
    vat_by_rate: dict[Decimal, Decimal] = {}
    for c in cats:
        if flat_on:
            duty = _d(flat["amount_eur"])
        elif low:
            duty = Decimal(0)  # before 1 July 2026: duty exemption under €150
        else:
            duty = _r((_d(c.value) + share) * _d(c.duty_rate) / 100)
        uhf = _d(uhf_rule["amount_eur"]) if uhf_on else Decimal(0)
        rate = c.vat_rate if c.vat_rate is not None else std_vat
        if rate is None:
            raise ValueError(f"no VAT rate for {country.get('country')}: pass vat_rate per line")
        base = _d(c.value) + share + duty + uhf
        vat_by_rate[_d(rate)] = vat_by_rate.get(_d(rate), Decimal(0)) + base
        duty_total += duty
        uhf_total += uhf
        breakdown.append({"category": c.category, "value": str(_r(_d(c.value))),
                          "duty": str(duty), "uhf": str(uhf), "vat_base": str(_r(base)),
                          "vat_rate": str(rate)})

    national = Decimal(0)
    for f in country.get("national_fees") or []:
        if f.get("status") not in COUNTED or not _active(f, day):
            continue
        if f["applies_if"] == "intrinsic_value_le_threshold" and not low:
            continue
        amt = _d(f["amount_eur"]) * (n if f["per"] == "category" else 1)
        national += amt
        breakdown.append({"national_fee": f["name"], "amount": str(amt)})

    cf = _r(_d(carrier_fee))
    if carrier is not None:
        from .carriers import carrier_fee as _cfee
        due = bool(duty_total or uhf_total or national
                   or any(r and b for r, b in vat_by_rate.items()))
        cf = _r(_cfee(carrier, intrinsic, day, due))
        if cf and carrier["vat"] == "exempt_in_vat_base":
            if std_vat is None:
                raise ValueError(f"no standard VAT rate for {country.get('country')}")
            vat_by_rate[_d(std_vat)] = vat_by_rate.get(_d(std_vat), Decimal(0)) + cf
        breakdown.append({"carrier_fee": carrier["id"], "amount": str(cf), "vat": carrier["vat"]})

    for rate, base in vat_by_rate.items():
        vat_total += _r(base * rate / 100)

    charges = duty_total + uhf_total + national + vat_total
    return Result(_r(intrinsic), low, _r(duty_total), _r(uhf_total), _r(national),
                  _r(vat_total), _r(charges), cf, _r(charges + cf), breakdown)

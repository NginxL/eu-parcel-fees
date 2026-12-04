"""Load and validate the YAML data. Run `python -m epf.data` to check every file."""
from __future__ import annotations

import datetime as dt
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

PERS = {"parcel", "category"}
APPLIES = {"always", "intrinsic_value_le_threshold"}
STATUSES = {"in_force", "scheduled", "postponed", "withdrawn", "ended"}
COUNTED = {"in_force", "scheduled", "ended"}  # counted only between from and to
EU27 = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
    "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}


class DataError(ValueError):
    pass


def _date(v, where):
    if v is None:
        return None
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError as e:
        raise DataError(f"{where}: bad date {v!r}") from e


def _official(src, where):
    if not isinstance(src, dict) or not str(src.get("url", "")).startswith("https://"):
        raise DataError(f"{where}: source needs an https url")
    if src.get("type") != "official":
        raise DataError(f"{where}: figures need an official source (got {src.get('type')!r})")
    _date(src.get("checked"), where + ".checked")
    if src.get("checked") is None:
        raise DataError(f"{where}: source needs a checked date")
    exp = src.get("expect")
    if exp is not None and (not isinstance(exp, list) or not all(isinstance(s, str) and s for s in exp)):
        raise DataError(f"{where}: expect must be a list of non-empty strings found in the source")


def validate_eu(d: dict) -> dict:
    if not isinstance(d.get("low_value_threshold_eur"), (int, float)):
        raise DataError("eu: low_value_threshold_eur missing")
    ids = set()
    for i, r in enumerate(d.get("rules") or []):
        w = f"eu.rules[{i}]"
        if r.get("id") in ids or not r.get("id"):
            raise DataError(f"{w}: missing or duplicate id")
        ids.add(r["id"])
        if not isinstance(r.get("amount_eur"), (int, float)) or r["amount_eur"] < 0:
            raise DataError(f"{w}: amount_eur must be a number >= 0")
        if r.get("per") not in PERS:
            raise DataError(f"{w}: per must be one of {sorted(PERS)}")
        if r.get("applies_if") not in APPLIES:
            raise DataError(f"{w}: applies_if must be one of {sorted(APPLIES)}")
        r["from"] = _date(r.get("from"), w + ".from")
        r["to"] = _date(r.get("to"), w + ".to")
        if r["from"] is None:
            raise DataError(f"{w}: from is required")
        if not r.get("sources"):
            raise DataError(f"{w}: at least one source")
        for j, s in enumerate(r["sources"]):
            _official(s, f"{w}.sources[{j}]")
    return d


def validate_country(d: dict, fname: str = "?") -> dict:
    w = f"countries/{fname}"
    c = d.get("country")
    if c not in EU27:
        raise DataError(f"{w}: country must be an EU27 ISO code, got {c!r}")
    if fname != "?" and fname != c.lower() + ".yaml":
        raise DataError(f"{w}: file name must be {c.lower()}.yaml")
    if d.get("coverage") not in {"partial", "skeleton"}:
        raise DataError(f"{w}: coverage must be partial or skeleton")
    vat = d.get("vat") or {}
    if vat.get("standard") is not None:
        if not isinstance(vat["standard"], (int, float)) or not 0 <= vat["standard"] <= 30:
            raise DataError(f"{w}: vat.standard out of range")
        _official(vat.get("source"), w + ".vat.source")
    for i, f in enumerate(d.get("national_fees") or []):
        fw = f"{w}.national_fees[{i}]"
        if not f.get("name"):
            raise DataError(f"{fw}: name required")
        if not isinstance(f.get("amount_eur"), (int, float)):
            raise DataError(f"{fw}: amount_eur required (convert local currency and keep amount_local)")
        if f.get("per") not in PERS:
            raise DataError(f"{fw}: per must be one of {sorted(PERS)}")
        if f.get("applies_if") not in APPLIES:
            raise DataError(f"{fw}: applies_if must be one of {sorted(APPLIES)}")
        if f.get("status") not in STATUSES:
            raise DataError(f"{fw}: status must be one of {sorted(STATUSES)}")
        f["from"] = _date(f.get("from"), fw + ".from")
        f["to"] = _date(f.get("to"), fw + ".to")
        if f["status"] in COUNTED and f["from"] is None:
            raise DataError(f"{fw}: from is required for status {f['status']}")
        if f["status"] == "ended" and f["to"] is None:
            raise DataError(f"{fw}: an ended fee needs a to date")
        if "amount_local" in f and not (f.get("currency") and f.get("fx")):
            raise DataError(f"{fw}: amount_local needs currency and fx (rate and date used)")
        _official(f.get("source"), fw + ".source")
        for j, s in enumerate(f.get("sources_extra") or []):
            _official(s, f"{fw}.sources_extra[{j}]")
    for i, u in enumerate(d.get("unconfirmed") or []):
        if not u.get("claim") or not str((u.get("source") or {}).get("url", "")).startswith("https://"):
            raise DataError(f"{w}.unconfirmed[{i}]: claim and source url required")
    return d


def load_eu() -> dict:
    return validate_eu(yaml.safe_load((DATA / "eu.yaml").read_text(encoding="utf-8")))


def load_countries() -> dict[str, dict]:
    out = {}
    for p in sorted((DATA / "countries").glob("*.yaml")):
        d = validate_country(yaml.safe_load(p.read_text(encoding="utf-8")), p.name)
        out[d["country"]] = d
    return out


def main() -> int:
    try:
        eu = load_eu()
        cs = load_countries()
    except DataError as e:
        print(f"ERROR {e}")
        return 1
    print(f"ok: {len(eu['rules'])} EU rules, {len(cs)} countries")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Weekly source checker.

Collects every source URL in data/eu.yaml, data/countries/*.yaml and
data/carriers.yaml, fetches it and compares the result with data/links.json
from the previous run:

- a source that fails in two runs in a row is reported as ``down`` (one failure
  is only ``flaky``, so a slow server does not open an issue);
- a PDF whose SHA-256 changed is reported as ``pdf_changed``;
- an official source can list the strings that carry its figure under
  ``expect`` (for example ``expect: ["21,50"]``). If one of them is no longer
  in the page text, it is reported as ``figure_missing``: the amount or the
  date probably changed and the YAML must be checked again. HTML pages are not
  hashed, because they change every week for unrelated reasons;
- a source that answers again after being down is reported as ``recovered``;
- 401/403/429 are bot walls, not dead links: stored as ``blocked``, never reported;
- a source marked ``linkcheck: browser_only`` (the server times out on scripts)
  is not fetched at all.

Usage: python -m epf.links [--report report.md]
Exit code 0 always; the workflow reads the report.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STATE = DATA / "links.json"
UA = "eu-parcel-fees link checker (+https://github.com/jesusborobia3/eu-parcel-fees)"
TIMEOUT = 30
PAUSE = 1.0
BLOCKED = {401, 403, 429}


def load_docs(data_dir: Path = DATA) -> list[tuple[str, dict]]:
    """(label, parsed yaml) for every data file."""
    out = [("eu", yaml.safe_load((data_dir / "eu.yaml").read_text(encoding="utf-8")))]
    for p in sorted((data_dir / "countries").glob("*.yaml")):
        out.append((p.stem.upper(), yaml.safe_load(p.read_text(encoding="utf-8"))))
    out.append(("carriers", yaml.safe_load((data_dir / "carriers.yaml").read_text(encoding="utf-8"))))
    return out


def collect(docs: list[tuple[str, dict]]) -> dict[str, dict]:
    """Map each https URL to {where: [label:path], expect: [strings]}."""
    found: dict[str, dict] = {}

    def walk(node, path: str, label: str):
        if isinstance(node, dict):
            url = node.get("url")
            if isinstance(url, str) and url.startswith("https://"):
                e = found.setdefault(url, {"where": [], "expect": [], "browser_only": False})
                where = f"{label}:{path or 'root'}"
                if where not in e["where"]:
                    e["where"].append(where)
                if node.get("linkcheck") == "browser_only":
                    e["browser_only"] = True
                for s in node.get("expect") or []:
                    if str(s) not in e["expect"]:
                        e["expect"].append(str(s))
            for k, v in node.items():
                if k not in ("url", "expect", "linkcheck"):
                    walk(v, f"{path}.{k}" if path else k, label)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]", label)

    for label, d in docs:
        walk(d, "", label)
    return dict(sorted(found.items()))


def page_text(body: bytes) -> str:
    """Visible text of an HTML page, whitespace collapsed (good enough for `expect`)."""
    t = body.decode("utf-8", errors="replace")
    t = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = html.unescape(html.unescape(t)).replace("\xa0", " ")  # some CMSs escape twice
    return re.sub(r"\s+", " ", t)


def pdf_text(body: bytes) -> str:
    try:
        import io

        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        r = PdfReader(io.BytesIO(body))
        return re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in r.pages))
    except Exception:
        return ""


def fetch(url: str, expect: list[str] | None = None) -> dict:
    """GET the URL and return {ok, status, pdf, sha256?, missing?, error?}."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            body = r.read(30_000_000)
            ctype = (r.headers.get("Content-Type") or "").lower()
            pdf = "pdf" in ctype or body[:5] == b"%PDF-"
            out = {"ok": True, "status": r.status, "pdf": pdf}
            if pdf:
                out["sha256"] = hashlib.sha256(body).hexdigest()
            if expect:
                text = pdf_text(body) if pdf else page_text(body)
                if text:  # unreadable PDF: say nothing rather than a false alarm
                    out["missing"] = [s for s in expect if s not in text]
            return out
    except urllib.error.HTTPError as e:
        if e.code in BLOCKED:
            return {"ok": False, "blocked": True, "status": e.code, "pdf": False, "error": f"HTTP {e.code}"}
        return {"ok": False, "status": e.code, "pdf": False, "error": f"HTTP {e.code}"}
    except Exception as e:  # timeouts, DNS, TLS
        return {"ok": False, "status": None, "pdf": False, "error": type(e).__name__}


def compare(old: dict, url: str, res: dict, today: str) -> tuple[dict, str | None]:
    """Merge one result into the stored state and return (new_state, event or None)."""
    prev = old.get(url, {})
    st = {"checked": today, "status": res.get("status"), "pdf": res.get("pdf", False)}
    if res["ok"]:
        st["fails"] = 0
        st["sha256"] = res.get("sha256") or prev.get("sha256")
        if not st["sha256"]:
            del st["sha256"]
        if prev.get("changed"):
            st["changed"] = prev["changed"]
        missing = res.get("missing") or []
        if missing:
            st["missing"] = missing
        # Report a missing figure once, when it disappears (or the list changes).
        if missing and missing != prev.get("missing"):
            return st, "figure_missing"
        if res.get("pdf") and prev.get("sha256") and res.get("sha256") != prev.get("sha256"):
            st["changed"] = today
            return st, "pdf_changed"
        return st, ("recovered" if prev.get("fails", 0) >= 2 else None)
    if res.get("blocked"):
        st.update({k: prev[k] for k in ("fails", "sha256", "changed", "missing") if k in prev})
        st.setdefault("fails", 0)
        st["blocked"] = True
        return st, None
    st["fails"] = prev.get("fails", 0) + 1
    st["error"] = res.get("error")
    for k in ("sha256", "missing"):
        if prev.get(k):
            st[k] = prev[k]
    return st, ("down" if st["fails"] == 2 else ("still_down" if st["fails"] > 2 else "flaky"))


TITLES = {
    "figure_missing": "Figure no longer on the page (amount or date changed?)",
    "pdf_changed": "PDF changed",
    "down": "Source down twice in a row",
    "recovered": "Source back online",
}


def report(events: list[dict], today: str) -> str:
    """Markdown body for the issue. Empty string if there is nothing to act on."""
    act = [e for e in events if e["event"] in TITLES]
    if not act:
        return ""
    lines = [f"Weekly source check, {today}.", ""]
    for kind in TITLES:
        rows = [e for e in act if e["event"] == kind]
        if not rows:
            continue
        lines += [f"### {TITLES[kind]}", ""]
        for e in rows:
            extra = ""
            if e.get("missing"):
                extra = " (not found: " + ", ".join(f"`{s}`" for s in e["missing"]) + ")"
            elif e.get("error"):
                extra = f" ({e['error']})"
            lines.append(f"- {e['url']}{extra}: cited in {', '.join(e['where'])}")
        lines.append("")
    lines.append("Check the source, update the YAML (figure, dates, `checked`) and open a PR. "
                 "This is an automatic report; nobody is on call.")
    return "\n".join(lines) + "\n"


def run(fetcher=fetch, state_path: Path = STATE, today: str | None = None,
        pause: float = PAUSE, data_dir: Path = DATA):
    today = today or dt.date.today().isoformat()
    urls = collect(load_docs(data_dir))
    old = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    new, events = {}, []
    for i, (url, info) in enumerate(urls.items()):
        if i and pause:
            time.sleep(pause)
        if info.get("browser_only"):
            # The server only answers browsers (scripts get a timeout): not checked,
            # never reported. Someone has to look at it by hand.
            new[url] = {"checked": today, "skipped": "browser_only"}
            continue
        res = fetcher(url, info["expect"])
        st, ev = compare(old, url, res, today)
        new[url] = st
        if ev:
            events.append({"event": ev, "url": url, "where": info["where"],
                           "error": res.get("error"), "missing": res.get("missing")})
    state_path.write_text(json.dumps(new, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                          encoding="utf-8")
    return new, events


if __name__ == "__main__":
    out = None
    if "--report" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--report") + 1])
    today = dt.date.today().isoformat()
    state, events = run(today=today)
    body = report(events, today)
    ok = sum(1 for s in state.values() if s.get("fails", 0) == 0 and not s.get("blocked") and not s.get("skipped"))
    print(f"{ok}/{len(state)} sources answered; {len(events)} events")
    for e in events:
        level = "warning" if e["event"] in ("down", "pdf_changed", "still_down", "figure_missing") else "notice"
        print(f"::{level}::{e['event']}: {e['url']} ({', '.join(e['where'])})")
    if out:
        out.write_text(body, encoding="utf-8")

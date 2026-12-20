"""Fetch norway-regnskapsregisteret: Norwegian annual accounts (Regnskapsregisteret, Bronnoysund).

Open keyless API: https://data.brreg.no/regnskapsregisteret/regnskap/{orgnr} returns, for each filed year,
the structured profit and loss, balance sheet, accounting principles and audit flags (both SELSKAP and
KONSERN). There is no bulk file, so the crawl enumerates organisation numbers from the Enhetsregisteret API
(by organisation form and registration-month window, because that API caps a query at 10,000 results) and
asks for each one's accounts (404 = no accounts filed).

Output: regnskap/<form>.jsonl, one line {"orgnr":..., "regnskap":[...]} per entity that has accounts.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N entities of form ASA (listed companies) that have accounts
  limit=None -> every form in FORMS, month windows 1900..today (resumable via done_windows.txt)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

EH = "https://data.brreg.no/enhetsregisteret/api/enheter"
RR = "https://data.brreg.no/regnskapsregisteret/regnskap/"
FORMS = ["ASA", "AS", "SA", "BA", "DA", "ANS", "KS", "SE", "FLI", "STI", "SF", "ORGL", "NUF", "KF", "IKS"]


def _list(params, cap):
    out, page = [], 0
    while len(out) < cap and page < 10:
        d = http.get_json(EH, params=dict(params, size=1000, page=page))
        out += [e["organisasjonsnummer"] for e in (d.get("_embedded") or {}).get("enheter", [])]
        if page + 1 >= (d.get("page") or {}).get("totalPages", 0):
            break
        page += 1
    return out[:cap]


def _orgs(form, a, b):
    """Organisation numbers of one form registered between dates a and b (inclusive). The list API serves at
    most 10,000 results per query, so a window that reports more is split in halves (down to single days)."""
    params = {
        "organisasjonsform": form,
        "fraRegistreringsdatoEnhetsregisteret": a.isoformat(),
        "tilRegistreringsdatoEnhetsregisteret": b.isoformat(),
    }
    d = http.get_json(EH, params=dict(params, size=1000, page=0))
    total = (d.get("page") or {}).get("totalElements", 0)
    if total > 10000 and a < b:
        mid = a + (b - a) // 2
        return _orgs(form, a, mid) + _orgs(form, mid + dt.timedelta(days=1), b)
    out = [e["organisasjonsnummer"] for e in (d.get("_embedded") or {}).get("enheter", [])]
    for page in range(1, min(10, (total + 999) // 1000)):
        d = http.get_json(EH, params=dict(params, size=1000, page=page))
        out += [e["organisasjonsnummer"] for e in (d.get("_embedded") or {}).get("enheter", [])]
    return out


def _accounts(orgnr):
    try:
        return http.get_json(RR + orgnr)
    except http.FetchError as e:
        if e.status in (404, 204, 500):  # 500 happens for a few orgs with malformed filings
            return None
        raise


def _month_windows():
    d = dt.date.today().replace(day=1)
    while d.year >= 1900:
        nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield d, nxt
        d = (d - dt.timedelta(days=1)).replace(day=1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "regnskap").mkdir(parents=True, exist_ok=True)
    n = 0
    if limit is not None:
        dest = out_dir / "regnskap" / "ASA.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            for org in _orgs("ASA", dt.date(1900, 1, 1), dt.date.today()):
                rows = _accounts(org)
                if rows:
                    fh.write(json.dumps({"orgnr": org, "regnskap": rows}, ensure_ascii=False) + "\n")
                    n += 1
                    if n >= limit:
                        break
        return {"files": [str(dest)], "records": n, "notes": "%d listed companies with accounts" % n}
    done_f = out_dir / "done_windows.txt"
    done = set(done_f.read_text().split()) if done_f.exists() else set()
    for form in FORMS:
        dest = out_dir / "regnskap" / (form + ".jsonl")
        for a, b in _month_windows():
            key = "%s:%s" % (form, a.isoformat())
            if key in done:
                continue
            orgs = _orgs(form, a, b - dt.timedelta(days=1))
            lines = []
            for org in orgs:
                rows = _accounts(org)
                if rows:
                    lines.append(json.dumps({"orgnr": org, "regnskap": rows}, ensure_ascii=False) + "\n")
            with open(dest, "a", encoding="utf-8") as fh:  # one append per finished window keeps resume duplicate-free
                fh.writelines(lines)
            n += len(lines)
            done_f.open("a").write(key + "\n")
    return {
        "files": [str(p) for p in sorted((out_dir / "regnskap").glob("*.jsonl"))][:20],
        "records": n,
        "notes": "%d entities with accounts" % n,
    }

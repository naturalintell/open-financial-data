"""Fetch sec-8k-nonreliance-and-auditor-change-index: 8-K Item 4.02 (non-reliance / restatement) and Item 4.01 (auditor change) filings.

Uses the EDGAR full-text search backend (efts.sec.gov, the one behind https://www.sec.gov/edgar/search/) with the exact
Item headings as phrases:
  "Non-Reliance on Previously Issued Financial Statements"   Item 4.02 (a company concludes past statements cannot be relied on)
  "Changes in Registrant's Certifying Accountant"            Item 4.01 (auditor dismissed, resigned or engaged)
restricted to forms 8-K and 8-K/A, one jsonl file per month: out_dir/<item>/<YYYY-MM>.jsonl, one JSON line per hit
(accession, CIK, company, filing date, form, items, file name). The main document of each hit is then reachable at
https://www.sec.gov/Archives/edgar/data/<cik>/<accession without dashes>/<file>.

Needs OFD_CONTACT in .env (efts.sec.gov is sec.gov).  UNVERIFIED on this machine (no OFD_CONTACT): the request shape is
copied from the sibling source sec-edgar-full-text-search.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N hits for the newest month window
  limit=None -> every month from 2004-08 (Item 4.01/4.02 took effect Aug 2004) to today, resumable by month file
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://efts.sec.gov/LATEST/search-index"
PHRASES = {
    "item-4-02-nonreliance": '"Non-Reliance on Previously Issued Financial Statements"',
    "item-4-01-auditor-change": '"Changes in Registrant\'s Certifying Accountant"',
}
START = dt.date(2004, 8, 1)


def _months():
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= (START.year, START.month):
        first = dt.date(y, m, 1)
        last = dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.timedelta(days=1)
        yield first, min(last, today)
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)


def _harvest(phrase, first, last, fh, cap=None):
    n, offset = 0, 0
    while True:
        data = http.get_json(
            API,
            params={
                "q": phrase,
                "dateRange": "custom",
                "startdt": first.isoformat(),
                "enddt": last.isoformat(),
                "forms": "8-K,8-K/A",
                "from": offset,
            },
        )
        hits = (data.get("hits") or {}).get("hits") or []
        for h in hits:
            src = h.get("_source") or {}
            fh.write(json.dumps({"id": h.get("_id"), **src}, ensure_ascii=False) + "\n")
            n += 1
        offset += len(hits)
        total = ((data.get("hits") or {}).get("total") or {}).get("value", 0)
        if not hits or offset >= total or offset >= 10000 or (cap and n >= cap):
            return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, total = [], 0
    for first, last in _months():
        for name, phrase in PHRASES.items():
            dest = out_dir / name / ("%s.jsonl" % first.strftime("%Y-%m"))
            if dest.exists():
                files.append(str(dest))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")  # only a finished month gets the final name (resumable)
            with open(tmp, "w", encoding="utf-8") as fh:
                total += _harvest(phrase, first, last, fh, cap=limit)
            tmp.replace(dest)
            files.append(str(dest))
            if limit and total >= limit:
                return {"files": files, "records": total, "notes": "sample: %d hits" % total}
    return {"files": files[:20], "records": total, "notes": "%d hits in %d month files" % (total, len(files))}

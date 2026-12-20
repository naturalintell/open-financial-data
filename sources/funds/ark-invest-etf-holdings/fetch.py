"""Fetch ark-invest-etf-holdings: ARK Invest's daily full holdings CSV for each of its active ETFs.

ARK publishes one stable CSV per fund on its asset host (always the latest trading day):
  https://assets.ark-funds.com/fund-documents/funds-etf-csv/<FUND_NAME>_<TICKER>_HOLDINGS.csv
Columns: date, fund, company, ticker, cusip, shares, market value ($), weight (%).
Only the current day is served, so history is built by running this daily; every file is saved
under its own as-of date (taken from the first data row) and never overwritten.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N funds
  limit=None -> all funds, today's snapshot (re-run daily to accumulate history)
"""

import csv
import datetime as dt
import io
from pathlib import Path

from ofd import http

BASE = "https://assets.ark-funds.com/fund-documents/funds-etf-csv/%s_HOLDINGS.csv"
FUNDS = [
    ("ARKK", "ARK_INNOVATION_ETF_ARKK"),
    ("ARKW", "ARK_NEXT_GENERATION_INTERNET_ETF_ARKW"),
    ("ARKG", "ARK_GENOMIC_REVOLUTION_ETF_ARKG"),
    ("ARKF", "ARK_FINTECH_INNOVATION_ETF_ARKF"),
    ("ARKQ", "ARK_AUTONOMOUS_TECH._&_ROBOTICS_ETF_ARKQ"),
    ("ARKX", "ARK_SPACE_EXPLORATION_&_INNOVATION_ETF_ARKX"),
    ("PRNT", "THE_3D_PRINTING_ETF_PRNT"),
    ("IZRL", "ARK_ISRAEL_INNOVATIVE_TECHNOLOGY_ETF_IZRL"),
]


def _asof(text):
    rows = list(csv.reader(io.StringIO(text)))
    for r in rows[1:]:
        if r and r[0].count("/") == 2:
            m, d, y = r[0].split("/")
            return "%s-%02d-%02d" % (y, int(m), int(d)), sum(1 for x in rows[1:] if len(x) >= 6 and x[0].count("/") == 2)
    return dt.date.today().isoformat(), 0


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, skipped = [], 0, []
    for ticker, name in FUNDS[: (limit if limit else len(FUNDS))]:
        try:
            text = http.get_text(BASE % name)
        except http.FetchError as e:
            skipped.append("%s:%s" % (ticker, e.status))
            continue
        if not text.lower().startswith("date,fund"):
            skipped.append("%s:not-csv" % ticker)
            continue
        asof, n = _asof(text)
        dest = out_dir / ("%s_%s.csv" % (ticker, asof))
        if not dest.exists():
            dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
        records += n
    return {"files": files, "records": records, "notes": "skipped: %s" % (skipped or "none")}

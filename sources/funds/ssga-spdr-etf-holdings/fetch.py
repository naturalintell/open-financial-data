"""Fetch ssga-spdr-etf-holdings: State Street SPDR ETF daily holdings workbooks and fund-finder master data.

  1. Fund finder JSON (every US SPDR ETF: ticker, AUM, expense ratio, inception, document links):
     https://www.ssga.com/bin/v1/ssmp/fund/fundfinder?country=us&language=en&role=intermediary&product=etfs&ui=fund-finder
  2. Per fund daily holdings workbook (xlsx; header rows with fund name/ticker/as-of date, then
     Name, Identifier, SEDOL, Weight, Sector, Shares Held, Local Currency):
     https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-<ticker>.xlsx

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the fund-finder JSON plus the first N workbooks
  limit=None -> fund-finder JSON plus a workbook for every listed ETF (raw .xlsx kept; parsing needs
                an xlsx reader which the standard library lacks). Existing files are skipped.
"""

import json
import re
from pathlib import Path

from ofd import http

FINDER = "https://www.ssga.com/bin/v1/ssmp/fund/fundfinder"
HOLD = "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-%s.xlsx"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    j = http.get_json(FINDER, params={"country": "us", "language": "en", "role": "intermediary", "product": "etfs", "ui": "fund-finder"})
    funds = j["data"]["funds"]["etfs"]["datas"]
    (out_dir / "fundfinder.json").write_text(json.dumps(funds), encoding="utf-8")
    files, n, missing = [str(out_dir / "fundfinder.json")], 0, []
    for f in funds[: (limit if limit else len(funds))]:
        t = re.sub(r"[^A-Za-z0-9]", "", f.get("fundTicker", "")).lower()
        if not t:
            continue
        dest = out_dir / ("holdings-daily-%s.xlsx" % t)
        if not dest.exists():
            try:
                r = http.get(HOLD % t)
            except http.FetchError as e:
                missing.append("%s:%s" % (t, e.status))
                continue
            if not r.content[:2] == b"PK":
                missing.append("%s:not-xlsx" % t)
                continue
            dest.write_bytes(r.content)
        files.append(str(dest))
        n += 1
    return {
        "files": files[:30],
        "records": n,
        "notes": "%d ETFs in fund finder; %d workbooks saved; missing: %s" % (len(funds), n, missing[:15] or "none"),
    }

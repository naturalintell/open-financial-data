"""Fetch proshares-etf-holdings-nav: ProShares data-downloads page CSVs.

https://www.proshares.com/resources/data-downloads links four keyless CSVs on accounts.profunds.com:
  psdlyhld.csv        daily holdings of every ProShares ETF incl. swaps/futures (exposure value, market value)
  historical_nav.csv  full daily NAV, shares outstanding and AUM history for every fund (~53 MB)
  etf_performance.csv monthly/quarterly NAV and market returns
  etf_splits.csv      split history with pre/post CUSIPs
Holdings are today's snapshot only; the full run saves it under its as-of date so history accrues if re-run daily.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first ~N*300 bytes of each file (at least 30 KB)
  limit=None -> the four files in full
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://accounts.profunds.com/etfdata/%s.csv"
NAMES = ["psdlyhld", "historical_nav", "etf_performance", "etf_splits"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for name in NAMES:
        url = BASE % name
        if limit is not None:
            data = http.get(url, max_bytes=max(30000, limit * 300)).content
            dest = out_dir / (name + ".csv")
            dest.write_bytes(data)
        else:
            tmp = out_dir / (name + ".csv.part")
            http.download(url, tmp)
            data = tmp.read_bytes() if name == "psdlyhld" else b""
            dest = out_dir / (name + ".csv")
            if name == "psdlyhld":
                m = re.search(rb"AS OF (\d+)/(\d+)/(\d+)", data)
                if m:
                    dest = out_dir / (
                        "psdlyhld_%s-%s-%s.csv" % (m.group(3).decode(), m.group(1).decode().zfill(2), m.group(2).decode().zfill(2))
                    )
            tmp.replace(dest)
        files.append(str(dest))
        records += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": records, "notes": "4 CSVs from accounts.profunds.com"}

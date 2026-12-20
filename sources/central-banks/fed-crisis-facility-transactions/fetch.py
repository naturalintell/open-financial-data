"""Fetch fed-crisis-facility-transactions: Federal Reserve Board Dodd-Frank s.1103 transaction-level data (released 2010-12-01)
for the 2007-2010 crisis lending programmes (TAF, PDCF, TSLF, AMLF, CPFF, TALF, MMIFF, swap lines, MBS purchases, Bear Stearns/
Maiden Lane, AIG, BofA, Citi) plus the Discount Window data (released 2011-03-31).

Each programme page under /newsevents/reform_<prog>.htm links CSV files at /newsevents/files/<name>.csv (+ _definitions.csv).

fetch(out_dir, limit=None)
  limit=N    -> first N CSV files (data files before definitions), each capped at 2 MB
  limit=None -> every CSV and definitions file from every programme page (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
PAGES = ["mbs", "taf", "swaplines", "pdcf", "tslf", "amlf", "cpff", "talf", "mmiff", "bearstearns", "aig", "boa", "citi"]
LINK = re.compile(r'href="(/newsevents/files/[^"]+\.csv)"')
DW = BASE + "/regreform/discount-window.htm"


def _links():
    out, seen = [], set()
    pages = [BASE + "/newsevents/reform_%s.htm" % p for p in PAGES] + [DW]
    for url in pages:
        try:
            html = http.get_text(url)
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        pat = (
            r'href="((?:/newsevents|/regreform)/files/dw_data[^"]+\.xls)"'
            if url == DW
            else r'href="((?:/newsevents|/regreform)/[^"]+\.csv)"'
        )
        for m in re.findall(pat, html):
            if m not in seen:
                seen.add(m)
                out.append(m)
    # data files first so a sample holds real records; definitions last
    out.sort(key=lambda p: (1 if "_definitions" in p else 0, p))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = _links()
    files, rows, n = [], 0, 0
    for p in paths:
        if limit is not None and n >= limit:
            break
        dest = out_dir / p.strip("/").replace("/", "__")
        if not dest.exists():
            http.download(BASE + p, dest, max_bytes=2_000_000 if limit is not None else None)
        n += 1
        files.append(str(dest))
        rows += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "%d of %d csv files" % (n, len(paths))}

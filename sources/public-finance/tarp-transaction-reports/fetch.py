"""Fetch tarp-transaction-reports: US Treasury Office of Financial Stability TARP report archive.

The Treasury TARP pages list every periodic report as a static file under /system/files/:
  tarp-investment-program-transaction-reports  (investment transactions, xlsx + pdf snapshots)
  tarp-housing-transaction-reports             (HAMP and housing programme transactions)
  daily-tarp-reports                           (monthly/daily TARP updates)
  tarp-annual-retrospectives, citizens-report-on-tarp

Each listing page returns all links on one page (no pagination).

fetch(out_dir, limit=None)
  limit=N    -> the N newest files per page group are skipped; sample = first N spreadsheet/PDF links in page order
                (investment transactions first), each capped at 3 MB
  limit=None -> every linked xlsx/xls/csv/pdf (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://home.treasury.gov"
LIST = BASE + "/data/troubled-assets-relief-program/reports/"
GROUPS = [
    "tarp-investment-program-transaction-reports",
    "tarp-housing-transaction-reports",
    "daily-tarp-reports",
    "tarp-annual-retrospectives",
    "citizens-report-on-tarp",
]
LINK = re.compile(r'href="?(/system/files/[^\s">]+\.(?:xlsx|xls|csv|pdf))', re.I)


def _links():
    out, seen = [], set()
    for g in GROUPS:
        html = http.get_text(LIST + g)
        for m in LINK.findall(html):
            if "Fact-Sheet" in m or m in seen:
                continue
            seen.add(m)
            out.append((g, m))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if limit is not None:  # spreadsheets first so a sample holds tabular records
        links = [l for l in links if l[1].lower().endswith((".xlsx", ".xls", ".csv"))][:limit]
    files, n = [], 0
    for g, path in links:
        name = urllib.parse.unquote(path).split("/files/", 1)[1].replace("/", "__")
        dest = out_dir / g / name
        if not dest.exists():
            http.download(BASE + path, dest, max_bytes=3_000_000 if limit is not None else None)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d files of %d linked" % (n, len(_links()) if limit else n)}

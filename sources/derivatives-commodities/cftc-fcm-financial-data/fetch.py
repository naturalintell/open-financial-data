"""Fetch cftc-fcm-financial-data: CFTC Financial Data for Futures Commission Merchants (FCMs).

CFTC publishes a monthly workbook of the balance-sheet, net-capital, segregated-funds and customer-account figures
reported by every registered FCM (Form 1-FR-FCM data), with one Excel file per month back to 2003:
  https://www.cftc.gov/MarketReports/financialfcmdata/index.htm (current months, 2018 onward as .xlsx/.xls and PDFs)
  https://www.cftc.gov/MarketReports/financialfcmdata/HistoricalFCMReports/index.htm (older months)
The fetcher scrapes both pages for .xls/.xlsx links and downloads them. PDFs of the same month are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest workbooks
  limit=None -> every workbook linked from the two pages (about 250 files, 30 to 100 KB each, resumable)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGES = [
    "https://www.cftc.gov/MarketReports/financialfcmdata/index.htm",
    "https://www.cftc.gov/MarketReports/financialfcmdata/HistoricalFCMReports/index.htm",
]
HREF = re.compile(r'href="([^"]+\.xlsx?)"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls, seen = [], set()
    for page in PAGES:
        html = http.get_text(page, retries=3, timeout=90)
        for h in HREF.findall(html):
            u = urllib.parse.urljoin(page, h)
            if u not in seen:
                seen.add(u)
                urls.append(u)
    if limit:
        urls = urls[:limit]  # the page lists newest first
    files, nbytes = [], 0
    for u in urls:
        name = urllib.parse.unquote(u.rsplit("/", 1)[-1]).replace(" ", "_")
        folder = u.split("/files/")[1].split("/")[0] if "/files/20" in u else "legacy"
        dest = out_dir / ("%s__%s" % (folder, name) if folder != "legacy" else name)
        if not (dest.exists() and dest.stat().st_size > 0):
            http.download(u, dest, retries=3)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d workbooks, %d bytes" % (len(files), nbytes)}

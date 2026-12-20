"""Fetch eiopa-insurance-statistics: EIOPA Solvency II insurance statistics (solo and group, annual and quarterly).

EIOPA publishes quarterly-updated statistics derived from Solvency II supervisory reporting as one CSV and one
XLSX per topic and level:
  SA/SQ = solo undertakings annual/quarterly, GA/GQ = groups annual/quarterly
  *_Balance_Sheet, *_Own_Funds, *_Premiums_Claims_Expenses (+ SQ_Exposure, SA_LTG, SA_Cross_Border, FS_Indicators)
plus provisional releases, previous-release zips, the European Insurance Overview data workbook and accompanying notes.
The page is parsed for every file under /assets/insurance-statistics/ and /assets/insurance-overview-report/, so new
releases and new files are found automatically.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest-numbered CSV tables first (CSVs are the tidy long format)
  limit=None -> every file linked (CSV, XLSX, PDF notes, zips), resumable: existing files are skipped
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGE = "https://www.eiopa.europa.eu/tools-and-data/insurance-statistics_en"
LINK = re.compile(
    r'href="(https://www\.eiopa\.europa\.eu/assets/(?:insurance-statistics|insurance-overview-report)/[^"]+\.(?:csv|xlsx|zip|pdf))"', re.I
)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    urls = sorted(set(LINK.findall(html)))
    if not urls:
        raise RuntimeError("no EIOPA statistics files linked on %s; layout may have changed" % PAGE)
    # CSVs first: they are the tidy, machine-readable form of the same tables as the XLSX files.
    urls.sort(key=lambda u: (not u.lower().endswith(".csv"), u))
    if limit is not None:
        urls = urls[:limit]
    files, nbytes = [], 0
    for url in urls:
        parts = urllib.parse.urlparse(url).path.split("/assets/", 1)[1].split("/")
        dest = out_dir.joinpath(*[urllib.parse.unquote(p) for p in parts])
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes; records counts files" % (len(files), nbytes)}

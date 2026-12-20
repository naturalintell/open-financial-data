"""Fetch census-state-local-finance: Census Bureau Annual Survey of State and Local Government Finances.

Directory listings on www2.census.gov hold, per survey year, the Individual Unit File (one record per
state, county, municipality, township, special district and school district: revenue, expenditure,
debt and assets by item code) plus summary tables:
  https://www2.census.gov/programs-surveys/gov-finances/datasets/<yyyy>/   (1992-2018 and historical)
  https://www2.census.gov/programs-surveys/gov-finances/tables/<yyyy>/     (newer years)
  https://www2.census.gov/programs-surveys/gov-finances/datasets/historical/
This fetcher lists those directories and downloads every .zip, .xlsx, .xls, .txt, .csv and .pdf.

  limit=N    -> sample mode: the N newest zip files (individual unit files)
  limit=None -> every file in every listed directory (resumable: existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://www2.census.gov/programs-surveys/gov-finances/"
EXT = re.compile(r'href="([^"?/][^"]*\.(?:zip|xlsx?|txt|csv|pdf))"', re.I)


def _listing():
    dirs = ["%s%s/%d/" % (ROOT, kind, y) for y in range(2030, 1991, -1) for kind in ("tables", "datasets")]
    dirs.append(ROOT + "datasets/historical/")
    found = []
    for d in dirs:
        try:
            html = http.get_text(d, retries=1)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        for f in EXT.findall(html):
            if "/" not in f and not f.startswith("http"):
                found.append(d + f)
    seen, out = set(), []
    for u in found:
        key = u.lower()
        if key not in seen:  # some years list the same zip twice with different case
            seen.add(key)
            out.append(u)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = _listing()
    if limit is not None:
        urls = [u for u in urls if u.lower().endswith(".zip")][:limit]
    files, nbytes = [], 0
    for u in urls:
        rel = u[len(ROOT) :].replace("%20", "_")
        dest = out_dir / rel
        if not dest.exists():
            nbytes += http.download(u, dest, retries=2, resume=False)["bytes"]
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d files downloaded or present (%d bytes new)" % (len(files), nbytes)}

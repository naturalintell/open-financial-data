"""Fetch college-scorecard: US Department of Education College Scorecard institution and field-of-study data.

Per-institution, per-year tables (1996-97 onward, ~3,000+ columns of the newest years) covering
federal student loan debt, repayment and default rates, earnings after attendance, net price, admissions.
Links change with every release, so they are scraped from https://collegescorecard.ed.gov/data/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the newest MERGED institution-year CSV, read from inside the
                raw-data zip with HTTP Range requests (the 560 MB zip is not downloaded)
  limit=None -> the raw-data zip plus the Most-Recent-Cohorts zips, saved as-is (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

PAGE = "https://collegescorecard.ed.gov/data/"


def _links():
    html = http.get_text(PAGE)
    return sorted(set(re.findall(r'href="(https://ed-public-download\.scorecard\.network/downloads/[^"]+\.zip)"', html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if not links:
        raise http.FetchError("no download links found on " + PAGE)
    files = []
    if limit is None:
        for url in links:
            dest = out_dir / url.rsplit("/", 1)[-1]
            if not dest.exists():
                http.download(url, dest, timeout=900)
            files.append(str(dest))
        return {"files": files, "records": 0, "notes": "%d zips" % len(files)}
    raw = [u for u in links if "Raw_Data" in u][0]
    z = http.open_remote_zip(raw)
    merged = sorted(
        i.filename for i in z.infolist() if re.search(r"MERGED\d{4}_\d{2}_PP\.csv$", i.filename) and "__MACOSX" not in i.filename
    )
    member = merged[-1]
    dest = out_dir / (Path(member).stem + "_sample.csv")
    rows = 0
    with z.open(member) as src, open(dest, "w", encoding="utf-8", newline="") as fh:
        for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace", newline="")):
            if i > limit:
                break
            fh.write(line)
            rows += 1
    return {"files": [str(dest)], "records": max(rows - 1, 0), "notes": "head of %s" % member}

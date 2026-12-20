"""Fetch cms-medical-loss-ratio: CMS Medical Loss Ratio (MLR) Public Use Files, reporting years 2011-present.

Every year health insurers in the individual, small-group and large-group markets file MLR data with CMS:
premium revenue, claims, quality-improvement spend, taxes, fees, MLR numerator/denominator and rebates owed,
by issuer (HIOS ID), state and market. CMS posts each year as a zip of CSV/XLS "data files" on one page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest zips found on the MLR page
  limit=None -> every public use file zip listed on the page (resumable: existing files are skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGE = "https://www.cms.gov/marketplace/resources/data/medical-loss-ratio-data-systems-resources"
ZIP_RE = re.compile(r'href="([^"]*(?:mlr|public-use-file)[^"/]*\.zip)"', re.I)


def _year_key(url):
    """Sort key: reporting year or posting date embedded in the file name."""
    m = re.search(r"(20\d{2})(\d{4})?", url.rsplit("/", 1)[-1])
    return (int(m.group(1)), m.group(2) or "") if m else (0, "")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    urls = sorted({urllib.parse.urljoin(PAGE, u) for u in ZIP_RE.findall(html)}, key=_year_key, reverse=True)
    if not urls:
        raise RuntimeError("no MLR public use file zips found on %s; the page layout may have changed" % PAGE)
    if limit is not None:
        urls = urls[:limit]
    files, nbytes = [], 0
    for url in urls:
        dest = out_dir / url.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d zips, %d bytes; records counts files" % (len(files), nbytes)}

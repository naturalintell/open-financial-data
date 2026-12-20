"""Fetch eiopa-occupational-pensions-statistics: EIOPA statistics on EU/EEA occupational pension funds (IORPs).

Link discovery on https://www.eiopa.europa.eu/tools-and-data/occupational-pensions-statistics_en (re-read every run):
  /assets/occupational-pensions-statistics/PF_A_*.csv and PF_Q_*.csv  annual and quarterly country-level tables
        (basic information, balance sheet, contributions/benefits/transfers, expenses, exposures, members)
The .xlsx twins of each CSV are skipped (same content). The /document/download/<uuid> workbooks (historical
EU/EEA series, cross-border IORP appendix) are skipped too: that CMS endpoint returns 429 and truncates
responses; they are listed as leads.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N linked files
  limit=None -> every linked file (resumable: existing files skipped)
"""

import http.client as _hc
import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGE = "https://www.eiopa.europa.eu/tools-and-data/occupational-pensions-statistics_en"
HREF = re.compile(r'href="([^"#]+)"')


def _links():
    out, seen = [], set()
    for h in HREF.findall(http.get_text(PAGE)):
        h = h.replace("&amp;", "&")
        url = urllib.parse.urljoin(PAGE, h)
        low = url.lower()
        keep = "/assets/occupational-pensions-statistics/" in low and low.endswith(".csv")
        if keep and url not in seen:
            seen.add(url)
            out.append(url)
    return out


def _name(url):
    q = urllib.parse.urlparse(url)
    fn = urllib.parse.parse_qs(q.query).get("filename")
    return (fn[0] if fn else q.path.rsplit("/", 1)[1]).replace("/", "_")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for url in _links():
        if limit is not None and n >= limit:
            break
        dest = out_dir / _name(url)
        if not dest.exists():
            for attempt in range(4):  # the CMS downloads sometimes drop mid-stream; .part files resume
                try:
                    http.download(url, dest, timeout=300)
                    break
                except (_hc.IncompleteRead, ConnectionError, OSError):
                    if attempt == 3:
                        raise
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d files" % n}

"""Fetch apra-superannuation-statistics: APRA statistics on Australian superannuation (pension) funds.

Link discovery on three APRA statistics pages (re-read every run):
  https://www.apra.gov.au/annual-superannuation-bulletin           entity-level annual bulletin 2004-2025 (xlsx/csv)
  https://www.apra.gov.au/annual-fund-level-superannuation-statistics   fund-level annual statistics
  https://www.apra.gov.au/quarterly-superannuation-statistics     quarterly MySuper and performance statistics
Every linked .xlsx/.xls/.csv under /system/files is saved raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N linked files
  limit=None -> every linked file (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGES = [
    "https://www.apra.gov.au/annual-superannuation-bulletin",
    "https://www.apra.gov.au/annual-fund-level-superannuation-statistics",
    "https://www.apra.gov.au/quarterly-superannuation-statistics",
]
HREF = re.compile(r'href="([^"#]+\.(?:xlsx|xls|csv))"', re.I)


def _links():
    seen, out = set(), []
    for page in PAGES:
        for h in HREF.findall(http.get_text(page)):
            url = urllib.parse.urljoin(page, h.replace("&amp;", "&"))
            if "/system/files/" in url and url not in seen:
                seen.add(url)
                out.append(url)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for url in _links():
        if limit is not None and n >= limit:
            break
        name = urllib.parse.unquote(url.split("/system/files/", 1)[1]).replace("/", "__")
        dest = out_dir / name
        if not dest.exists():
            http.download(url, dest, timeout=300)
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d files" % n}

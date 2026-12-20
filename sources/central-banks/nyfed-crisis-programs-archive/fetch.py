"""Fetch nyfed-crisis-programs-archive: Federal Reserve Bank of New York pages and files for the 2008-2010 crisis facilities
(TALF, CPFF, PDCF, TSLF, TOP, AMLF, Maiden Lane I/II/III, Agency debt and MBS purchases, FX rates 1993-2008).

The Programs Archive (https://www.newyorkfed.org/markets/programs-archive) links programme pages; each links xlsx
historical-operations tables on markets.newyorkfed.org/static/ and PDFs (financial statements, agreements, term sheets) under
/medialibrary/. This fetcher collects every xlsx/xls/csv/pdf linked from the archive and programme pages (one level).

fetch(out_dir, limit=None)
  limit=N    -> the first N linked files, spreadsheets first, each capped at 5 MB
  limit=None -> every linked file (resumable: existing files are skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

ROOT = "https://www.newyorkfed.org"
PAGES = [
    "/markets/programs-archive",
    "/markets/talf",
    "/markets/maidenlane",
    "/markets/cpff.html",
    "/markets/pdcf",
    "/markets/tslf",
    "/markets/programs-archive/adnp",
    "/markets/programs-archive/large-scale-asset-purchases",
    "/markets/amlf",
    "/markets/mmiff",
    "/markets/swap-lines",
]
LINK = re.compile(r'href="([^"]+\.(?:xlsx|xls|csv|pdf))"', re.I)
KEEP = ("www.newyorkfed.org", "newyorkfed.org", "markets.newyorkfed.org")


def _links():
    out = []
    for p in PAGES:
        try:
            html = http.get_text(ROOT + p)
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        for u in LINK.findall(html):
            full = urllib.parse.urljoin(ROOT + p, u)
            if urllib.parse.urlparse(full).hostname in KEEP and full not in out:
                out.append(full)
    out.sort(key=lambda u: 0 if u.lower().endswith((".xlsx", ".xls", ".csv")) else 1)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    todo = links[:limit] if limit is not None else links
    files = []
    for u in todo:
        dest = out_dir / re.sub(r"[^A-Za-z0-9._-]+", "_", urllib.parse.unquote(u.split("//", 1)[1]))[-150:]
        if not dest.exists():
            http.download(u, dest, max_bytes=5_000_000 if limit is not None else None)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d of %d linked files" % (len(files), len(links))}

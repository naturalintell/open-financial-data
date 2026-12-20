"""Fetch fed-pandemic-facilities-documents: Federal Reserve Board documents for the 2020-2021 CARES Act emergency facilities
(PMCCF, SMCCF, TALF 2020, MLF, PPPLF, MMLF, CPFF, PDCF, Main Street Lending Program).

Each facility page on federalreserve.gov (pmccf.htm, smccf.htm, talf.htm, mlf.htm, ppplf.htm, mmlf.htm, cpff.htm, pdcf.htm and
/mainstreet) links term sheets, FAQs, monthly Section 13(3) reports to Congress (PDF), disclosures and any data files. This
fetcher collects every pdf/xlsx/csv linked from those pages on federalreserve.gov (one level).

fetch(out_dir, limit=None)
  limit=N    -> the first N linked files (spreadsheets and monthly reports first), each capped at 4 MB
  limit=None -> every linked file (resumable: existing files are skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

ROOT = "https://www.federalreserve.gov"
PAGES = [
    "/mainstreet",
    "/monetarypolicy/pmccf.htm",
    "/monetarypolicy/smccf.htm",
    "/monetarypolicy/talf.htm",
    "/monetarypolicy/mlf.htm",
    "/monetarypolicy/ppplf.htm",
    "/monetarypolicy/mmlf.htm",
    "/monetarypolicy/cpff.htm",
    "/monetarypolicy/pdcf.htm",
]
LINK = re.compile(r'href="([^"]+\.(?:xlsx|xls|csv|pdf))"', re.I)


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
            if urllib.parse.urlparse(full).hostname == "www.federalreserve.gov" and full not in out:
                out.append(full)
    out.sort(key=lambda u: (0 if u.lower().endswith((".xlsx", ".xls", ".csv")) else 1 if "/publications/files/" in u else 2, u))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    todo = links[:limit] if limit is not None else links
    files = []
    for u in todo:
        dest = out_dir / re.sub(r"[^A-Za-z0-9._-]+", "_", urllib.parse.unquote(u.split("federalreserve.gov/", 1)[1]))[-150:]
        if not dest.exists():
            http.download(u, dest, max_bytes=4_000_000 if limit is not None else None)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d of %d linked files" % (len(files), len(links))}

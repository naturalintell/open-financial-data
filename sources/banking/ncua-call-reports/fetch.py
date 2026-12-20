"""Fetch ncua-call-reports: NCUA Form 5300 credit union Call Report quarterly data.

NCUA publishes one zip per quarter (March, June, September, December). Each zip holds
tab/comma-separated tables (FOICU = institution info, FS220 and FS220A..FS220R = account
schedules, ACCTDESC* = account dictionary). The index page lists every zip back to 1994.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest N quarterly zips (use 1); also writes the first ~1 MB of the
                two largest members as plain text so the sample can be read
  limit=None -> every zip linked on the index page (1994 Q1 to latest), skipping existing files
"""

import re
import zipfile
from pathlib import Path

from ofd import http

INDEX = "https://ncua.gov/analysis/credit-union-corporate-call-report-data/quarterly-data"
BASE = "https://ncua.gov"


def _stamp(href):
    """Sort key: (year, month) from either URL convention (call-report-data-YYYY-MM.zip or QCRYYYYMM.zip)."""
    m = re.search(r"(\d{4})-(\d{2})\.zip$", href, re.I) or re.search(r"QCR(\d{4})(\d{2})\.zip$", href, re.I)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _links():
    html = http.get_text(INDEX)
    hrefs = sorted(set(re.findall(r'href="([^"]*/files/publications/[^"]*\.zip)"', html, re.I)))
    out = [(h, _stamp(h)) for h in hrefs]
    out = [(h, s) for h, s in out if s]  # drops the one-off 5300Data0613Final.zip
    out.sort(key=lambda x: x[1], reverse=True)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    total = len(links)
    if limit is not None:
        links = links[:limit]
    files = []
    for href, (y, m) in links:
        dest = out_dir / ("ncua_%04d_%02d.zip" % (y, m))
        if not dest.exists():
            http.download(BASE + href, dest)
        files.append(str(dest))
        if limit is not None:
            with zipfile.ZipFile(dest) as z:
                members = [n for n in z.namelist() if not n.endswith("/")]
                members.sort(key=lambda n: -z.getinfo(n).file_size)
                for n in members[:2]:
                    out = out_dir / ("ncua_%04d_%02d_sample_%s" % (y, m, re.sub(r"[^A-Za-z0-9._-]+", "_", n)))
                    with z.open(n) as src, open(out, "wb") as fh:
                        fh.write(src.read(1_000_000))
                    files.append(str(out))
    return {"files": files, "records": len(links), "notes": "records = quarterly zips; index page lists %d" % total}

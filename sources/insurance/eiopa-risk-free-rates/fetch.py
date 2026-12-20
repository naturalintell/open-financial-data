"""Fetch eiopa-risk-free-rates: monthly EIOPA risk-free interest rate term structures (Solvency II).

Each month-end EIOPA publishes a zip (EIOPA_RFR_YYYYMMDD.zip) of Excel workbooks with the risk-free curves for
about 30 currencies (with and without volatility adjustment, symmetric adjustment, country-specific VA),
plus parameter workbooks, technical documentation and calculation spreadsheets.

The page https://www.eiopa.europa.eu/tools-and-data/risk-free-interest-rate-term-structures_en links every
monthly zip from 2015 on; the links look like /document/download/<uuid>_en?filename=EIOPA_RFR_20231031.zip.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest monthly zips
  limit=None -> every monthly zip linked, plus the stand-alone parameter and documentation files (resumable)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGE = "https://www.eiopa.europa.eu/tools-and-data/risk-free-interest-rate-term-structures_en"
LINK = re.compile(r'href="(/document/download/[^"]+\?filename=[^"]+)"')
MONTHLY = re.compile(r"EIOPA_RFR_(\d{8})\.zip$")
EXTRA = re.compile(r"\.(xlsx|xlsm|xlsb|pdf|zip)$", re.I)  # everything that is not a standard monthly zip


def _links():
    html = http.get_text(PAGE)
    out = {}
    for href in LINK.findall(html):
        href = href.replace("&amp;", "&")
        name = urllib.parse.unquote(href.split("filename=", 1)[1])
        out[name] = urllib.parse.urljoin(PAGE, href)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    monthly = sorted((n for n in links if MONTHLY.search(n)), key=lambda n: MONTHLY.search(n).group(1), reverse=True)
    if not monthly:
        raise RuntimeError("no EIOPA_RFR_YYYYMMDD.zip links found on %s; layout may have changed" % PAGE)
    chosen = monthly if limit is None else monthly[:limit]
    if limit is None:
        chosen += sorted(n for n in links if EXTRA.search(n) and not MONTHLY.search(n))
    files, nbytes = [], 0
    for name in chosen:
        dest = out_dir / re.sub(r"[^A-Za-z0-9._ -]", "_", name)
        if not dest.exists():
            http.download(links[name], dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files, %d bytes; %d monthly zips linked; records counts files" % (len(files), nbytes, len(monthly)),
    }

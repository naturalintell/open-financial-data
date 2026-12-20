"""Fetch fed-e2-terms-of-business-lending: Federal Reserve E.2 Survey of Terms of Business Lending.

Quarterly survey of commercial and industrial loans: weighted-average effective rate, loan size, maturity,
spread over base rate, share secured and with commitments, by loan size and risk rating. Served by the Fed
Data Download Program as one zip with an SDMX-style XML data file.

fetch(out_dir, limit=None)
  limit = number of quarterly release documents (newest first); the data package is always fetched whole.
"""

import io
import re
import zipfile
from pathlib import Path

from ofd import http

URL = "https://www.federalreserve.gov/datadownload/Output.aspx"
RELEASE = "E2"
PAGE = "https://www.federalreserve.gov/releases/e2/default.htm"
PDF = "https://www.federalreserve.gov/releases/e2/%s/e2.pdf"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    r = http.get(URL, params={"rel": RELEASE, "filetype": "zip"})
    if not r.content.startswith(b"PK"):
        raise http.FetchError("Data Download Program did not return a zip", r.status, URL)
    dest = out_dir / (RELEASE + ".zip")
    dest.write_bytes(r.content)
    files = [str(dest)]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    series = 0
    for name in z.namelist():
        if name.lower().endswith(".xml"):
            data = z.read(name)
            (out_dir / name).write_bytes(data)
            files.append(str(out_dir / name))
            if name.endswith("_data.xml"):
                series = data.decode("utf-8", "replace").count(":Series ")
    # the quarterly releases (1997-2017) hold the survey text and tables; the data package may be retired with the DDP.
    # 1997-2012 are e2.pdf files, 2013-2017 are dated HTML subpages (default.htm).
    html = http.get_text(PAGE)
    docs = {}
    for st in re.findall(r'href="(\d{6})/e2\.pdf"', html):
        docs[st] = ("pdf", PDF % st)
    for st in re.findall(r'href="(?:/releases/e2/)?(\d{6})/default\.htm"', html):
        docs.setdefault(st, ("html", PAGE.replace("default.htm", st + "/default.htm")))
    stamps = sorted(docs, reverse=True)
    n = 0
    for st in stamps[: (limit if limit else len(stamps))]:
        kind, url = docs[st]
        dest = out_dir / ("e2_%s.%s" % (st, kind))
        if not dest.exists():
            http.download(url, dest, max_bytes=5_000_000)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": series, "notes": "%s package, %d series, %d release documents" % (RELEASE, series, n)}

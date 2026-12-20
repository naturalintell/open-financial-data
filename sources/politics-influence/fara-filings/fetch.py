"""Fetch fara-filings: Foreign Agents Registration Act registrants, foreign principals, short forms and filed documents.

Bulk CSV zips from the DOJ NSD eFile system (efile.fara.gov/bulk/zip/), plus the filed PDFs
(registration statements, supplemental statements, exhibits A/B, informational materials) that
the RegistrantDocs index points at.

  bulk/FARA_All_<Table>.csv.zip   Registrants, ForeignPrincipals, ShortForms, RegistrantDocs (kept as zips)
  csv/<Table>.csv                 the same tables extracted (first `limit` rows in sample mode)
  docs/<registrant>/<file>.pdf    filed documents, newest first

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the four zips, N rows of each table extracted, and the N newest PDFs
  limit=None -> the four zips fully extracted plus every PDF in the index (resumable)
"""

import csv
import io
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://efile.fara.gov/bulk/zip/FARA_All_%s.csv.zip"
TABLES = ["Registrants", "ForeignPrincipals", "ShortForms", "RegistrantDocs"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "bulk").mkdir(parents=True, exist_ok=True)
    (out_dir / "csv").mkdir(parents=True, exist_ok=True)
    files, rows, doc_urls = [], 0, []
    for t in TABLES:
        zp = out_dir / "bulk" / ("FARA_All_%s.csv.zip" % t)
        http.download(BASE % t, zp)
        with zipfile.ZipFile(zp) as z:
            name = z.namelist()[0]
            text = io.TextIOWrapper(z.open(name), encoding="utf-8-sig", errors="replace", newline="")
            dest = out_dir / "csv" / (t + ".csv")
            with open(dest, "w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                for i, row in enumerate(csv.reader(text)):
                    if limit is not None and i > limit:
                        break
                    w.writerow(row)
                    rows += 1
                    if t == "RegistrantDocs" and i > 0 and row and row[-1].startswith("http"):
                        doc_urls.append(row[-1])
        files.append(str(dest))
    pdfs = 0
    for url in doc_urls if limit is None else doc_urls[:limit]:
        dest = out_dir / "docs" / url.rsplit("/", 1)[-1]
        if not dest.exists():
            try:
                http.download(url, dest)
            except http.FetchError as e:
                if e.status in (403, 404):  # withdrawn / not publicly posted
                    continue
                raise
        pdfs += 1
        files.append(str(dest))
    return {"files": files[:20], "records": rows, "notes": "%d table rows, %d PDFs" % (rows, pdfs)}

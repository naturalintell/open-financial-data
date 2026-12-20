"""Fetch cfpb-credit-card-agreements: the CFPB credit card agreement database (quarterly archives).

Issuers must submit the credit card agreements they offer; the CFPB publishes one zip per quarter
(files.consumerfinance.gov/a/assets/bulk_agreements/YYYY_QN.zip, 2013 Q1 onward; no 2015 Q1-Q3),
each holding ~5,000 PDFs grouped by issuer folder (cardholder agreements, pricing addenda,
disclosures).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N PDFs from the newest quarter's zip, read through HTTP Range (the 2 GB zip is not downloaded)
  limit=None -> every quarterly zip, saved as-is (resumable; ~60 GB in total)
"""

import datetime as dt
from pathlib import Path

from ofd import http

URL = "https://files.consumerfinance.gov/a/assets/bulk_agreements/%d_Q%d.zip"
FIRST = (2013, 1)


def _quarters_newest_first():
    today = dt.date.today()
    y, q = today.year, (today.month - 1) // 3 + 1
    while (y, q) >= FIRST:
        yield y, q
        q -= 1
        if q == 0:
            y, q = y - 1, 4


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for y, q in _quarters_newest_first():
        url = URL % (y, q)
        try:
            if limit is None:
                dest = out_dir / ("%d_Q%d.zip" % (y, q))
                if not dest.exists():
                    http.download(url, dest, timeout=900)
                files.append(str(dest))
                n += 1
                continue
            z = http.open_remote_zip(url)
        except http.FetchError as e:
            if e.status in (403, 404):  # quarter not published (yet), or the 2015 gap
                continue
            raise
        pdfs = [i for i in z.infolist() if i.filename.lower().endswith(".pdf") and i.file_size < 2_000_000]
        step = max(len(pdfs) // limit, 1)  # spread the sample across issuers
        for info in pdfs[::step][:limit]:
            dest = out_dir / ("%d_Q%d" % (y, q)) / info.filename.split("/", 1)[-1]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(info))
            files.append(str(dest))
            n += 1
        break
    return {"files": files[:20], "records": n, "notes": "%d PDFs" % n if limit is not None else "%d quarterly zips" % n}

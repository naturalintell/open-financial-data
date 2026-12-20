"""Fetch fed-cra-performance-evaluations: Federal Reserve CRA ratings and public performance evaluations
(state member banks), 1995-present.

The Board's CRA Public Web app (federalreserve.gov/apps/CRAPubWeb) is a stateful ASP.NET search: POSTing an empty search
to /CRA/BankRatingResult stores the result set in the session, and /CRA/DownloadCSV then returns every rating row
(IDRSSD, bank, exam method, exam and public dates, overall and component ratings, MSA/state sub-ratings) in one file.
Each (RSSD, exam date) pair has a performance-evaluation PDF at /CRA/DownloadPDF/<RSSD>_<YYYYMMDD> (a few return 500
because no PDF is posted; those are skipped).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the ratings CSV plus the N newest evaluations' PDFs
  limit=None -> the CSV plus every available PDF (resumable: existing PDFs skipped)
"""

import csv
import io
import time
from pathlib import Path

from ofd import http

APP = "https://www.federalreserve.gov/apps/CRAPubWeb/CRA/"


def _req(session, url, data=None, tries=3):
    """Body of one request, None when the app answers 500/404/403 (no such page); other failures are retried."""
    for i in range(tries):
        time.sleep(0.25)
        try:
            return session.request(url, data=data, timeout=90, retries=0).content
        except http.FetchError as e:
            if e.status in (500, 404, 403):
                return None
            if i == tries - 1:
                raise
            time.sleep(2**i)
    return None


def _mdy(s):
    m, d, y = s.split("/")
    return y + m + d, y + m.zfill(2) + d.zfill(2)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    raw = None
    for attempt in range(4):  # the search session occasionally comes back empty; start a fresh session and retry
        session = http.Session()
        _req(session, APP + "BankRating")  # sets the session cookies
        body = _req(session, APP + "BankRatingResult", data={"SearchClick": "T", "NameID": "", "CRARating": "0"})
        if body and b"DownloadPDF" in body:
            raw = _req(session, APP + "DownloadCSV")
            if raw and raw.count(b"\n") > 100:
                break
        time.sleep(3 * (attempt + 1))
    if not raw:
        raise RuntimeError("DownloadCSV returned nothing; the CRA search session was not established")
    csv_path = out_dir / "cra_ratings.csv"
    csv_path.write_bytes(raw)
    text = raw.decode("utf-8-sig", errors="replace").lstrip()
    rows = list(csv.DictReader(io.StringIO(text)))
    keys, seen = [], set()
    for r in rows:
        try:
            rssd, ds = r["IDRSSD"].strip(), r["Exam Date"].strip()
            k = (rssd, ds.split("/")[2] + ds.split("/")[0].zfill(2) + ds.split("/")[1].zfill(2))
        except (KeyError, IndexError):
            continue
        if k not in seen:
            seen.add(k)
            keys.append(k)
    keys.sort(key=lambda k: k[1], reverse=True)
    files, n, missing = [str(csv_path)], 0, 0
    for rssd, ds in keys:
        if limit is not None and n >= limit:
            break
        dest = out_dir / "pdf" / ("%s_%s.pdf" % (rssd, ds))
        if not dest.exists():
            pdf = _req(session, APP + "DownloadPDF/%s_%s" % (rssd, ds))
            if not pdf or not pdf.startswith(b"%PDF"):
                missing += 1
                continue
            dest.write_bytes(pdf)
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d rating rows, %d distinct (RSSD, exam date) evaluations, %d PDFs fetched, %d without a PDF"
        % (len(rows), len(keys), n, missing),
    }

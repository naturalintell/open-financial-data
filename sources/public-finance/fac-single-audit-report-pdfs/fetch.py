"""Fetch fac-single-audit-report-pdfs: the audit report PDF behind every Federal Audit Clearinghouse submission.

Each single audit (US local governments, states, Indian tribes, universities, hospitals and nonprofits that spend
federal money) is filed as one PDF: auditor's opinion, audited financial statements with notes, schedule of
expenditures of federal awards, internal-control and compliance reports, findings, auditee's corrective action plan.

Route (keyless, no registration):
  1. The report ids come from the existing FAC bulk table
       https://app.fac.gov/dissemination/public-data/gsa/full/general.csv      (302 to a short-lived S3 link)
  2. For every report_id, GET https://app.fac.gov/dissemination/report/pdf/<report_id>
       which answers 302 to a 30-second signed S3 link for singleauditreport/<id>.pdf. Works for both the
       2016-2022 'CENSUS' ids and the 2023+ 'GSAFAC' ids.

  limit=N    -> sample mode: N report PDFs, spread over the whole of general.csv (about 4 evenly spaced 300 KB
                 ranges of the table, so the sample spans 2016 to the latest year)
  limit=None -> the whole table (downloaded once, resumable) and every PDF into pdf/<year>/<report_id>.pdf,
                 skipping files that already exist. About 420,000 PDFs: plan for days, not hours.
"""

import csv
import re
from pathlib import Path

from ofd import http

GENERAL = "https://app.fac.gov/dissemination/public-data/gsa/full/general.csv"
PDF = "https://app.fac.gov/dissemination/report/pdf/%s"
ID = re.compile(r"(?:^|\n)(20\d\d-\d\d-(?:GSAFAC|CENSUS)-\d+)")


def _sample_ids(n):
    """Ids from a few evenly spaced ranges of general.csv (rows are about 650 bytes)."""
    total = http.content_length(GENERAL)
    if not total:  # HEAD on the signed link can fail: probe a 1-byte range instead
        r = http.request(GENERAL, headers={"Range": "bytes=0-0"})
        total = int(r.headers.get("content-range", "bytes 0-0/0").split("/")[-1] or 0)
    if not total:
        raise http.FetchError("cannot size general.csv", None, GENERAL)
    spots = 4
    per = max(1, -(-n // spots))
    ids = []
    for k in range(spots):
        off = int(total * k / spots) + 1000
        r = http.request(GENERAL, headers={"Range": "bytes=%d-%d" % (off, off + 300000)})
        found = ID.findall(r.content.decode("utf-8", errors="replace"))
        step = max(1, len(found) // per)
        ids += found[::step][:per]
    return ids[:n]


def _all_ids(out_dir):
    dest = out_dir / "general.csv"
    if not dest.exists():
        http.download(GENERAL, dest, timeout=600, resume=False)
    csv.field_size_limit(1 << 28)
    with open(dest, newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            yield row["report_id"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ids = _sample_ids(limit) if limit is not None else _all_ids(out_dir)
    files, nbytes, got = [], 0, 0
    for rid in ids:
        year = rid[:4]
        dest = out_dir / "pdf" / year / (rid + ".pdf")
        if not dest.exists():
            try:
                info = http.download(PDF % rid, dest, resume=False, retries=2, timeout=180)
            except http.FetchError as e:
                if e.status == 404:  # withdrawn or not public
                    continue
                raise
            nbytes += info["bytes"]
        got += 1
        if len(files) < 20:
            files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d PDFs, %d bytes downloaded this run" % (got, nbytes)}

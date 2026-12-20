"""Fetch hmda-loan-application-register: the national HMDA loan/application register (LAR), 2018 onward.

Source: the FFIEC/CFPB national loan-level static files (Three Year, One Year and Snapshot datasets,
https://ffiec.cfpb.gov/data-publication/). Per year there is one zip of the public LAR (every mortgage application or origination in the country, ~99 fields: lender
LEI, census tract, loan amount, rate, DTI, credit-score type, action taken, denial reasons, race/sex of
applicant ...), plus the Transmittal Sheet zip (one row per reporting institution: name, LEI, agency,
respondent RSSD/tax id) and the MSA/MD name list. Files are served from files.ffiec.cfpb.gov; no key.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the newest published year's LAR CSV (same URL choice as a full run), read from inside the
                zip through HTTP Range requests (nothing else is downloaded)
  limit=None -> every year's LAR + transmittal sheet + MSA list zips, 2018..latest, most final vintage per
                year (resumable; existing files are skipped; ~7.7 GB compressed, ~53 GB of CSV)

The Data Browser API (https://ffiec.cfpb.gov/v2/data-browser-api/view/csv?years=YYYY&states=ST) serves the
same rows by filter, but sits behind an Akamai rule that rejects unidentified clients, so it is not used.
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

BASE = "https://files.ffiec.cfpb.gov/static-data/%s/%d/%s"
# Per year the register is published up to three times as it is corrected (each a full national file). Take the
# most final one that exists: Three Year, else One Year, else Snapshot, so a year is never downloaded twice.
VINTAGES = (
    ("three-year", "%d_public_%s_three_year_csv.zip"),
    ("one-year", "%d_public_%s_one_year_csv.zip"),
    ("snapshot", "%d_public_%s_csv.zip"),
)
KINDS = ("lar", "ts", "msamd")
FIRST_YEAR = 2018  # 2017 and earlier use the old format: see hmda-historic-lar-2007-2017


def _years():
    """Newest first. A year's first (snapshot) file appears in spring of the following year."""
    return list(range(dt.date.today().year, FIRST_YEAR - 1, -1))


def _url(kind, year):
    """URL of the most final published vintage of this file for the year, or None."""
    for folder, pattern in VINTAGES:
        url = BASE % (folder, year, pattern % (year, kind))
        try:
            if http.get(url, max_bytes=4).content.startswith(b"PK"):
                return url
        except http.FetchError as e:
            if e.status in (400, 403, 404):
                continue
            raise
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for y in _years():
        if limit is not None:
            url = _url("lar", y)
            if not url:
                continue
            z = http.open_remote_zip(url)
            member = z.infolist()[0]
            dest = out_dir / ("lar_%d_sample.csv" % y)
            with z.open(member) as src, open(dest, "w", encoding="utf-8", newline="") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace", newline="")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1
            return {
                "files": [str(dest)],
                "records": max(rows - 1, 0),
                "notes": "head of %s via Range (%s)" % (member.filename, url.split("/")[-3]),
            }
        for kind in KINDS:
            url = _url(kind, y)
            if not url:
                continue
            dest = out_dir / str(y) / url.rsplit("/", 1)[-1]
            if not dest.exists():
                http.download(url, dest, timeout=900)
            files.append(str(dest))
    if limit is not None:
        raise http.FetchError("no HMDA national dataset year returned data")
    return {"files": files[:20], "records": 0, "notes": "%d zips (LAR, transmittal sheet, MSA list)" % len(files)}

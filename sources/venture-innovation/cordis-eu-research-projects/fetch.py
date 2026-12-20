"""Fetch cordis-eu-research-projects: CORDIS (EU Community R&D Information Service) open data.

Per-framework-programme zips of CSV tables at https://cordis.europa.eu/data/ : FP4, FP5, FP6, FP7,
Horizon 2020, Horizon Europe projects (project, organization, euroSciVoc, topics, legalBasis, webLink),
plus project deliverables, publications and report summaries for H2020 and Horizon Europe.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: Horizon Europe project.csv and organization.csv (first N rows each) and
                reportSummaries.csv, read out of the remote zips with HTTP Range requests
  limit=None -> every zip below, saved as-is (about 1 GB, resumable)
"""

import io
from pathlib import Path

from ofd import http

BASE = "https://cordis.europa.eu/data/cordis-%s.zip"
ZIPS = [
    "HORIZONprojects-csv",
    "h2020projects-csv",
    "fp7projects-csv",
    "fp6projects-csv",
    "fp5projects-csv",
    "fp4projects-csv",
    "HORIZONprojectDeliverables-csv",
    "h2020projectDeliverables-csv",
    "HORIZONprojectPublications-csv",
    "h2020projectPublications-csv",
    "HORIZONreports-csv",
    "h2020reports-csv",
]
SAMPLE = [
    ("HORIZONprojects-csv", "project.csv"),
    ("HORIZONprojects-csv", "organization.csv"),
    ("HORIZONreports-csv", "reportSummaries.csv"),
]


def _head_of_member(zipname, member, rows, dest):
    z = http.open_remote_zip(BASE % zipname)
    target = next(i for i in z.infolist() if i.filename.endswith(member))
    n = 0
    with z.open(target) as src, open(dest, "w", encoding="utf-8", newline="") as out:
        # CSV rows can contain newlines inside quoted fields, so count rows by quote parity
        open_q = False
        for line in io.TextIOWrapper(src, encoding="utf-8", errors="replace", newline=""):
            out.write(line)
            open_q ^= line.count('"') % 2 == 1
            if not open_q:
                n += 1
                if n > rows:
                    break
    return max(0, n - 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    if limit is not None:
        for zipname, member in SAMPLE:
            dest = out_dir / ("%s_%s" % (zipname.split("-")[0], member))
            n = _head_of_member(zipname, member, limit, dest)
            files.append(str(dest))
            records += n
        return {"files": files, "records": records, "notes": "heads of 3 member CSVs from remote zips"}
    for name in ZIPS:
        dest = out_dir / ("cordis-%s.zip" % name)
        if not dest.exists():
            http.download(BASE % name, dest)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d zips" % len(files)}

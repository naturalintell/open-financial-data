"""Fetch sam-gov-exclusions: SAM.gov Exclusions (federal suspensions, debarments and other exclusions).

Keyless route. The SAM.gov Data Services page (https://sam.gov/data-services/Exclusions) is backed by a public file
service that needs no account or API key ("No additional access is required to download these files"):
  list    https://sam.gov/api/prod/fileextractservices/v1/api/listfiles?domain=Exclusions/Public V2&privacy=Public
  fetch   https://sam.gov/api/prod/fileextractservices/v1/api/download/<key>?privacy=Public   (302 to a signed S3 URL)
Folders:
  Exclusions/Public V2            daily zip (SAM_Exclusions_Public_Extract_V2_<yyddd>.ZIP, one CSV, all ACTIVE records,
                                  with UEI, about 170,000 rows, 12 MB zipped / 79 MB CSV); the last ~60 days are kept
  Exclusions/Public - Historical  semi-annual snapshots 2015-2026 (SAM_Exclusions_Public_Extract*_<yyyy>_<MON>_MODIFIED.ZIP)
The optional authenticated Exclusions API (api.sam.gov, needs a SAM_API_KEY, 10 requests a day without a role) is not
used: the public extract has the same records.

  limit=N    -> sample mode: the newest daily zip is downloaded to a temp file and about N rows are kept, taken at an
                even stride over the whole CSV so every classification (Individual, Firm, Vessel, Special Entity
                Designation) is represented; the temp zip is deleted
  limit=None -> newest daily zip plus every historical snapshot zip, kept as downloaded, resumable (existing skipped)
"""

import csv
import io
import urllib.parse
import zipfile
from pathlib import Path

from ofd import http

LIST = "https://sam.gov/api/prod/fileextractservices/v1/api/listfiles"
DOWNLOAD = "https://sam.gov/api/prod/fileextractservices/v1/api/download/"
DAILY = "Exclusions/Public V2"
HIST = "Exclusions/Public - Historical"


def _zips(domain):
    r = http.get_json(LIST, params={"domain": domain, "privacy": "Public"})
    keys = [x["key"] for x in r.get("_embedded", {}).get("customS3ObjectSummaryList", []) if x["key"].upper().endswith(".ZIP")]
    return keys


def _url(key):
    return DOWNLOAD + urllib.parse.quote(key) + "?privacy=Public"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    daily = sorted(_zips(DAILY))  # the Julian-date suffix sorts chronologically
    if not daily:
        raise http.FetchError("no daily exclusion extracts listed (file service layout changed?)", None, LIST)
    newest = daily[-1]
    files, records = [], 0
    if limit is not None:
        tmp = out_dir / "latest-daily.zip.tmp"
        http.download(_url(newest), tmp, resume=False)
        try:
            with zipfile.ZipFile(tmp) as z:
                member = z.namelist()[0]
                text = io.TextIOWrapper(z.open(member), encoding="utf-8", newline="")
                rows = list(csv.reader(text))
        finally:
            tmp.unlink()
        header, body = rows[0], rows[1:]
        step = max(1, len(body) // max(1, limit))
        dest = out_dir / "exclusions-sample.csv"
        with open(dest, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, quoting=csv.QUOTE_ALL)
            w.writerow(header)
            for r in body[::step][:limit]:
                w.writerow(r)
                records += 1
        return {
            "files": [str(dest)],
            "records": records,
            "notes": "%d of %d active records from %s at stride %d" % (records, len(body), newest.rsplit("/", 1)[1], step),
        }
    todo = [newest] + sorted(_zips(HIST), reverse=True)
    for key in todo:
        sub = "daily" if key.startswith(DAILY) else "historical"
        dest = out_dir / sub / key.rsplit("/", 1)[1]
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(_url(key), dest)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d zips (newest daily + %d historical snapshots)" % (len(files), len(files) - 1)}

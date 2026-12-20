"""Fetch nhtsa-fars-crss-crash-data: NHTSA Fatality Analysis Reporting System (FARS, 1975-) and Crash Report Sampling System (CRSS, 2016-).

Official yearly zips of CSV tables (ACCIDENT/CRASH, VEHICLE, PERSON, plus event, distract, damage, ... tables):
  https://static.nhtsa.gov/nhtsa/downloads/FARS/<year>/National/FARS<year>NationalCSV.zip   (every fatal crash in the US)
  https://static.nhtsa.gov/nhtsa/downloads/CRSS/<year>/CRSS<year>CSV.zip                   (probability sample of police-reported crashes)
The year range is probed with HEAD requests, so a new release is picked up without code changes.

fetch(out_dir, limit=None)
  limit=N    -> sample: the newest FARS zip read through HTTP Range; first ~N lines of ACCIDENT and PERSON members (no full download)
  limit=None -> every FARS and CRSS year zip, resumable
"""

import datetime
from pathlib import Path

from ofd import http

FARS = "https://static.nhtsa.gov/nhtsa/downloads/FARS/%d/National/FARS%dNationalCSV.zip"
CRSS = "https://static.nhtsa.gov/nhtsa/downloads/CRSS/%d/CRSS%dCSV.zip"


def urls():
    out, this = [], datetime.date.today().year
    for y in range(this, 1974, -1):
        out.append(("FARS", y, FARS % (y, y)))
        if y >= 2016:
            out.append(("CRSS", y, CRSS % (y, y)))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for kind, year, url in urls():
        if limit is not None and files:
            break
        if http.content_length(url) is None:  # year not published (yet)
            continue
        if limit is None:
            dest = out_dir / url.rsplit("/", 1)[-1]
            if not dest.exists():
                http.download(url, dest, timeout=600)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        for info in z.infolist():
            low = info.filename.lower()
            if low.endswith(("accident.csv", "person.csv")) or "crash.csv" in low:
                with z.open(info) as fh:
                    data = fh.read(limit * 300 + 4096)
                data = data[: data.rfind(b"\n") + 1]
                dest = out_dir / ("%s%d_%s" % (kind, year, Path(info.filename).name))
                dest.write_bytes(data)
                records += max(data.count(b"\n") - 1, 0)
                files.append(str(dest))
        notes.append("sample from %s %d" % (kind, year))
    return {"files": files, "records": records, "notes": "; ".join(notes) or "yearly zips"}

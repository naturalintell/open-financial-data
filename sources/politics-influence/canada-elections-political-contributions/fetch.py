"""Fetch canada-elections-political-contributions: Elections Canada political financing open data (contributions received).

Files (zip of one CSV each) under https://www.elections.ca/fin/oda/ :
  od_cntrbtn_de_e.zip            all political contributions 2004-present: candidates, parties, associations, leadership/nomination
                                 contestants; contributor name, city, province, postal code, amount, date (213 MB zip, 3.8 GB CSV)
  od_cntrbtn_audt_e.zip          the audited-returns subset of the same table (2.3 GB CSV) - skipped to avoid duplicates
  candidate_2000_2004_contributors_de_e.zip, candidate_pre_2000_contributors_e.zip,
  party_annual_2000-2004_contributors_e.zip, party_annual_1993-2000_contributors_e.zip   legacy files
Index page: https://www.elections.ca/content.aspx?section=fin&dir=oda&document=index&lang=e

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N KiB of the CSV inside od_cntrbtn_de_e.zip, read through HTTP Range (no full download)
  limit=None -> download the five zips above whole; resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://www.elections.ca/fin/oda/"
ZIPS = [
    "od_cntrbtn_de_e",
    "candidate_2000_2004_contributors_de_e",
    "candidate_pre_2000_contributors_e",
    "party_annual_2000-2004_contributors_e",
    "party_annual_1993-2000_contributors_e",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        z = http.open_remote_zip(BASE + ZIPS[0] + ".zip")
        name = z.namelist()[0]
        with z.open(name) as fh:
            raw = fh.read(limit * 1024)
        if b"\n" in raw:
            raw = raw[: raw.rindex(b"\n") + 1]
        dest = out_dir / ("sample_" + Path(name).name)
        dest.write_bytes(raw)
        return {
            "files": [str(dest)],
            "records": raw.count(b"\n") - 1,
            "notes": "head of %s (uncompressed %d bytes)" % (name, z.getinfo(name).file_size),
        }
    for z in ZIPS:
        dest = out_dir / (z + ".zip")
        if not dest.exists():
            http.download(BASE + z + ".zip", dest)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "records = zip files"}

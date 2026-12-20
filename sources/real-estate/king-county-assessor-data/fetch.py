"""Fetch king-county-assessor-data: King County (Washington, includes Seattle) Department of Assessments bulk data download.

Every table is one zip on aqua.kingcounty.gov/extranet/assessor/<Name>.zip holding one CSV (plus occasionally a layout
file): parcels, real property accounts, real property sales, residential and commercial buildings, apartment complexes,
condo complexes and units, permits, tax data, change history, review history, appraisal history, legal descriptions, lookups.
  limit=N    -> sample mode: first N data rows of the CSV in every zip, read through HTTP Range (no full download)
  limit=None -> every zip downloaded whole (about 1.2 GB compressed in total, resumable: existing zips are skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://aqua.kingcounty.gov/extranet/assessor/"
TABLES = [
    "Real Property Sales",
    "Parcel",
    "Real Property Account",
    "Residential Building",
    "Commercial Building",
    "Apartment Complex",
    "Condo Complex and Units",
    "Unit Breakdown",
    "Vacant Lot",
    "Accessory",
    "Legal",
    "Permit",
    "Home Improvement Applications",
    "Tax Data",
    "Review History",
    "Change History",
    "Real Property Appraisal History",
    "Lookup",
]


def url_for(name):
    return BASE + name.replace(" ", "%20") + ".zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for name in TABLES:
        url = url_for(name)
        slug = name.replace(" ", "_")
        if limit is not None:
            z = http.open_remote_zip(url)
            member = [m for m in z.namelist() if m.lower().endswith((".csv", ".txt"))][0]
            dest = out_dir / ("%s.sample.csv" % slug)
            n = 0
            with z.open(member) as src, open(dest, "wb") as out:
                for line in src:
                    out.write(line)
                    n += 1
                    if n > limit:
                        break
            files.append(str(dest))
            records += max(n - 1, 0)
        else:
            dest = out_dir / (slug + ".zip")
            if not dest.exists():
                http.download(url, dest, timeout=600, retries=5)
            files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d tables" % len(TABLES)}

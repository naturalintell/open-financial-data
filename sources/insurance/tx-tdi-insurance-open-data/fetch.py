"""Fetch tx-tdi-insurance-open-data: Texas Department of Insurance open data: complaints, complaint indexes, P&C rate filings, licensed agencies, title appointments.

Socrata Open Data API (SODA 2.1), keyless: https://data.texas.gov/resource/<dataset-id>.csv?$limit=N&$offset=K&$order=:id
Paging is by $offset with a stable :id order; each page is saved as CSV and skipped on re-run, so the full job resumes.
Unauthenticated requests are throttled by Socrata but fine at this volume (the http helper spaces requests).

fetch(out_dir, limit=None)
  limit=N    -> sample: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset, 50000 rows per page
"""

from pathlib import Path

from ofd import http

DOMAIN = "data.texas.gov"
DATASETS = [
    ("ubdr-4uff", "complaints_all"),
    ("jjc8-mxkg", "complaints_one_per_record"),
    ("pa9u-9s9w", "complaint_indexes_policy_counts"),
    ("ittv-5xew", "pc_rate_filings"),
    ("3yqc-fcdt", "agencies"),
    ("y9ze-ft94", "title_appointments"),
]  # (dataset id, file stem)
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for ds, stem in DATASETS:
        base = "https://%s/resource/%s.csv" % (DOMAIN, ds)
        total = int(http.get_json("https://%s/resource/%s.json" % (DOMAIN, ds), params={"$select": "count(*)"})[0]["count"])
        want = total if limit is None else min(limit, total)
        offset = 0
        while offset < want:
            n = min(PAGE, want - offset)
            dest = out_dir / ("%s_%08d.csv" % (stem, offset))
            if limit is not None or not dest.exists():
                text = http.get_text(base, params={"$limit": n, "$offset": offset, "$order": ":id"}, timeout=300)
                dest.write_text(text, encoding="utf-8")
                records += max(text.count("\n") - 1, 0)
            files.append(str(dest))
            offset += n
        notes.append("%s=%d rows" % (stem, total))
    return {"files": files, "records": records, "notes": "; ".join(notes)}

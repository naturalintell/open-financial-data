"""Fetch ny-workers-compensation-claims: NY Workers' Compensation Board "Assembled Workers' Compensation Claims: Beginning 2000".

A Socrata dataset on data.ny.gov (id jshw-gkgu), 5.7M claims with 54 columns: accident date, injury type, body part,
OIICS injury codes, claim type and status, carrier name and type, district, hearing counts, ZIP, county, average
weekly wage, age, gender, attorney representation, COVID-19 indicator. Paged through the SODA API as CSV, ordered by
the stable row id, 50,000 rows per request.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows (one request)
  limit=None -> all rows, one CSV per 50,000-row page; resumable (existing page files are skipped)
"""

from pathlib import Path

from ofd import http

DATASET = "jshw-gkgu"
BASE = "https://data.ny.gov/resource/%s.csv" % DATASET
COUNT = "https://data.ny.gov/resource/%s.json" % DATASET
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    total = int(http.get_json(COUNT, params={"$select": "count(*)"})[0]["count"])
    want = total if limit is None else min(limit, total)
    files, rows, offset = [], 0, 0
    while offset < want:
        size = min(PAGE, want - offset)
        dest = out_dir / ("claims_%09d.csv" % offset)
        if not dest.exists():
            text = http.get_text(BASE, params={"$limit": size, "$offset": offset, "$order": ":id"}, timeout=180)
            if not text.startswith('"accident_ind"') and "claim_identifier" not in text[:2000]:
                raise RuntimeError("unexpected response from data.ny.gov: %r" % text[:200])
            dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
        rows += size
        offset += size
    return {"files": files, "records": rows, "notes": "dataset reports %d rows in total" % total}

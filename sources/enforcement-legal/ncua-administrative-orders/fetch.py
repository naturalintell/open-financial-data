"""Fetch ncua-administrative-orders: NCUA enforcement actions - administrative orders (prohibition and removal orders).

NCUA publishes the whole table as a keyless CSV (https://ncua.gov/sites/default/files/list_csv/administrative-orders.csv:
docket number, year, name, institution, relationship, city, state, URL; ~1,450 orders against former credit-union employees,
officers and directors, with the credit union named) and one HTML page per order under
/news/enforcement-actions/administrative-orders/<year>/administrative-order-matter-<name>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest rows of the CSV and their order pages
  limit=None -> the CSV plus every order page (resumable; existing pages skipped)
"""

import csv
import io
from pathlib import Path

from ofd import http

CSV_URL = "https://ncua.gov/sites/default/files/list_csv/administrative-orders.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "orders").mkdir(parents=True, exist_ok=True)
    raw = http.get(CSV_URL).content
    csv_path = out_dir / "administrative-orders.csv"
    csv_path.write_bytes(raw)
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    files, n = [str(csv_path)], 0
    for r in rows[:limit] if limit is not None else rows:
        url = (r.get("URL") or "").strip()
        if not url:
            continue
        dest = out_dir / "orders" / (url.rstrip("/").rsplit("/", 2)[-2] + "__" + url.rstrip("/").rsplit("/", 1)[-1] + ".html")
        if not dest.exists():
            try:
                http.download(url, dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": len(rows) if limit is None else min(limit, len(rows)),
        "notes": "%d rows in CSV, %d order pages downloaded" % (len(rows), n),
    }

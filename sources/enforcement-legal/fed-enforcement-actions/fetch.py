"""Fetch fed-enforcement-actions: Federal Reserve Board enforcement actions (1989-present).

The Board publishes the full table as a CSV (https://www.federalreserve.gov/supervisionreg/files/enforcementactions.csv:
effective/termination date, individual, affiliation, banking organization, action type, URL of the order or press
release). fetch() saves the CSV and then downloads each distinct linked document (press-release HTML or order PDF);
rows whose URL is "DNE" (no document online) are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the documents linked from the N newest rows
  limit=None -> every distinct linked document (~1,960; resumable, existing files skipped)
"""

import csv
import io
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

CSV_URL = "https://www.federalreserve.gov/supervisionreg/files/enforcementactions.csv"
BASE = "https://www.federalreserve.gov/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    raw = http.get(CSV_URL).content
    csv_path = out_dir / "enforcementactions.csv"
    csv_path.write_bytes(raw)
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    files, seen, n_docs = [str(csv_path)], set(), 0
    for r in rows[:limit] if limit is not None else rows:
        u = (r.get("URL") or "").strip()
        if not u or u == "DNE" or u in seen:
            continue
        seen.add(u)
        full = urljoin(BASE, u)
        name = full.replace(BASE, "").strip("/").replace("/", "__")
        if not name.lower().endswith((".pdf", ".htm", ".html")):
            name += ".html"
        dest = out_dir / "docs" / name
        if not dest.exists():
            try:
                http.download(full, dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
        n_docs += 1
    return {
        "files": files,
        "records": len(rows) if limit is None else min(limit, len(rows)),
        "notes": "%d rows in CSV, %d documents downloaded" % (len(rows), n_docs),
    }

"""Fetch ca-cafc-fraud-reporting: Canadian Anti-Fraud Centre Fraud Reporting System dataset (RCMP, Open Government Portal).

fetch(out_dir, limit=None):
  limit=N    -> sample: the first N rows' worth of the CSV (limit*400 bytes via Range) plus the data dictionary PDF
  limit=None -> full CSV (about 75 MB) and PDFs, resolved through the CKAN package_show API so new quarterly files are picked up
"""

from pathlib import Path

from ofd import http

PACKAGE = "https://open.canada.ca/data/api/action/package_show"
PACKAGE_ID = "6a09c998-cddb-4a22-beff-4dca67ab892f"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pkg = http.get_json(PACKAGE, params={"id": PACKAGE_ID})["result"]
    files, nbytes = [], 0
    for res in pkg["resources"]:
        url = res["url"]
        name = url.rsplit("/", 1)[1]
        is_csv = (res.get("format") or "").upper() == "CSV"
        if limit and not is_csv and "-fr" in name:
            continue  # French duplicate of the definitions PDF
        # a truncated sample must never be mistaken for the full file by a later full run in the same folder
        dest = out_dir / (name[:-4] + ".sample.csv" if (limit and is_csv) else name)
        max_bytes = max(limit * 400, 20000) if (limit and is_csv) else None
        if not dest.exists():
            r = http.download(url, dest, max_bytes=max_bytes, timeout=600)
            nbytes += r["bytes"]
        files.append(str(dest))
    rows = 0
    for f in files:
        if f.endswith(".csv"):
            with open(f, "rb") as fh:
                rows = max(0, sum(1 for _ in fh) - 1)
    return {
        "files": files,
        "records": rows,
        "notes": "package %s, license %s; csv rows counted from file (sample is truncated)" % (PACKAGE_ID, pkg.get("license_title")),
    }

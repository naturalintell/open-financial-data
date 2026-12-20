"""Fetch uk-land-registry-price-paid: HM Land Registry Price Paid Data (every residential sale in England and Wales since 1995).

Official bulk CSVs (headerless; columns: transaction id, price, date of transfer, postcode, property type D/S/T/F/O,
old/new Y/N, duration F/L, PAON, SAON, street, locality, town/city, district, county, PPD category A/B, record status A/C/D):
  pp-complete.csv     single file with the whole history (~5.6 GB)
  pp-YYYY.csv         one file per year
  pp-monthly-update-new-version.csv  latest month, including changes and deletions
Served from the S3 website endpoint behind prod.publicdata.landregistry.gov.uk (HTTP, redirected from the https host).

  limit=N    -> sample mode: first N MB of pp-2024.csv (bounded by max_bytes, same request path as the full run)
  limit=None -> pp-complete.csv in full plus the latest monthly update file (resumable: http.download resumes .part files)
"""

from pathlib import Path

from ofd import http

BASE = "http://prod1.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        dest = out_dir / "pp-2024.sample.csv"
        http.download("%s/pp-2024.csv" % BASE, dest, max_bytes=max(1, limit) * 1_000_000)
        files.append(str(dest))
    else:
        for name in ("pp-complete.csv", "pp-monthly-update-new-version.csv"):
            dest = out_dir / name
            if not dest.exists():
                http.download("%s/%s" % (BASE, name), dest, timeout=300, retries=6)
            files.append(str(dest))
    records = 0
    for f in files:
        with open(f, "rb") as fh:
            records += sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 24), b""))
    return {"files": files, "records": records, "notes": "headerless CSV, 16 columns; see module docstring"}

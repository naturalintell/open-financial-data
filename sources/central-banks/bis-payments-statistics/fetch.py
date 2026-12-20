"""Fetch bis-payments-statistics: BIS/CPMI payments, clearing and settlement statistics (the "Red Book" data).

The BIS data portal publishes one flat CSV zip per dataset under /static/bulk/. This fetcher downloads the
CPMI family (CT1, CT2, CASHLESS, INSTITUT, MACRO, DEVICES, PARTICIP, SYSTEMS) and reports row counts by
reading the CSV member of each zip.

fetch(out_dir, limit=None)
  limit=N    -> first N datasets (sample)
  limit=None -> all CPMI datasets (about 2.6 MB zipped)
"""

import zipfile
from pathlib import Path

from ofd import http

BASE = "https://data.bis.org/static/bulk/WS_%s_csv_flat.zip"
DATASETS = ["CPMI_CT1", "CPMI_CT2", "CPMI_CASHLESS", "CPMI_INSTITUT", "CPMI_MACRO", "CPMI_DEVICES", "CPMI_PARTICIP", "CPMI_SYSTEMS"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, notes = [], 0, []
    for name in DATASETS[:limit] if limit else DATASETS:
        dest = out_dir / ("WS_%s_csv_flat.zip" % name)
        if not dest.exists():
            http.download(BASE % name, dest)
        files.append(str(dest))
        with zipfile.ZipFile(dest) as z:
            member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
            n = 0
            with z.open(member) as fh:
                for _ in fh:
                    n += 1
            n -= 1
            if n > 0 and limit:
                # write the first 1 MB as plain CSV so the sample can be inspected
                (out_dir / (name + ".csv")).write_bytes(z.read(member)[:1_000_000])
                files.append(str(out_dir / (name + ".csv")))
        rows += max(n, 0)
        notes.append("%s=%d rows" % (name, n))
    return {"files": files, "records": rows, "notes": "; ".join(notes)}

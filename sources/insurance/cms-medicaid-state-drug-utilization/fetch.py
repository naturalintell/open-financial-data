"""Fetch cms-medicaid-state-drug-utilization: Medicaid State Drug Utilization Data (SDUD), 1991-present.

Quarterly state x NDC rows: prescriptions, units and dollars reimbursed for every outpatient drug paid by state Medicaid agencies.
data.medicaid.gov publishes one dataset per year ("State Drug Utilization Data YYYY"), each with a CSV on download.medicaid.gov
whose file name carries the update date, so the URLs are discovered from the DKAN metastore instead of being hard-coded.

  limit=N    -> sample mode: the first N MB of the newest year's CSV (http.download with max_bytes)
  limit=None -> every year's CSV in full, resumable (complete files skipped, http.download resumes .part files)
"""

import re
from pathlib import Path

from ofd import http

META = "https://data.medicaid.gov/api/1/metastore/schemas/dataset/items"


def _years():
    items = http.get_json(META, params={"show-reference-ids": "false"}, timeout=180)
    out = []
    for it in items:
        m = re.fullmatch(r"State Drug Utilization Data (\d{4})", it.get("title", "").strip())
        if not m:
            continue
        for d in it.get("distribution", []):
            data = d.get("data", d)
            url = data.get("downloadURL")
            if url and str(data.get("format", "")).lower() == "csv":
                out.append((m.group(1), url))
                break
    out.sort()
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = _years()
    if not years:
        raise RuntimeError("no 'State Drug Utilization Data YYYY' datasets found in the Medicaid metastore")
    files, records = [], 0
    for year, url in years[-1:] if limit is not None else years:
        if limit is not None:
            dest = out_dir / ("sdud%s.sample.csv" % year)
            http.download(url, dest, max_bytes=max(1, limit) * 1_000_000, timeout=300)
        else:
            dest = out_dir / url.rsplit("/", 1)[1]
            if not dest.exists():
                http.download(url, dest, timeout=900, retries=6)
        files.append(str(dest))
        with open(dest, "rb") as fh:
            records += sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 24), b"")) - 1
    return {"files": files, "records": records, "notes": "%d yearly CSVs (%s to %s)" % (len(years), years[0][0], years[-1][0])}

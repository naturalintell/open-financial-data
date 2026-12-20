"""Fetch bundesbank-yield-curves: Bundesbank time-series dataflows for German government bond prices and yield curves.

REST/SDMX API https://api.statistiken.bundesbank.de/rest/data/<flow> (keyless). Whole dataflows come as a zip of CSVs
when the Accept header is application/vnd.bbk.data+csv-zip;version=1.0.0 (one file per frequency/block):
  BBSIS  capital market statistics: listed Federal securities yields, Svensson term structure of interest rates
         (daily, 1-30y), yields on bonds outstanding, issuance yields (about 41 MB of CSV)
  BBSSY  daily prices and yields of individual listed Federal securities by ISIN (about 25 MB of CSV)

fetch(out_dir, limit=None)
  limit=N    -> sample: both zips are small (5 MB total); N caps how many flows are fetched (1 = BBSIS)
  limit=None -> both flows
"""

import zipfile
from pathlib import Path

from ofd import http

API = "https://api.statistiken.bundesbank.de/rest/data/"
FLOWS = ["BBSIS", "BBSSY"]
ACCEPT = {"Accept": "application/vnd.bbk.data+csv-zip;version=1.0.0"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    flows = FLOWS if limit is None else FLOWS[: max(1, min(limit, len(FLOWS)))]
    files, lines, notes = [], 0, []
    for flow in flows:
        dest = out_dir / (flow + ".zip")
        if not dest.exists():
            resp = http.get(API + flow, headers=ACCEPT, timeout=300)
            if resp.content[:2] != b"PK":
                raise http.FetchError("expected a zip for %s, got %r" % (flow, resp.content[:100]), resp.status, API + flow)
            dest.write_bytes(resp.content)
        files.append(str(dest))
        with zipfile.ZipFile(dest) as z:
            size = sum(i.file_size for i in z.infolist())
            for info in z.infolist():
                with z.open(info) as fh:
                    lines += sum(1 for _ in fh)
            notes.append("%s: %d CSV files, %d bytes unzipped" % (flow, len(z.namelist()), size))
    return {"files": files, "records": lines, "notes": "; ".join(notes) + "; records = CSV lines (time rows)"}

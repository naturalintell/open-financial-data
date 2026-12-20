"""Fetch ecb-pension-fund-statistics: ECB euro-area pension fund statistics (SDMX flows PFB, PFBM, PFBR).

  https://data-api.ecb.europa.eu/service/data/PFB?format=csvdata    balance sheet (assets/liabilities by instrument, country)
  https://data-api.ecb.europa.eu/service/data/PFBM?format=csvdata   number of members / beneficiaries
  https://data-api.ecb.europa.eu/service/data/PFBR?format=csvdata   pension funds regulation (supervisory regime metadata)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows of each flow (download truncated at N x 2500 bytes)
  limit=None -> the three complete CSV flows
"""

from pathlib import Path

from ofd import http

BASE = "https://data-api.ecb.europa.eu/service/data/%s?format=csvdata"
FLOWS = ["PFB", "PFBM", "PFBR"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for flow in FLOWS:
        dest = out_dir / ("%s.csv" % flow)
        if not dest.exists() or limit is not None:
            http.download(BASE % flow, dest, max_bytes=(limit * 2500 if limit else None), resume=False)
        files.append(str(dest))
        rows += max(0, sum(1 for _ in open(dest, "rb")) - 1)
    return {"files": files, "records": rows, "notes": "3 SDMX CSV flows from the ECB Data Portal"}

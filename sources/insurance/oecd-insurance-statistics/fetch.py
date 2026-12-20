"""Fetch oecd-insurance-statistics: OECD Insurance Statistics (DSD_INS), annual country data on insurers.

OECD SDMX REST API, keyless: https://sdmx.oecd.org/public/rest/data/OECD.DAF.CM,<flow>,/all?format=csvfile
Flows: DF_UNDERWRITING (premiums, claims, expenses), DF_BSI (balance sheet and income statement), DF_ASSET_ALLOC,
DF_CLASSES (business by class), DF_BUSINESS_ABROAD, DF_NB_COMP (number of companies, employees), DF_IND (indicators).
The OECD API caps data downloads (about 60 per hour), so the fetcher makes one request per flow.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first ~N rows (Italy, 2019 onwards) of the first two flows; the unfiltered file starts with 200k empty observations (byte-limited stream of the same request)
  limit=None -> every flow in full, one CSV each (resumable: existing files skipped)
"""

import time
from pathlib import Path

from ofd import http

BASE = "https://sdmx.oecd.org/public/rest/data/OECD.DAF.CM,DSD_INS@%s,/%s"
SAMPLE_KEY = "ITA" + "." * 14  # one reference area: the first rows of the unfiltered file are empty observations
FLOWS = ["DF_UNDERWRITING", "DF_BSI", "DF_ASSET_ALLOC", "DF_CLASSES", "DF_BUSINESS_ABROAD", "DF_NB_COMP", "DF_IND"]
BYTES_PER_ROW = 140
PAUSE = 45


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for flow in FLOWS if limit is None else FLOWS[:2]:
        if files:
            time.sleep(PAUSE)  # the OECD API (behind Cloudflare) answers 429 to bursts
        dest = out_dir / (flow + ".csv")
        if limit is None:
            if not dest.exists():
                http.download(BASE % (flow, "all"), dest, params={"format": "csvfile"}, timeout=600)
        else:
            http.download(
                BASE % (flow, SAMPLE_KEY),
                dest,
                params={"format": "csvfile", "startPeriod": "2019"},
                max_bytes=limit * BYTES_PER_ROW + 4096,
                resume=False,
            )
            data = dest.read_bytes()
            dest.write_bytes(data[: data.rfind(b"\n") + 1])
            rows += max(data[: data.rfind(b"\n") + 1].count(b"\n") - 1, 0)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "seven DSD_INS dataflows as SDMX csvfile"}

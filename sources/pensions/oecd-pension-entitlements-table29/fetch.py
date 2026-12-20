"""Fetch oecd-pension-entitlements-table29: OECD national accounts Table 29, social insurance pensions (pension entitlements).

Keyless OECD SDMX API, one CSV per dataflow:
  OECD.SDD.NAD,DSD_NAPENS@DF_TABLE29       Social insurance pensions (entitlements, contributions, benefits by sector)
  OECD.SDD.NAD,DSD_NAPENS_IDC@DF_TABLE29_IDC  Social insurance pensions: international transfers

fetch(out_dir, limit=None)
  limit=N    -> sample mode: observations from the last N years only (startPeriod = this year - N)
  limit=None -> both complete dataflows
"""

import datetime
from pathlib import Path

from ofd import http

BASE = "https://sdmx.oecd.org/public/rest/data/"
FLOWS = [("OECD.SDD.NAD", "DSD_NAPENS@DF_TABLE29"), ("OECD.SDD.NAD", "DSD_NAPENS_IDC@DF_TABLE29_IDC")]
CSV = {"Accept": "application/vnd.sdmx.data+csv; charset=utf-8"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for agency, flow in FLOWS:
        dest = out_dir / ("%s.csv" % flow.replace("@", "_"))
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        params = {}
        if limit is not None:
            params["startPeriod"] = str(datetime.date.today().year - limit)
        resp = http.get("%s%s,%s,/all" % (BASE, agency, flow), params=params, headers=CSV, timeout=300)
        text = resp.text
        if not text.startswith("DATAFLOW"):
            raise http.FetchError("unexpected OECD response for %s: %r" % (flow, text[:120]), resp.status, flow)
        dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
        rows += text.count("\n") - 1
    return {"files": files, "records": rows, "notes": "%d observation rows" % rows}

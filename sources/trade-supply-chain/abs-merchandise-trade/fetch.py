"""Fetch abs-merchandise-trade: Australian Bureau of Statistics merchandise exports and imports by SITC commodity, country and state.

Keyless SDMX 2.1 REST API (https://data.api.abs.gov.au/rest/data/ABS,<flow>,<version>/all?startPeriod=&endPeriod=), CSV format.
Flows: MERCH_EXP (exports by SITC commodity x destination country x state of origin) and MERCH_IMP (imports by commodity x
origin country x state of destination), monthly, AUD thousand. One request per flow and calendar year (~32 MB each).
Also saved: the ITGS (International Trade in Goods and Services headline series) and the dataflow structure files.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N data rows of one recent month of each flow
  limit=None -> every year from 1993 to the present for both flows (resumable, existing files skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://data.api.abs.gov.au/rest/"
CSV = {"Accept": "application/vnd.sdmx.data+csv"}
JSON = {"Accept": "application/vnd.sdmx.structure+json"}
FLOWS = [("MERCH_EXP", "1.1.0"), ("MERCH_IMP", "1.1.0"), ("ITGS", "1.2.0")]
FIRST_YEAR = 1993


def _data(flow, ver, start, end):
    return http.request(
        BASE + "data/ABS,%s,%s/all" % (flow, ver), params={"startPeriod": start, "endPeriod": end}, headers=CSV, timeout=300
    )


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for flow, ver in FLOWS:
        dest = out_dir / ("structure_%s.json" % flow)
        dest.write_bytes(
            http.request(BASE + "dataflow/ABS/%s/%s" % (flow, ver), params={"references": "descendants"}, headers=JSON, timeout=120).content
        )
        files.append(str(dest))
    today = dt.date.today()
    if limit is not None:
        for flow, ver in FLOWS[:2]:
            for back in (3, 4, 5):  # latest published month varies; step back until data is found
                m = today.replace(day=1) - dt.timedelta(days=30 * back)
                period = "%d-%02d" % (m.year, m.month)
                try:
                    body = _data(flow, ver, period, period).content
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
                lines = body.split(b"\n")
                out = b"\n".join(lines[: limit + 1]) + b"\n"
                dest = out_dir / ("%s_%s.csv" % (flow, period))
                dest.write_bytes(out)
                files.append(str(dest))
                records += len(lines[: limit + 1]) - 1
                break
        return {"files": files, "records": records, "notes": "one month per flow"}
    for flow, ver in FLOWS:
        for y in range(today.year, FIRST_YEAR - 1, -1):
            dest = out_dir / ("%s_%d.csv" % (flow, y))
            if dest.exists():
                files.append(str(dest))
                continue
            try:
                body = _data(flow, ver, "%d-01" % y, "%d-12" % y).content
            except http.FetchError as e:
                if e.status == 404:  # no observations for that year
                    continue
                raise
            dest.write_bytes(body)
            files.append(str(dest))
            records += body.count(b"\n") - 1
    return {"files": files[:40], "records": records, "notes": "%d files" % len(files)}

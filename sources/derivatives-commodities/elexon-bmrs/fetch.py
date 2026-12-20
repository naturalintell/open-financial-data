"""Fetch elexon-bmrs: Elexon BMRS (Balancing Mechanism Reporting Service) Insights Solution data, Great Britain.

Elexon runs GB's electricity balancing and settlement and publishes the market data keylessly on
https://data.elexon.co.uk/bmrs/api/v1 (Insights Solution API; the older api.bmreports.com needed a key).
This fetcher pulls one JSON file per dataset per day for eight market-relevant datasets:
  FUELINST   5-minute generation by fuel type (CCGT, wind, nuclear, interconnectors, ...)
  MID        market index data: half-hourly wholesale power prices and volumes (APX, N2EX)
  INDO       half-hourly initial national demand outturn
  SYSPRICE   settlement system buy/sell prices (imbalance prices) per half hour
  DISBSAD    disaggregated balancing services adjustment data (costs and volumes of balancing actions)
  NETBSAD    net balancing services adjustment data
  BOALF      bid-offer acceptances (every balancing action on a BM unit: levels and times)
  WINDFOR    day-ahead wind generation forecast
Data begins around 2016 for these routes. Excluded on purpose: FREQ (system frequency every 15 s, telemetry)
and PN/B1610-type unit-level datasets (400 Bad Request on simple range queries; need per-unit or per-period calls).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest days for every dataset
  limit=None -> every day from 2016-06-01 to yesterday for every dataset (about 29,000 requests, resumable:
                existing day files are skipped; today is skipped because it is incomplete)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://data.elexon.co.uk/bmrs/api/v1"
START = dt.date(2016, 6, 1)
PUBLISH_STYLE = {"FUELINST", "INDO", "WINDFOR"}  # datasets filtered by publish time instead of from/to
DATASETS = ["FUELINST", "MID", "INDO", "SYSPRICE", "DISBSAD", "NETBSAD", "BOALF", "WINDFOR"]


def _request(code, day):
    d0 = day.isoformat()
    d1 = (day + dt.timedelta(days=1)).isoformat()
    if code == "SYSPRICE":
        return BASE + "/balancing/settlement/system-prices/" + d0, {"format": "json"}
    if code in PUBLISH_STYLE:
        return BASE + "/datasets/" + code, {"publishDateTimeFrom": d0 + "T00:00Z", "publishDateTimeTo": d1 + "T00:00Z", "format": "json"}
    return BASE + "/datasets/" + code, {"from": d0 + "T00:00Z", "to": d1 + "T00:00Z", "format": "json"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    last = dt.date.today() - dt.timedelta(days=1)
    files, rows, days = [], 0, 0
    for code in DATASETS:
        day, got = last, 0
        while day >= START and (limit is None or got < limit):
            dest = out_dir / code / ("%04d" % day.year) / (day.isoformat() + ".json")
            if dest.exists():
                files.append(str(dest))
                got += 1
                day -= dt.timedelta(days=1)
                continue
            url, params = _request(code, day)
            data = http.get_json(url, params=params, retries=3)
            recs = data.get("data", []) if isinstance(data, dict) else data
            if not recs:
                if limit is None and day < dt.date(2018, 1, 1):
                    break  # reached the start of this dataset; older days are empty
                day -= dt.timedelta(days=1)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(recs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            files.append(str(dest))
            rows += len(recs)
            got += 1
            days += 1
            day -= dt.timedelta(days=1)
    return {"files": files[:40], "records": rows, "notes": "%d day files fetched for %d datasets" % (days, len(DATASETS))}

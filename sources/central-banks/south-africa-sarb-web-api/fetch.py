"""Fetch south-africa-sarb-web-api: South African Reserve Bank web indicators API (keyless JSON behind resbank.co.za).

  /SarbWebApi/WebIndicators/HomePageRates, /CurrentMarketRates, /CPDRates   latest headline indicators; their TimeseriesCode values seed the list
  /SarbWebApi/WebIndicators/Shared/GetTimeseriesObservations/<code>/<from>/<to>   full history of one series (daily back to 1970)
  /SarbWebApi/WebIndicators/OtherIndicators/HistoricalDatesOfRateChanges/         repo and prime rate change dates since the 1960s
The public catalogue of the full Online Statistical Query (several thousand codes) has no listing endpoint, so this source
takes every code exposed by the three indicator endpoints plus EXTRA_CODES (add codes found in OSQ downloads).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N series, history from 2015
  limit=None -> every known series from 1900-01-01 to today; resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

B = "https://custom.resbank.co.za/SarbWebApi/WebIndicators/"
EXTRA_CODES = ["CPI1000F", "PPI1000F", "MMRD002A", "MMRD000A", "EXCX135D", "EER5504A"]


def codes():
    seen = {}
    for ep in ("HomePageRates", "CurrentMarketRates", "CPDRates"):
        for r in http.get_json(B + ep):
            seen.setdefault(r["TimeseriesCode"], r["Name"])
    for c in EXTRA_CODES:
        seen.setdefault(c, c)
    return seen


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    today = dt.date.today().isoformat()
    start = "2015-01-01" if limit is not None else "1900-01-01"
    cs = codes()
    (out_dir / "codes.json").write_text(json.dumps(cs, ensure_ascii=False, indent=1))
    files.append(str(out_dir / "codes.json"))
    hist = http.get_json(B + "OtherIndicators/HistoricalDatesOfRateChanges/")
    (out_dir / "rate_change_dates.json").write_text(json.dumps(hist, ensure_ascii=False))
    files.append(str(out_dir / "rate_change_dates.json"))
    n += len(hist)
    for i, code in enumerate(cs):
        if limit is not None and i >= limit:
            break
        dest = out_dir / "series" / (code + ".json")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        rows = http.get_json("%sShared/GetTimeseriesObservations/%s/%s/%s" % (B, code, start, today), timeout=120)
        if not rows:
            continue
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(rows, ensure_ascii=False))
        files.append(str(dest))
        n += len(rows)
    return {"files": files, "records": n, "notes": "%d known series codes" % len(cs)}

"""Fetch entsog-transparency: ENTSOG Transparency Platform (European gas transmission network data).

ENTSOG (European Network of Transmission System Operators for Gas) publishes, under EU Regulation 715/2009,
operational data for every cross-border and entry/exit point of the EU gas grid via a keyless REST API:
https://transparency.entsog.eu/api/v1/  (documentation: https://transparency.entsog.eu/api/archiveDirectories/8/api-manual/TP_REG715_Documentation_TP_API%20-%20v2.3.pdf)

Saved files:
  reference/{operators,balancingZones,interconnections,connectionpoints,operatorpointdirections}.json
  operationaldatas/{YYYY}/{YYYY-MM-DD}.json   one file per gas day: every indicator (physical flow, nominations,
      allocations, firm/interruptible capacity technical/booked/available, GCV, Wobbe index, gas quality,
      interruptions, UIOLI) at every point, daily values
  urgentmarketmessages.json                   urgent market messages (outages and unavailabilities)

The API returns data for gas days from 2021-01-01 onward (earlier daily queries answer 404, whatever the
parameters tested); the fetcher walks backwards from yesterday until it meets 14 consecutive 404s.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: reference tables, plus the N newest gas days capped at 8,000 rows each
  limit=None -> every gas day since 2021-01-01, full rows (about 21 MB per day, resumable)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://transparency.entsog.eu/api/v1/"
REFERENCE = ["operators", "balancingZones", "interconnections", "connectionpoints", "operatorpointdirections"]


def _save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in REFERENCE:
        dest = out_dir / "reference" / (name + ".json")
        if not dest.exists():
            _save(dest, http.get_json(BASE + name, params={"limit": -1}, timeout=180, retries=3))
        files.append(str(dest))
    dest = out_dir / "urgentmarketmessages.json"
    if not dest.exists():
        try:
            _save(dest, http.get_json(BASE + "urgentmarketmessages", params={"limit": 5000 if limit else -1}, timeout=180, retries=3))
            files.append(str(dest))
        except http.FetchError:
            pass
    day = dt.date.today() - dt.timedelta(days=1)
    got = misses = 0
    while (limit is None or got < limit) and misses < 14:
        dest = out_dir / "operationaldatas" / ("%04d" % day.year) / (day.isoformat() + ".json")
        if dest.exists():
            files.append(str(dest))
            got += 1
        else:
            params = {
                "from": day.isoformat(),
                "to": day.isoformat(),
                "periodType": "day",
                "timezone": "UTC",
                "limit": 8000 if limit else -1,
            }
            try:
                data = http.get_json(BASE + "operationaldatas", params=params, timeout=300, retries=3)
            except http.FetchError as e:
                if e.status != 404:
                    raise
                misses += 1
                day -= dt.timedelta(days=1)
                continue
            recs = data.get("operationaldatas", [])
            if recs:
                _save(dest, recs)
                files.append(str(dest))
                rows += len(recs)
                got += 1
                misses = 0
            else:
                misses += 1
        day -= dt.timedelta(days=1)
    return {"files": files[:40], "records": rows, "notes": "%d gas days, %d rows" % (got, rows)}

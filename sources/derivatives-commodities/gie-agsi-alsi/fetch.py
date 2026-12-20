"""Fetch gie-agsi-alsi: Gas Infrastructure Europe AGSI+ (gas storage) and ALSI (LNG terminals) transparency data.

Free-key REST APIs (key shown in your GIE account page; sent in the x-key header):
  https://agsi.gie.eu/api?country=DE&from=YYYY-MM-DD&till=YYYY-MM-DD&size=300&page=N   daily storage per country, company, facility
  https://alsi.gie.eu/api?...   daily LNG send-out, inventory and capacity per terminal
Each response is {"last_page":n,"total":n,"data":[...]}; daily rows carry gasInStorage (TWh), injection, withdrawal,
workingGasVolume, fullness (%), trend, status, and the EIC code of the company/facility. History from 2011.
No key, no data: AGSI answers "Invalid or missing API key".

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N countries for the latest 30 days, aggregated level only (one request per country)
  limit=None -> every country, every day since 2011-01-01 in yearly chunks, for both AGSI (storage) and ALSI (LNG), resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

HOWTO = "Free key: register at https://agsi.gie.eu/account (same account works for ALSI), then copy the API key from the account page."
COUNTRIES = [
    "AT",
    "BE",
    "BG",
    "HR",
    "CZ",
    "DK",
    "FR",
    "DE",
    "HU",
    "IE",
    "IT",
    "LV",
    "NL",
    "PL",
    "PT",
    "RO",
    "SK",
    "ES",
    "SE",
    "GB",
    "UA",
    "EU",
    "NE",
    "BA",
    "RS",
    "TR",
]


def _pages(base, key, params):
    page = 1
    while True:
        d = http.get_json(base, params=dict(params, size=300, page=page), headers={"x-key": key}, retries=3, timeout=120)
        yield d.get("data", [])
        if page >= int(d.get("last_page") or 0):
            return
        page += 1


def fetch(out_dir, limit=None):
    key = config.require("GIE_API_KEY", HOWTO)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    chunks = (
        [(today - dt.timedelta(days=30), today)]
        if limit
        else [(dt.date(y, 1, 1), min(dt.date(y, 12, 31), today)) for y in range(today.year, 2010, -1)]
    )
    files, rows = [], 0
    for system, base in (("agsi", "https://agsi.gie.eu/api"), ("alsi", "https://alsi.gie.eu/api")):
        for cc in COUNTRIES[:limit] if limit else COUNTRIES:
            for a, b in chunks:
                dest = out_dir / system / ("%s_%s_%s.json" % (system, cc, a.isoformat()[:4] if not limit else "recent"))
                if dest.exists() and a.year != today.year and not limit:
                    files.append(str(dest))
                    continue
                data = []
                for batch in _pages(base, key, {"country": cc, "from": a.isoformat(), "till": b.isoformat()}):
                    data.extend(batch)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
                files.append(str(dest))
                rows += len(data)
        if limit:
            break  # sample: storage only
    return {"files": files[:40], "records": rows, "notes": "%d files" % len(files)}

"""Fetch energy-charts-api: Energy-Charts (Fraunhofer ISE) public API.

Keyless JSON API at https://api.energy-charts.info (OpenAPI at /openapi.json), data under CC BY 4.0 from
Fraunhofer ISE, ENTSO-E, Bundesnetzagentur (SMARD) and others. The fetcher saves, per year:
  /price?bzn=<zone>                 day-ahead spot price per bidding zone (15-minute since 2025, hourly before)
  /public_power?country=<cc>        public net electricity generation per production type
  /cbpf?country=<cc>                cross-border physical flows
Raw JSON per (endpoint, key, year) so the full run is resumable.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N bidding zones and N countries, for the latest full year only
  limit=None -> every zone and country for every year back to 2015 (price) and 2015 (power)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://api.energy-charts.info"
ZONES = [
    "DE-LU",
    "AT",
    "FR",
    "NL",
    "BE",
    "CH",
    "PL",
    "CZ",
    "DK1",
    "DK2",
    "NO1",
    "NO2",
    "SE1",
    "SE2",
    "SE3",
    "SE4",
    "FI",
    "IT-North",
    "ES",
    "PT",
    "HU",
    "SI",
    "SK",
    "RO",
    "BG",
    "GR",
    "HR",
    "RS",
    "EE",
    "LV",
    "LT",
]
COUNTRIES = [
    "de",
    "at",
    "fr",
    "nl",
    "be",
    "ch",
    "pl",
    "cz",
    "dk",
    "no",
    "se",
    "fi",
    "it",
    "es",
    "pt",
    "hu",
    "si",
    "sk",
    "ro",
    "bg",
    "gr",
    "hr",
    "rs",
    "ee",
    "lv",
    "lt",
    "ie",
    "uk",
    "lu",
    "ua",
]
FIRST_YEAR = 2015
SKIPPED = []


def _year_file(out_dir, endpoint, key_name, key, year, extra=None):
    dest = out_dir / endpoint / ("%s_%s_%d.json" % (endpoint, key, year))
    current = year == dt.date.today().year
    if dest.exists() and dest.stat().st_size > 20 and not current:
        return dest
    params = {key_name: key, "start": "%d-01-01" % year, "end": "%d-12-31" % year}
    try:
        data = http.get_json(BASE + "/" + endpoint, params=params, retries=2, timeout=180)
    except http.FetchError as e:
        # the API answers 500 (not 404) for some country/year combinations with no data, e.g. cbpf?country=lu for 2016
        if e.status in (400, 404, 422, 500):
            SKIPPED.append("%s/%s/%d:%s" % (endpoint, key, year, e.status))
            return None
        raise
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return dest


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    years = [this - 1] if limit else list(range(this, FIRST_YEAR - 1, -1))
    jobs = []
    for z in ZONES[:limit] if limit else ZONES:
        for y in years:
            jobs.append(("price", "bzn", z, y))
    for c in COUNTRIES[:limit] if limit else COUNTRIES:
        for y in years:
            jobs.append(("public_power", "country", c, y))
            jobs.append(("cbpf", "country", c, y))
    files, nbytes = [], 0
    for ep, kn, k, y in jobs:
        p = _year_file(out_dir, ep, kn, k, y)
        if p:
            files.append(str(p))
            nbytes += p.stat().st_size
    return {
        "files": files[:40],
        "records": len(files),
        "notes": "%d files, %d bytes, %d combinations without data (%s)" % (len(files), nbytes, len(SKIPPED), ", ".join(SKIPPED[:10])),
    }

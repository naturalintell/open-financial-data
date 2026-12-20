"""Fetch census-geocoder-api: US Census Geocoder (address -> coordinates -> state/county/tract/block, CBSA, CD, ZCTA).

Service: https://geocoding.geo.census.gov/geocoder/ (keyless REST, JSON). This source is a join service rather than a
dataset: it turns addresses into the FIPS/GEOID keys used by every place-keyed source (HMDA tract, FDIC branch county,
CRA tract, LODES block). The fetcher records the service metadata (benchmarks, vintages, layers) and geocodes a
list of public institution addresses (regulators, exchanges, Reserve Banks) through the 'geographies' endpoint.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: metadata plus the first N addresses of the public-address list
  limit=None -> metadata plus every address in a caller-supplied file out_dir/addresses.txt (one address per line),
                or the built-in list when no file is present. Bulk geocoding of up to 10,000 rows uses the batch
                POST endpoint (/geocoder/geographies/addressbatch); see full_fetch_notes.
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://geocoding.geo.census.gov/geocoder/"
BENCHMARK = "Public_AR_Current"
VINTAGE = "Current_Current"
# addresses of US public institutions (regulators, reserve banks, exchanges)
ADDRESSES = [
    "100 F St NE, Washington, DC 20549",
    "20th St and Constitution Ave NW, Washington, DC 20551",
    "550 17th St NW, Washington, DC 20429",
    "1700 G St NW, Washington, DC 20552",
    "1500 Pennsylvania Ave NW, Washington, DC 20220",
    "33 Liberty St, New York, NY 10045",
    "11 Wall St, New York, NY 10005",
    "4600 Silver Hill Rd, Washington, DC 20233",
    "230 S LaSalle St, Chicago, IL 60604",
    "101 Market St, San Francisco, CA 94105",
    "1 Federal Reserve Bank Plaza, Atlanta, GA 30309",
    "2200 N Pearl St, Dallas, TX 75201",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {}
    meta["benchmarks"] = http.get_json(BASE + "benchmarks", params={"format": "json"})
    meta["vintages"] = http.get_json(BASE + "vintages", params={"benchmark": BENCHMARK, "format": "json"})
    (out_dir / "service_metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    addrs = ADDRESSES
    custom = out_dir / "addresses.txt"
    if limit is None and custom.exists():
        addrs = [a.strip() for a in custom.read_text(encoding="utf-8").splitlines() if a.strip()]
    if limit is not None:
        addrs = addrs[:limit]
    out = out_dir / "geocoded_addresses.jsonl"
    n = 0
    with open(out, "w", encoding="utf-8") as fh:
        for a in addrs:
            res = http.get_json(
                BASE + "geographies/onelineaddress", params={"address": a, "benchmark": BENCHMARK, "vintage": VINTAGE, "format": "json"}
            )
            fh.write(json.dumps({"query": a, "result": res.get("result")}, ensure_ascii=False) + "\n")
            n += 1
    return {
        "files": [str(out_dir / "service_metadata.json"), str(out)],
        "records": n,
        "notes": "benchmark %s, vintage %s" % (BENCHMARK, VINTAGE),
    }

"""Fetch hud-usps-zip-crosswalk: HUD USER USPS ZIP Code Crosswalk Files (quarterly, via the HUD USER API).

API (needs a free bearer token): https://www.huduser.gov/hudapi/public/usps?type=<1-12>&query=<zip|All>[&year=YYYY&quarter=Q]
  type 1 zip-tract   2 zip-county   3 zip-cbsa   4 zip-cbsadiv   5 zip-cd   6 tract-zip   7 county-zip   8 cbsa-zip
  type 9 cbsadiv-zip 10 cd-zip      11 zip-countysub   12 countysub-zip
Each result row: the two codes, city, state, and RES_RATIO / BUS_RATIO / OTH_RATIO / TOT_RATIO (share of USPS
residential, business, other addresses and of all addresses of the source geography that fall in the target).

Without HUD_USER_TOKEN the fetcher raises NeedsSetup (the API answers 401 'Unauthenticated').
The huduser.gov download pages (ZIP_TRACT_*.xlsx) sit behind a bot challenge, so the API is the only supported route.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: type 1 (zip-tract) for the first N ZIP codes of the latest quarter
  limit=None -> all 12 crosswalk types for the latest quarter with query=All, resumable (existing files skipped).
                If query=All is rejected for a type the fetcher raises with the API message; then loop over states.
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://www.huduser.gov/hudapi/public/usps"
TYPES = {
    1: "zip-tract",
    2: "zip-county",
    3: "zip-cbsa",
    4: "zip-cbsadiv",
    5: "zip-cd",
    6: "tract-zip",
    7: "county-zip",
    8: "cbsa-zip",
    9: "cbsadiv-zip",
    10: "cd-zip",
    11: "zip-countysub",
    12: "countysub-zip",
}
SAMPLE_ZIPS = ["10001", "60601", "94105", "20549", "77002", "30303", "02110", "98101", "90012", "33131"]


def _call(token, type_, query, year=None, quarter=None):
    params = {"type": type_, "query": query}
    if year:
        params["year"] = year
    if quarter:
        params["quarter"] = quarter
    return http.get_json(API, params=params, headers={"Authorization": "Bearer %s" % token})


def fetch(out_dir, limit=None):
    token = config.require(
        "HUD_USER_TOKEN",
        "Free token: register at https://www.huduser.gov/hudapi/public/register?comingfrom=1 then copy the access token "
        "from your HUD USER account page into .env as HUD_USER_TOKEN=<token>.",
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        out = out_dir / "zip-tract_sample.jsonl"
        with open(out, "w", encoding="utf-8") as fh:
            for z in SAMPLE_ZIPS[:limit]:
                res = _call(token, 1, z)
                data = res.get("data") or {}
                for row in data.get("results", []):
                    row.update({"year": data.get("year"), "quarter": data.get("quarter")})
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    n += 1
        return {"files": [str(out)], "records": n, "notes": "type 1 zip-tract, %d ZIPs" % min(limit, len(SAMPLE_ZIPS))}
    for t, name in TYPES.items():
        dest = out_dir / ("%s.jsonl" % name)
        if dest.exists():
            files.append(str(dest))
            continue
        res = _call(token, t, "All")
        data = res.get("data") or {}
        if "results" not in data:
            raise http.FetchError("unexpected HUD response for type %s: %s" % (t, json.dumps(res)[:300]))
        with open(dest, "w", encoding="utf-8") as fh:
            for row in data["results"]:
                row.update({"year": data.get("year"), "quarter": data.get("quarter")})
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "latest quarter, all 12 crosswalk types"}

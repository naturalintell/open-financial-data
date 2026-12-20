"""Fetch hud-user-fmr-income-limits-api: HUD Fair Market Rents (FMR) and Income Limits (IL) by state, county and metro area.

HUD USER publishes both through a free API at https://www.huduser.gov/hudapi/public/ that needs a bearer token (registration is
a human step, see manual_setup). Endpoints used (documented at https://www.huduser.gov/portal/dataset/fmr-api.html and
.../il-api.html): fmr/listStates, fmr/statedata/<state code>?year=, il/statedata/<state code>?year=. A state call returns every
county and metro area of that state with the efficiency to four-bedroom FMRs, or the very-low, extremely-low and low income
limits by household size.
This fetcher could not be run on the build machine without a token; the request pattern follows the published API documentation.
  limit=N    -> sample mode: the first N states, latest year, both FMR and IL
  limit=None -> every state, every fiscal year from FIRST_YEAR to the current one, resumable (existing files skipped)
"""

import json
from datetime import date
from pathlib import Path

from ofd import config, http

BASE = "https://www.huduser.gov/hudapi/public/"
FIRST_YEAR = 2010


def fetch(out_dir, limit=None):
    token = config.require(
        "HUD_USER_TOKEN",
        "Free token: register at https://www.huduser.gov/hudapi/public/register, then create a token and put HUD_USER_TOKEN=... in .env",
    )
    headers = {"Authorization": "Bearer " + token}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    states = http.get_json(BASE + "fmr/listStates", headers=headers, timeout=60)
    codes = [s.get("state_code") or s.get("statecode") for s in states]
    codes = [c for c in codes if c]
    if limit is not None:
        codes = codes[:limit]
        years = [None]
    else:
        years = list(range(FIRST_YEAR, date.today().year + 2))
    files, records = [], 0
    for kind in ("fmr", "il"):
        for code in codes:
            for year in years:
                dest = out_dir / ("%s_%s_%s.json" % (kind, code, year or "latest"))
                if dest.exists():
                    files.append(str(dest))
                    continue
                params = {"year": year} if year else None
                try:
                    data = http.get_json(BASE + "%s/statedata/%s" % (kind, code), params=params, headers=headers, timeout=120)
                except http.FetchError as e:
                    if e.status in (400, 404):  # fiscal year not published
                        continue
                    raise
                dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                files.append(str(dest))
                body = data.get("data", data) if isinstance(data, dict) else data
                records += len(body.get("counties", []) or []) + len(body.get("metroareas", []) or []) if isinstance(body, dict) else 0
    return {"files": files, "records": records, "notes": "%d states" % len(codes)}

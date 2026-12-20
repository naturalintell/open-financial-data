"""Fetch europarl-legislative-procedures: European Parliament legislative procedure files (Open Data Portal API v2).

  list:    https://data.europarl.europa.eu/api/v2/procedures?year=YYYY&limit=500&offset=M   (ids, types)
  detail:  https://data.europarl.europa.eu/api/v2/procedures/{process_id}                   (title in 24 languages,
           every event: referral, committee vote, plenary debate/vote, signature, OJ publication, and the
           documents each produced)

Output: procedures_{year}.jsonl, one detail record per procedure, written to a .part file and renamed when
the year is complete.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N procedures of the newest year that has any
  limit=None -> every procedure of every year from the current year back to 1995 (resumable by year)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://data.europarl.europa.eu/api/v2/procedures"
FMT = "application/ld+json"
FIRST_YEAR = 1995


def _ids(year):
    ids, offset = [], 0
    while True:
        page = http.get_json(API, params={"format": FMT, "year": year, "limit": 500, "offset": offset})
        data = page.get("data") or []
        ids.extend(d["process_id"] for d in data if d.get("process_id"))
        if len(data) < 500:
            return ids
        offset += 500


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    this_year = dt.date.today().year
    for year in range(this_year, FIRST_YEAR - 1, -1):
        final = out_dir / ("procedures_%d.jsonl" % year)
        if final.exists() and not limit:
            files.append(str(final))
            continue
        ids = _ids(year)
        if limit:
            ids = ids[: limit - records]
        part = final.with_name(final.name + ".part")
        with open(part, "w", encoding="utf-8") as fh:
            for pid in ids:
                detail = http.get_json("%s/%s" % (API, pid), params={"format": FMT})
                for rec in detail.get("data") or []:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    records += 1
        part.rename(final)
        files.append(str(final))
        if limit and records >= limit:
            break
    return {"files": files[:20], "records": records, "notes": "%d procedure detail records" % records}

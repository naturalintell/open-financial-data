"""Fetch fed-master-account-and-services-database: the Federal Reserve's Master Account and Services Database.

The Board publishes (updated quarterly) which institutions hold Federal Reserve master accounts and services,
and the status of requests for access, including novel charters (uninsured banks, fintech and crypto
custodians) with their requested access tier. The web page renders two static JSON files:

  holder-data.json     every institution with existing access: name, date access effective, deposit
                       insurance regime (FDIC, NCUA, none), city, state, Reserve Bank district
  requestor-data.json  access requests: date submitted, tier requested, action (pending, approved, rejected,
                       withdrawn), action date, location

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N records of each file
  limit=None -> both files complete (about 2 MB)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov/paymentsystems/account-and-access-disclosure/"
FILES = ["holder-data.json", "requestor-data.json"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for name in FILES:
        rows = http.get_json(BASE + name)
        if limit is not None:
            rows = rows[:limit]
        dest = out_dir / name.replace(".json", ".jsonl")
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
    return {"files": files, "records": n, "notes": "static JSON behind the Master Account and Services Database page"}

"""Fetch uk-parliament-register-of-interests: Register of Members' Financial Interests (House of Commons), official API.

Keyless Interests API https://interests-api.parliament.uk/ :
  /api/v1/Interests?skip=N&take=20       every currently published interest (employment, donations, gifts, visits,
                                          property, shareholdings, family employed, ...) with the member, category,
                                          registration date and named fields (donor name, amount, address, company)
  /api/v1/Registers?take=100              the fortnightly published register snapshots since 2024
  /api/v1/Interests/csv?registerId=<id>   zip of csv files, one per category, for one snapshot of the register

Output: interests/page-<skip>.jsonl, registers.json, register_csv/<registerId>.zip
fetch(out_dir, limit=None)
  limit=N    -> N pages of 20 interests (the whole list is about 205 pages) plus the newest register snapshot zip
  limit=None -> all interests pages, the registers list and every snapshot zip, resumable
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://interests-api.parliament.uk/api/v1/"
TAKE = 20  # the API caps a page at 20 items


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    (out / "interests").mkdir(parents=True, exist_ok=True)
    files, n, skip, pages = [], 0, 0, 0
    while limit is None or pages < limit:
        dest = out / "interests" / ("page-%06d.jsonl" % skip)
        d = http.get_json(BASE + "Interests", params={"skip": skip, "take": TAKE})
        rows = d.get("items") or []
        if not rows:
            break
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
        skip += len(rows)
        pages += 1
        if skip >= d.get("totalResults", 0):
            break
    regs = http.get_json(BASE + "Registers", params={"skip": 0, "take": 100})
    (out / "registers.json").write_text(json.dumps(regs, ensure_ascii=False), encoding="utf-8")
    (out / "register_csv").mkdir(exist_ok=True)
    items = regs.get("items", [])
    for reg in items[:1] if limit is not None else items:
        z = out / "register_csv" / ("%d.zip" % reg["id"])
        if not z.exists():
            http.download(BASE + "Interests/csv", z, params={"registerId": reg["id"]})
        files.append(str(z))
    return {
        "files": files[:20],
        "records": n,
        "notes": "%d interests plus %d register snapshot zips" % (n, 1 if limit is not None else len(items)),
    }

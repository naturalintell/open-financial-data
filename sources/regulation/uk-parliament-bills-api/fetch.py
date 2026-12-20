"""Fetch uk-parliament-bills-api: every Bill in the UK Parliament Bills API (bills-api.parliament.uk).

  list:         /api/v1/Bills?take=100&skip=N       (all bills, all sessions)
  per bill:     /api/v1/Bills/{id}                  long title, summary, sponsors, current stage
                /api/v1/Bills/{id}/Stages           every stage and sitting date
                /api/v1/Bills/{id}/Publications     links to bill text, explanatory notes, amendment papers, briefings

Output: bills.jsonl, one object per bill {"bill": ..., "stages": ..., "publications": ...}, written to a
.part file and renamed when complete.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recently updated bills
  limit=None -> all bills (about 4,100); resumable at the bill level via the .part file
"""

import json
from pathlib import Path

from ofd import http

API = "https://bills-api.parliament.uk/api/v1/Bills"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / "bills.jsonl"
    part = out_dir / "bills.jsonl.part"
    seen = set()
    if part.exists():
        for line in part.read_text(encoding="utf-8").splitlines():
            try:
                seen.add(json.loads(line)["bill"]["billId"])
            except (ValueError, KeyError):
                pass
    skip, n = 0, 0
    size = min(100, limit) if limit else 100
    with open(part, "a", encoding="utf-8") as fh:
        while True:
            page = http.get_json(API, params={"take": size, "skip": skip, "SortOrder": "DateUpdatedDescending"})
            items = page.get("items") or []
            for it in items:
                bid = it["billId"]
                if bid not in seen:
                    rec = {
                        "bill": http.get_json("%s/%d" % (API, bid)),
                        "stages": http.get_json("%s/%d/Stages" % (API, bid)),
                        "publications": http.get_json("%s/%d/Publications" % (API, bid)),
                    }
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    seen.add(bid)
                n += 1
                if limit and n >= limit:
                    break
            skip += size
            if (limit and n >= limit) or len(items) < size or skip >= page.get("totalResults", 0):
                break
    part.replace(final)
    return {"files": [str(final)], "records": n, "notes": "%d bills with stages and publications" % n}

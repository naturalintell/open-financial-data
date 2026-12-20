"""Fetch ny-jcope-lobbying: New York State lobbying filings (COELIG, formerly JCOPE) on data.ny.gov (Socrata SODA).

Datasets (all "Beginning 2019" consolidated tables, one row per filing line item):
  se5j-cmbb  Lobbyist Statement of Registration (clients, lobbying subjects, bill numbers in "focus")
  t9kf-dqbc  Lobbyist Bi-Monthly Reports (compensation, expenses, parties lobbied)
  qym9-xzj6  Client Semi-Annual Report (client-side spend, subjects, focus)
  i574-v3dp  Disbursement of Public Monies Bi-Monthly Report
  2pde-cfs9  Public Corporation Statement of Registration
  ffd8-nyat  Public Corporation Bi-Monthly Report
  m8it-6x3c, 238s-kr2h  small disclosure indices

fetch(out_dir, limit=None)
  limit=N    -> sample: N rows of each dataset (one SODA request each)
  limit=None -> every dataset in 50,000-row pages ordered by :id; resumable (existing page files skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://data.ny.gov/resource/%s.json"
DATASETS = ["se5j-cmbb", "t9kf-dqbc", "qym9-xzj6", "i574-v3dp", "2pde-cfs9", "ffd8-nyat", "m8it-6x3c", "238s-kr2h"]
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, total = [], 0
    for ds in DATASETS:
        d = out_dir / ds
        d.mkdir(parents=True, exist_ok=True)
        offset, page = 0, 0
        while True:
            size = PAGE if limit is None else limit
            dest = d / ("page-%05d.jsonl" % page)
            if dest.exists():
                n = sum(1 for _ in dest.open("rb"))
            else:
                rows = http.get_json(BASE % ds, params={"$limit": size, "$offset": offset, "$order": ":id"}, timeout=300)
                n = len(rows)
                if n == 0:
                    break
                dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            files.append(str(dest))
            total += n
            if limit is not None or n < size:
                break
            offset += size
            page += 1
    return {"files": files[:50], "records": total, "notes": "SODA pages of %s rows" % (limit or PAGE)}

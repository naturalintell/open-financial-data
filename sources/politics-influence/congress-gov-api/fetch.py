"""Fetch congress-gov-api: Congress.gov API v3 (Library of Congress), the parts govinfo bulk does not carry.

Needs a free api.data.gov key in CONGRESS_API_KEY. Endpoints (250 rows per page, offset paging):
  committee-meeting/{congress}    committee meetings with witnesses, documents, related bills (115th onward)
  hearing/{congress}              hearings with jacket numbers and links to the printed transcript
  committee-report/{congress}     House/Senate committee reports (e.g. H. Rept. 118-xx)
  summaries/{congress}            CRS bill summaries (text) with action date
  law/{congress}                  enacted public and private laws with their bill of origin
  bill/{congress}                 bill list (each item links to actions, cosponsors, subjects, texts)
  committee                       committee list with parent/sub-committee structure

fetch(out_dir, limit=None)
  limit=N    -> sample: N rows of each endpoint for the 118th Congress
  limit=None -> Congresses 93..current for bill/summaries/law, 104.. for committee-report, 115..current for hearings and committee meetings; resumable per page
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://api.congress.gov/v3/"
PAGE = 250
FIRST = {"bill": 93, "summaries": 93, "law": 93, "committee-report": 104, "hearing": 115, "committee-meeting": 115}
CURRENT = 119


def _pages(key, path, dest_dir, max_rows):
    dest_dir.mkdir(parents=True, exist_ok=True)
    rows, offset, files = 0, 0, []
    while max_rows is None or rows < max_rows:
        dest = dest_dir / ("offset-%06d.json" % offset)
        size = PAGE if max_rows is None else min(PAGE, max_rows - rows)
        if dest.exists():
            data = json.loads(dest.read_text(encoding="utf-8"))
        else:
            data = http.get_json(API + path, params={"api_key": key, "format": "json", "limit": size, "offset": offset})
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        items = [v for k, v in data.items() if isinstance(v, list)]
        n = len(items[0]) if items else 0
        files.append(str(dest))
        rows += n
        if n < size:
            break
        offset += size
    return rows, files


def fetch(out_dir, limit=None):
    key = config.require("CONGRESS_API_KEY", "Free key: https://api.congress.gov/sign-up/")
    out_dir = Path(out_dir)
    files, total = [], 0
    if limit is not None:
        for ep in FIRST:
            n, f = _pages(key, "%s/118" % ep, out_dir / ep / "118", limit)
            total += n
            files += f
        n, f = _pages(key, "committee", out_dir / "committee", limit)
        return {"files": files + f, "records": total + n, "notes": "sample: 118th Congress"}
    n, f = _pages(key, "committee", out_dir / "committee", None)
    total += n
    files += f
    for ep, first in FIRST.items():
        for c in range(CURRENT, first - 1, -1):
            n, f = _pages(key, "%s/%d" % (ep, c), out_dir / ep / str(c), None)
            total += n
            files += f
    return {"files": files[:50], "records": total, "notes": "list pages; follow each item's url for detail records"}

"""Fetch fdic-bankfind-history: structure-change events (mergers, charter changes, relocations, name changes, failures) for every FDIC institution and branch.

FDIC BankFind Suite API (history); about 586,000 rows.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows
  limit=None -> every row, paged 10,000 at a time into files of up to 50000 rows (resumable by file)
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.fdic.gov/banks/history"
PAGE = 10000
CHUNK = 50000  # rows per output file
SORT = "TRANSNUM"  # not unique, but ID is not sortable; verified stable (586,184 distinct IDs over all pages)


def _page(offset, size):
    return http.get_json(API, params={"limit": size, "offset": offset, "sort_by": SORT, "sort_order": "ASC", "format": "json"})


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    first = _page(0, PAGE if limit is None else min(PAGE, limit))
    total = (first.get("meta") or {}).get("total", 0)
    want = total if limit is None else min(limit, total)
    files, n = [], 0
    for start in range(0, want, CHUNK):
        dest = out_dir / ("history_%07d.jsonl" % start)
        end = min(start + CHUNK, want)
        if limit is None and dest.exists():
            files.append(str(dest))
            n += end - start
            continue
        tmp = dest.with_name(dest.name + ".part")
        got = 0
        with open(tmp, "w", encoding="utf-8") as fh:
            offset = start
            while offset < end:
                size = min(PAGE, end - offset)
                page = first if (offset == 0 and size == len(first.get("data") or [])) else _page(offset, size)
                rows = page.get("data") or []
                if not rows:
                    break
                for row in rows:
                    fh.write(json.dumps(row.get("data", row), ensure_ascii=False) + "\n")
                got += len(rows)
                offset += len(rows)
        tmp.replace(dest)
        files.append(str(dest))
        n += got
    return {"files": files, "records": n, "notes": "API reports %s rows in total" % total}

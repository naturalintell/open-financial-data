"""Fetch fdic-bankfind-demographics: quarterly institution demographics (offices, charter, regulator, geography, structure flags) for every FDIC-insured institution.

FDIC BankFind Suite API (demographics), partitioned by quarter-end report date (REPDTE) so every request stays
inside the 10,000-row page limit.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest partition only, first N rows
  limit=None -> every partition from 1984 to today, one JSON-lines file each (resumable:
                finished partitions are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api.fdic.gov/banks/demographics"
PAGE = 10000
FIRST = 1984


def _partitions():
    """Yield (label, filter-string), newest first."""
    d = dt.date.today()
    y, q = d.year, (d.month - 1) // 3 + 1
    while y >= FIRST:
        end = {1: "0331", 2: "0630", 3: "0930", 4: "1231"}[q]
        yield "%d%s" % (y, end), "REPDTE:%d%s" % (y, end)
        q -= 1
        if q == 0:
            y, q = y - 1, 4


def _fetch_partition(flt, fh, remaining):
    offset, n = 0, 0
    while True:
        size = PAGE if remaining is None else min(PAGE, remaining - n)
        if size <= 0:
            break
        page = http.get_json(
            API, params={"filters": flt, "limit": size, "offset": offset, "sort_by": "CERT", "sort_order": "ASC", "format": "json"}
        )
        rows = page.get("data") or []
        for row in rows:
            fh.write(json.dumps(row.get("data", row), ensure_ascii=False) + "\n")
            n += 1
        offset += len(rows)
        total = (page.get("meta") or {}).get("total", 0)
        if not rows or offset >= total:
            break
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, empty = [], 0, 0
    for label, flt in _partitions():
        dest = out_dir / ("demographics_%s.jsonl" % label)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        tmp = dest.with_name(dest.name + ".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            got = _fetch_partition(flt, fh, limit)
        if got == 0:
            tmp.unlink()
            empty += 1
            if limit is not None and empty < 12:
                continue  # newest period may not be published yet
            if limit is not None:
                break
            continue
        tmp.replace(dest)
        files.append(str(dest))
        n += got
        if limit is not None:
            break
    return {"files": files, "records": n, "notes": "one file per quarter"}

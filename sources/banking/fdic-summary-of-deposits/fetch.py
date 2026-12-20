"""Fetch fdic-summary-of-deposits: annual Summary of Deposits, one row per bank branch per year.

FDIC BankFind Suite API (sod), partitioned by survey YEAR so every request stays
inside the 10,000-row page limit.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest partition only, first N rows
  limit=None -> every partition from 1994 to today, one JSON-lines file each (resumable:
                finished partitions are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api.fdic.gov/banks/sod"
PAGE = 10000
FIRST = 1994


def _partitions():
    """Yield (label, filter-string), newest first."""
    for y in range(dt.date.today().year, FIRST - 1, -1):
        yield str(y), "YEAR:%d" % y


def _fetch_partition(flt, fh, remaining):
    offset, n = 0, 0
    while True:
        size = PAGE if remaining is None else min(PAGE, remaining - n)
        if size <= 0:
            break
        page = http.get_json(
            API, params={"filters": flt, "limit": size, "offset": offset, "sort_by": "UNINUMBR", "sort_order": "ASC", "format": "json"}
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
        dest = out_dir / ("sod_%s.jsonl" % label)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        tmp = dest.with_name(dest.name + ".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            got = _fetch_partition(flt, fh, limit)
        if got == 0:
            tmp.unlink()
            empty += 1
            if limit is not None and empty < 4:
                continue  # newest period may not be published yet
            if limit is not None:
                break
            continue
        tmp.replace(dest)
        files.append(str(dest))
        n += got
        if limit is not None:
            break
    return {"files": files, "records": n, "notes": "one file per June 30 survey year"}

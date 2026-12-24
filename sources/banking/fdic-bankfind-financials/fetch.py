"""Fetch fdic-bankfind-financials: quarterly Reports of Condition and Income (SDI) for every FDIC-insured institution.

FDIC BankFind Suite API (financials), partitioned by quarter-end report date (REPDTE).

The API returns only ~161 headline fields per row unless `fields=` is given. The full Statistics on
Depository Institutions record has 2,377 fields (names listed in fields.txt, taken from
https://api.fdic.gov/banks/docs/risview_properties.yaml), too many for one URL, so each page of rows is
requested in four field chunks (same filters, sort and offset) and merged on the row ID.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest partition only, first N rows
  limit=None -> every partition from 1984 to today, one JSON-lines file each (resumable:
                finished partitions are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api.fdic.gov/banks/financials"
PAGE = 500  # rows per request, the most the API allows; each row is ~50 KB with all fields
FIELDS = (Path(__file__).resolve().parent / "fields.txt").read_text().split(",")
CHUNK = 600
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
        merged, total = {}, 0
        for i in range(0, len(FIELDS), CHUNK):
            page = http.get_json(
                API,
                params={
                    "filters": flt,
                    "limit": size,
                    "offset": offset,
                    "fields": ",".join(["CERT"] + FIELDS[i : i + CHUNK]),
                    "sort_by": "CERT",
                    "sort_order": "ASC",
                    "format": "json",
                },
                timeout=180,
            )
            total = (page.get("meta") or {}).get("total", 0)
            for row in page.get("data") or []:
                d = row.get("data", row)
                merged.setdefault(d.get("ID") or d.get("CERT"), {}).update(d)
        if not merged:
            break
        for d in merged.values():
            d = {k: v for k, v in d.items() if v is not None}  # drop nulls: ~45% of the 2,377 fields are empty per row
            fh.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")
            n += 1
        offset += len(merged)
        if offset >= total:
            break
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, empty = [], 0, 0
    for label, flt in _partitions():
        dest = out_dir / ("financials_%s.jsonl" % label)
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
    return {"files": files, "records": n, "notes": "one file per quarter; all 2,377 SDI fields per row (null fields dropped)"}

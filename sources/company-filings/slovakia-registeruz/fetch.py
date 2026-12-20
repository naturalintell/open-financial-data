"""Fetch slovakia-registeruz: Register uctovnych zavierok (Slovak Register of Financial Statements).

Keyless JSON API of the Slovak Ministry of Finance (https://www.registeruz.sk/cruz-public/swagger-ui.html).
List endpoints return ids changed since a date (max 10,000 per call, paged with pokracovat-za-id); detail
endpoints return the entity (ICO, DIC, NACE, city), the statement header, each statement's tables (balance
sheet, P&L; "obsah") and attachments metadata (PDF annual reports and statements).

Output: zavierky/<year-of-last-change>.jsonl, one line per statement:
  {"zavierka": {...}, "vykazy": [...], "jednotka": {...}}   (jednotka = accounting unit, fetched once per run)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N statements changed since 2026-12-01 ... (recent changes)
  limit=None -> every statement changed since 2000-01-01 in pages of 1,000 ids (resumable: last id in cursor.txt)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

A = "https://www.registeruz.sk/cruz-public/api/"


def _one(kind, i):
    try:
        return http.get_json(A + kind, params={"id": i})
    except http.FetchError as e:
        if e.status in (404, 500):
            return None
        raise


def _record(zid, units):
    z = _one("uctovna-zavierka", zid)
    if not z:
        return None
    vykazy = [v for v in (_one("uctovny-vykaz", v) for v in z.get("idUctovnychVykazov") or []) if v]
    uj = z.get("idUJ")
    if uj and uj not in units:
        units[uj] = _one("uctovna-jednotka", uj)
    return {"zavierka": z, "vykazy": vykazy, "jednotka": units.get(uj)}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "zavierky").mkdir(parents=True, exist_ok=True)
    units, n = {}, 0
    if limit is not None:
        since = (dt.date.today() - dt.timedelta(days=10)).isoformat()
        d = http.get_json(A + "uctovne-zavierky", params={"zmenene-od": since, "max-zaznamov": limit})
        dest = out_dir / "zavierky" / "sample.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            for zid in d.get("id", [])[:limit]:
                rec = _record(zid, units)
                if rec:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    n += 1
        return {"files": [str(dest)], "records": n, "notes": "%d statements (changed since %s)" % (n, since)}
    cur_f = out_dir / "cursor.txt"
    cursor = int(cur_f.read_text()) if cur_f.exists() else None
    while True:
        params = {"zmenene-od": "2000-01-01", "max-zaznamov": 1000}
        if cursor:
            params["pokracovat-za-id"] = cursor
        d = http.get_json(A + "uctovne-zavierky", params=params)
        ids = d.get("id") or []
        if not ids:
            break
        with open(out_dir / "zavierky" / ("%d.jsonl" % (ids[0] // 100000)), "a", encoding="utf-8") as fh:
            for zid in ids:
                rec = _record(zid, units)
                if rec:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    n += 1
        cursor = ids[-1]
        cur_f.write_text(str(cursor))
        if not d.get("existujeDalsieId"):
            break
    return {"files": [str(p) for p in sorted((out_dir / "zavierky").glob("*.jsonl"))][:20], "records": n, "notes": "%d statements" % n}

"""Fetch singstat-table-builder: Singapore Department of Statistics (SingStat) Table Builder API, keyless JSON.

~2,800 time-series tables (national accounts, CPI, labour, trade, financial/monetary aggregates, population, business, housing).
Discovery: /api/table/resourceid?keyword=<kw>&searchOption=title (the keyword is required, so a few vowels are unioned to cover every title).
Data: /api/table/tabledata/{id} (the whole table, rows = series, columns = periods) and /api/table/metadata/{id}.
Saved files:
  catalogue.jsonl          one line per table: id, title, theme, subject, topic, tableType
  data/{id}.json           tabledata response (series with period/value pairs)
  meta/{id}.json           metadata response
  data/_failed.txt         tables that errored

SingStat's gateway returns HTTP 403 when requests come faster than a few per second, so this fetcher pauses 1.5 s between calls.

fetch(out_dir, limit=None)
  limit=N    -> sample: N tables (prices, GDP, trade, money first)
  limit=None -> every table, data and metadata; resumable by file
"""

import json
import re
import socket
import time
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

API = "https://tablebuilder.singstat.gov.sg/api/table"
KEYWORDS = ["a", "e", "i", "o", "u"]
PAUSE = 1.5
PREFER = re.compile(r"consumer price|gross domestic|exports|money supply|exchange rate|interest rate|unemployment|manufactur|retail", re.I)


def catalogue():
    out = {}
    for kw in KEYWORDS:
        time.sleep(PAUSE)
        d = http.get_json(API + "/resourceid", params={"keyword": kw, "searchOption": "title"}, timeout=120)
        for r in d.get("Data", {}).get("records", []):
            out[r["id"]] = r
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("data", "meta"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    cat = catalogue()
    if not cat:
        raise RuntimeError("no tables found (API changed?)")
    (out_dir / "catalogue.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in cat.values()) + "\n", encoding="utf-8")
    ids = sorted(cat, key=lambda i: (0 if cat[i].get("tableType") == "time series" and PREFER.search(cat[i].get("title", "")) else 1, i))
    if limit is not None:
        ids = ids[:limit]
    files, failed, series = [str(out_dir / "catalogue.jsonl")], [], 0
    for tid in ids:
        dest = out_dir / "data" / (tid + ".json")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        try:
            time.sleep(PAUSE)
            data = http.get_text("%s/tabledata/%s" % (API, tid), timeout=180)
            time.sleep(PAUSE)
            meta = http.get_text("%s/metadata/%s" % (API, tid), timeout=180)
            obj = json.loads(data)
            if obj.get("StatusCode") not in (200, None) or not obj.get("Data"):
                raise http.FetchError("empty or error payload: %s" % data[:100])
        except (http.FetchError, ValueError) as e:
            failed.append("%s\t%s" % (tid, str(e)[:160].replace("\n", " ")))
            continue
        dest.write_text(data, encoding="utf-8")
        (out_dir / "meta" / (tid + ".json")).write_text(meta, encoding="utf-8")
        files.append(str(dest))
        series += len(obj["Data"].get("row", []))
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": series, "notes": "%d of %d tables ok, %d series rows" % (len(ids) - len(failed), len(ids), series)}

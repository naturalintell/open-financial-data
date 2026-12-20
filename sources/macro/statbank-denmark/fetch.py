"""Fetch statbank-denmark: Statistics Denmark (Danmarks Statistik) StatBank API, keyless (api.statbank.dk/v1).

~2,300 tables (national accounts, prices, labour, public finance, balance of payments, business statistics, housing, population).
tables -> tableinfo -> data (format BULK = semicolon CSV with labels).
Saved files:
  structure/tables.json        catalogue (id, text, unit, updated, first/last period, variable names)
  info/{id}.json               tableinfo (description, variables with all their values, documentation links)
  data/{id}.csv                full table as BULK CSV (semicolon separated, labels in English)
  data/_failed.txt             tables that errored

fetch(out_dir, limit=None)
  limit=N    -> sample: N tables (price, GDP, labour, public finance first), latest 3 periods only
  limit=None -> every table in full (split into time windows if the API refuses the size), resumable by file
"""

import json
import re
import socket
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

API = "https://api.statbank.dk/v1"
PREFER = re.compile(
    r"consumer price|gross domestic|national account|unemployment|balance of payments|government|interest rate|foreign trade|house price|wage",
    re.I,
)
SAMPLE_PERIODS = 3


def _data(table, time_id, time_values):
    body = {
        "table": table,
        "format": "BULK",
        "lang": "en",
        "variables": [{"code": time_id, "values": time_values}, {"code": "*", "values": ["*"]}],
    }
    return http.request(API + "/data", json_body=body, method="POST", timeout=600).content


def table_csv(tid, info, sample):
    tv = next((v for v in info["variables"] if v.get("time")), None)
    if tv is None:
        body = {"table": tid, "format": "BULK", "lang": "en", "variables": [{"code": "*", "values": ["*"]}]}
        return http.request(API + "/data", json_body=body, method="POST", timeout=600).content
    ids = [v["id"] for v in tv["values"]]
    if sample:
        return _data(tid, tv["id"], ids[-SAMPLE_PERIODS:])
    try:
        return _data(tid, tv["id"], ["*"])
    except http.FetchError as e:
        if e.status not in (400, 413, 500, 502, 503, 504) or len(ids) < 2:
            raise
    out, i, step = [], 0, max(1, len(ids) // 8)
    while i < len(ids):
        part = ids[i : i + step]
        try:
            chunk = _data(tid, tv["id"], part)
        except http.FetchError:
            if len(part) > 1:
                step = max(1, len(part) // 2)
                continue
            raise
        out.append(chunk if not out else (chunk.split(b"\n", 1)[1] if b"\n" in chunk else b""))
        i += len(part)
    return b"".join(out)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("structure", "info", "data"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    tables = http.get_json(API + "/tables", params={"format": "JSON", "lang": "en"}, timeout=120)
    if not tables:
        raise RuntimeError("no tables returned (API changed?)")
    (out_dir / "structure" / "tables.json").write_text(json.dumps(tables, ensure_ascii=False), encoding="utf-8")
    ids = [t["id"] for t in tables]
    if limit is not None:
        ids = [t["id"] for t in sorted(tables, key=lambda t: (0 if PREFER.search(t.get("text", "")) and t.get("active") else 1, t["id"]))][
            :limit
        ]
    files, failed, rows = [str(out_dir / "structure" / "tables.json")], [], 0
    for tid in ids:
        dest = out_dir / "data" / (tid + ".csv")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        try:
            info = http.request(API + "/tableinfo", json_body={"table": tid, "lang": "en"}, method="POST", timeout=120).json()
            (out_dir / "info" / (tid + ".json")).write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
            dest.write_bytes(table_csv(tid, info, limit is not None))
        except (http.FetchError, ValueError, KeyError) as e:
            failed.append("%s\t%s" % (tid, str(e)[:160].replace("\n", " ")))
            continue
        files.append(str(dest))
        rows += max(0, dest.read_bytes().count(b"\n") - 1)
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": rows, "notes": "%d of %d tables ok, %d rows" % (len(ids) - len(failed), len(ids), rows)}

"""Fetch cboe-historical-data: Cboe's free historical index series, index definitions and options volume / put-call ratios.

  definitions/all_indices.json            2,500+ Cboe index definitions (symbol, name, long description, launch date)
  indices/{SYMBOL}_History.csv            daily history (OHLC or close) for each index that has a public file
                                          (VIX family, SKEW, VVIX, PUT, BXM, BFLY, COR1M, option strategy indices ...)
  put_call/{total,equity,index,vix,spx,etp}pc.csv   daily options volume and put/call ratios by product group

fetch(out_dir, limit=None)
  limit=N    -> sample mode: definitions, all put/call files, and the first N index histories
                (VIX family first, then in definition order)
  limit=None -> every index in the definitions that has a history file (403 = no file; skipped), resumable
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://cdn.cboe.com/"
DEFS = BASE + "api/global/us_indices/definitions/all_indices.json"
HIST = BASE + "api/global/us_indices/daily_prices/%s_History.csv"
PC = BASE + "resources/options/volume_and_call_put_ratios/%spc.csv"
PRIORITY = [
    "VIX",
    "VIX9D",
    "VIX3M",
    "VIX6M",
    "VIX1D",
    "VVIX",
    "SKEW",
    "VXN",
    "RVX",
    "OVX",
    "GVZ",
    "VXD",
    "PUT",
    "BXM",
    "BFLY",
    "COR1M",
    "COR3M",
]


def _save(url, dest):
    if dest.exists():
        return True
    try:
        r = http.get(url, retries=1)
    except http.FetchError as e:
        if e.status in (403, 404):
            return False
        raise
    if r.content[:5] in (b"<?xml", b"<!DOC", b"<html"):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.content)
    return True


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    defs = out_dir / "definitions" / "all_indices.json"
    if not _save(DEFS, defs):
        raise http.FetchError("index definitions not available", None, DEFS)
    files.append(str(defs))
    symbols = [d.get("index_symbol") for d in json.loads(defs.read_text(encoding="utf-8")) if d.get("index_symbol")]
    ordered = [s for s in PRIORITY if s in symbols] + [s for s in symbols if s not in PRIORITY]
    for kind in ("total", "equity", "index", "vix", "spx", "etp"):
        dest = out_dir / "put_call" / (kind + "pc.csv")
        if _save(PC % kind, dest):
            files.append(str(dest))
            rows += dest.read_bytes().count(b"\n")
    got = 0
    for sym in ordered:
        if limit is not None and got >= limit:
            break
        dest = out_dir / "indices" / (sym + "_History.csv")
        if _save(HIST % sym, dest):
            files.append(str(dest))
            rows += dest.read_bytes().count(b"\n")
            got += 1
    return {"files": files[:30], "records": rows, "notes": "%d index history files of %d defined indices" % (got, len(symbols))}

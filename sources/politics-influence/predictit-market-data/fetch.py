"""Fetch predictit-market-data: PredictIt political prediction markets, current snapshot.

Keyless public endpoint https://www.predictit.org/api/marketdata/all/ returns every open market with its
contracts, last trade price and best bid/ask in one JSON document (about 370 KB, about 150 markets).
There is no history endpoint, so the full run is a snapshot; run it on a schedule to build a time series.

Output: snapshots/<UTC timestamp>.json (raw document) and markets.jsonl (one market per line for this snapshot)
fetch(out_dir, limit=None)
  limit=N    -> same single request, but only the first N markets are written to markets.jsonl
  limit=None -> the whole snapshot
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

URL = "https://www.predictit.org/api/marketdata/all/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "snapshots").mkdir(parents=True, exist_ok=True)
    doc = http.get_json(URL)
    markets = doc.get("markets") or []
    if limit is not None:
        markets = markets[:limit]
    ts = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    snap = out_dir / "snapshots" / (ts + ".json")
    snap.write_text(json.dumps({"markets": markets}, ensure_ascii=False), encoding="utf-8")
    lines = out_dir / "markets.jsonl"
    lines.write_text("".join(json.dumps(dict(m, snapshot_utc=ts), ensure_ascii=False) + "\n" for m in markets), encoding="utf-8")
    n_contracts = sum(len(m.get("contracts", [])) for m in markets)
    return {"files": [str(snap), str(lines)], "records": len(markets), "notes": "%d markets, %d contracts" % (len(markets), n_contracts)}

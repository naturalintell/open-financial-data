"""Fetch polymarket-price-history: implied-probability time series for Polymarket outcome tokens.

The legacy CLOB /prices-history route was retired; the replacement is keyless:
  GET https://data-api.polymarket.com/v2/prices-history?token_id=<clobTokenId>&interval=max&fidelity=1440
returns {"data": [{"timestamp", "price", "resolution_seconds"}], "pagination": {...}} (price = YES probability in 0-1).
Token ids come from the Gamma markets API (clobTokenIds, a JSON string with the Yes and No token), which is what
polymarket-gamma-markets catalogues. Markets are walked by descending traded volume so the liquid macro, election and
Fed markets come first; zero-volume markets are skipped.

Output: prices/<conditionId>.json = {"market": {...gamma fields...}, "token_id": ..., "history": [...]}.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N highest-volume closed markets
  limit=None -> every market with volume > 0, descending by volume (resumable: existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

GAMMA = "https://gamma-api.polymarket.com/markets/keyset"
PRICES = "https://data-api.polymarket.com/v2/prices-history"
KEEP = [
    "question",
    "conditionId",
    "slug",
    "startDate",
    "endDate",
    "closedTime",
    "volumeNum",
    "liquidityNum",
    "outcomes",
    "outcomePrices",
    "clobTokenIds",
    "events",
    "category",
]


def fetch(out_dir, limit=None):
    out = Path(out_dir) / "prices"
    out.mkdir(parents=True, exist_ok=True)
    files, points, markets, cursor = [], 0, 0, None
    while limit is None or markets < limit:
        params = {"limit": 100, "order": "volumeNum", "ascending": "false"}
        if limit is not None:
            params["closed"] = "true"
        if cursor:
            params["after_cursor"] = cursor
        page = http.get_json(GAMMA, params=params)
        batch = page.get("markets") or []
        if not batch:
            break
        for m in batch:
            if limit is not None and markets >= limit:
                break
            if not float(m.get("volumeNum") or 0) > 0:
                return {"files": files[:20], "records": points, "notes": "%d markets (reached zero volume)" % markets}
            try:
                tok = json.loads(m.get("clobTokenIds") or "[]")[0]
            except (ValueError, IndexError):
                continue
            dest = out / (m["conditionId"] + ".json")
            if not dest.exists():
                try:
                    h = http.get_json(PRICES, params={"token_id": tok, "interval": "max", "fidelity": 1440}).get("data") or []
                except http.FetchError:
                    continue
                dest.write_text(json.dumps({"market": {k: m.get(k) for k in KEEP}, "token_id": tok, "history": h}), encoding="utf-8")
                points += len(h)
            files.append(str(dest))
            markets += 1
        cursor = page.get("next_cursor")
        if not cursor:
            break
    return {"files": files[:20], "records": points, "notes": "%d markets, %d price points" % (markets, points)}

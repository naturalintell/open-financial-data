"""Fetch polymarket-gamma-markets: Polymarket prediction-market metadata (markets and events) from the public Gamma API.

https://gamma-api.polymarket.com is keyless. A market is one tradable question ("Xi Jinping out before 2027?") with its
resolution text, outcomes and prices, volume, liquidity, start/end dates, condition id and CLOB token ids; an event groups
related markets and carries tags (Politics, Elections, Fed, Crypto...). Keyset pagination only (offset is capped), 100 rows
per page, newest id first.

Output: markets/page-00001.jsonl ... and events/page-00001.jsonl (one JSON line per market / event), plus cursor.txt
files so an interrupted full run resumes where it stopped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N pages (100 rows each) of markets and 1 page of events
  limit=None -> every market and every event (resumable via the saved cursor)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://gamma-api.polymarket.com/"


def _crawl(kind, out_dir, max_pages):
    d = out_dir / kind
    d.mkdir(parents=True, exist_ok=True)
    state = d / "cursor.txt"
    cursor = state.read_text().strip() if state.exists() and max_pages is None else None
    page = len(list(d.glob("page-*.jsonl"))) if max_pages is None else 0
    rows, files = 0, []
    pages_done = 0
    while max_pages is None or pages_done < max_pages:
        params = {"limit": 100, "order": "id", "ascending": "false"}
        if cursor:
            params["after_cursor"] = cursor
        data = http.get_json(BASE + kind + "/keyset", params=params)
        items = data.get(kind) or []
        if not items:
            break
        page += 1
        pages_done += 1
        dest = d / ("page-%05d.jsonl" % page)
        dest.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
        rows += len(items)
        files.append(str(dest))
        cursor = data.get("next_cursor")
        if cursor:
            state.write_text(cursor)
        else:
            break
    return rows, files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n1, f1 = _crawl("markets", out_dir, limit)
    n2, f2 = _crawl("events", out_dir, 1 if limit is not None else None)
    return {"files": (f1 + f2)[:20], "records": n1 + n2, "notes": "%d markets, %d events" % (n1, n2)}

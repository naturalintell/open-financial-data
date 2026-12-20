"""Fetch manifold-markets: Manifold play-money prediction markets (questions) and every bet placed on them.

Keyless public API https://api.manifold.markets/v0 (documented at docs.manifold.markets/api):
  GET /markets?limit=1000&before=<id>   lite market records, newest first (question, creator, probability, volume, close time...)
  GET /bets?limit=1000&before=<id>      every bet across the site, newest first; each bet carries probBefore and probAfter,
                                        so the full probability path of any market can be rebuilt with a timestamp per move.
Output: markets/page-NNNNN.jsonl and bets/page-NNNNN.jsonl (1000 rows each) plus cursor.txt per kind for resuming.
Per-market question descriptions need GET /market/{id} (not crawled here; add as a second pass for chosen markets).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N pages (1000 rows) of markets and N pages of bets
  limit=None -> all markets and all bets, resumable from cursor.txt
"""

import json
from pathlib import Path

from ofd import http

B = "https://api.manifold.markets/v0/"


def _crawl(kind, out, max_pages):
    d = out / kind
    d.mkdir(parents=True, exist_ok=True)
    state = d / "cursor.txt"
    cursor = state.read_text().strip() if state.exists() and max_pages is None else None
    page = len(list(d.glob("page-*.jsonl"))) if max_pages is None else 0
    rows, files, done = 0, [], 0
    while max_pages is None or done < max_pages:
        params = {"limit": 1000}
        if cursor:
            params["before"] = cursor
        items = http.get_json(B + kind, params=params)
        if not items:
            break
        page += 1
        done += 1
        dest = d / ("page-%05d.jsonl" % page)
        dest.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
        rows += len(items)
        files.append(str(dest))
        cursor = items[-1]["id"]
        state.write_text(cursor)
        if len(items) < 1000:
            break
    return rows, files


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    n1, f1 = _crawl("markets", out, limit)
    n2, f2 = _crawl("bets", out, limit)
    return {"files": (f1 + f2)[:20], "records": n1 + n2, "notes": "%d markets, %d bets" % (n1, n2)}

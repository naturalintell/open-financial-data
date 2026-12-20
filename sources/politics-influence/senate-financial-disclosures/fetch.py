"""Fetch senate-financial-disclosures: Senate periodic transaction reports (stock trades) from public mirrors.

The primary system, https://efdsearch.senate.gov, needs a click-through agreement, a session cookie and CSRF token, and
answers HTTP 403 to plain clients, so it is NOT scraped here. Two keyless public mirrors of eFD periodic transaction
reports (PTRs) are used instead; both keep the eFD report URL on every row (provenance):

  senate-stock-watcher-data (GitHub, scraped from eFD, 2012 to early 2021, no licence stated, archived)
      aggregate/all_transactions_for_senators.json   one object per senator PTR filing with its transactions
  LuxAlgo/market-trackers-data (GitHub, CC0-1.0, parsed from eFD and the House Clerk, 2026 onward, daily CI)
      congress/trades/snapshot.json.gz              all congressional trades; rows with chamber == "senate" are kept

Gap: filings from March 2021 to mid 2026 and all annual financial disclosure reports are not in either mirror.

Output: senate-stock-watcher/ptr-filings.jsonl  (one line per PTR filing, transactions nested)
        market-trackers/senate-trades.jsonl      (one line per trade)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N PTR filings and first N trades
  limit=None -> every filing and every trade in both mirrors
"""

import gzip
import json
from pathlib import Path

from ofd import http

SSW = "https://raw.githubusercontent.com/timothycarambat/senate-stock-watcher-data/master/aggregate/all_transactions_for_senators.json"
LUX = "https://raw.githubusercontent.com/LuxAlgo/market-trackers-data/main/congress/trades/snapshot.json.gz"


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, records, trades = [], 0, 0
    filings = http.get_json(SSW)
    if limit is not None:
        filings = filings[:limit]
    dest = out_dir / "senate-stock-watcher" / "ptr-filings.jsonl"
    _write(dest, filings)
    files.append(str(dest))
    records += len(filings)
    trades += sum(len(f.get("transactions") or []) for f in filings)
    snap = json.loads(gzip.decompress(http.get(LUX).content).decode("utf-8"))
    senate = [r for r in snap if r.get("chamber") == "senate"]
    if limit is not None:
        senate = senate[:limit]
    dest = out_dir / "market-trackers" / "senate-trades.jsonl"
    _write(dest, senate)
    files.append(str(dest))
    records += len(senate)
    trades += len(senate)
    return {
        "files": files,
        "records": records,
        "notes": "%d PTR rows (filings + trades) from two public mirrors; primary eFD blocked; %d trades" % (records, trades),
    }

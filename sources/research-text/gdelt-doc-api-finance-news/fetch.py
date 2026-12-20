"""Fetch gdelt-doc-api-finance-news: GDELT DOC 2.0 API article lists (URL, title, source domain, language, country, date) for
finance-themed global news, optionally with tone timelines.

https://api.gdeltproject.org/api/v2/doc/doc?query=<q>&mode=artlist&maxrecords=250&format=json&startdatetime=YYYYMMDDHHMMSS&enddatetime=...
Themes: use GKG themes in the query, e.g. theme:ECON_STOCKMARKET, theme:ECON_INTEREST_RATE, theme:ECON_INFLATION,
theme:ECON_BANKRUPTCY, theme:WB_1104_CAPITAL_MARKETS. Window: rolling last 3 months only (older data -> GDELT GKG/Events
bulk files in the existing `gdelt` source). Rate limit: one request per 5 seconds; honour it (the API answers with a
plain-text warning otherwise). Returns metadata and links only, no article text; fetch the article URLs separately.

fetch(out_dir, limit=None)
  limit=N    -> N records of one theme (ECON_STOCKMARKET), one request.
  limit=None -> for each theme in THEMES, slide a 1-day window across the last 90 days, 250 records per request,
                6 s apart, resumable per (theme, window).
"""

import datetime as dt
import json
import time
from pathlib import Path

from ofd import http

API = "https://api.gdeltproject.org/api/v2/doc/doc"
THEMES = [
    "ECON_STOCKMARKET",
    "ECON_INTEREST_RATE",
    "ECON_INFLATION",
    "ECON_BANKRUPTCY",
    "ECON_CENTRALBANK",
    "ECON_OILPRICE",
    "ECON_DEBT",
    "ECON_MERGER",
    "ECON_EARNINGSREPORT",
    "WB_1104_CAPITAL_MARKETS",
    "ECON_CURRENCY_EXCHANGE_RATE",
    "ECON_HOUSING_PRICES",
    "ECON_TAXATION",
    "ECON_TRADE_DISPUTE",
    "ECON_BITCOIN",
]


def _call(theme, start=None, end=None, n=250):
    params = {"query": "theme:%s sourcelang:eng" % theme, "mode": "artlist", "format": "json", "maxrecords": n, "sort": "datedesc"}
    if start:
        params["startdatetime"], params["enddatetime"] = start, end
    for attempt in range(5):
        try:
            txt = http.get_text(API, params=params, timeout=90, retries=1)
        except http.FetchError as e:
            if e.status != 429:
                raise
            time.sleep(15 * (attempt + 1))  # throttled: honour the 1 request / 5 s rule with a longer pause
            continue
        if txt.lstrip().startswith("{"):
            return json.loads(txt).get("articles", [])
        time.sleep(8)  # rate-limit notice or empty reply: wait and retry
    return []


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        arts = _call(THEMES[0], n=min(limit, 250))
        dest = out_dir / "artlist_ECON_STOCKMARKET.jsonl"
        dest.write_text("".join(json.dumps(a) + "\n" for a in arts))
        return {"files": [str(dest)], "records": len(arts), "notes": "one request, theme ECON_STOCKMARKET"}
    today = dt.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    for theme in THEMES:
        for d in range(90):
            a = today - dt.timedelta(days=d + 1)
            b = a + dt.timedelta(days=1) - dt.timedelta(seconds=1)
            dest = out_dir / theme / ("%s.jsonl" % a.strftime("%Y%m%d"))
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            arts = _call(theme, a.strftime("%Y%m%d%H%M%S"), b.strftime("%Y%m%d%H%M%S"))
            dest.write_text("".join(json.dumps(x) + "\n" for x in arts))
            n += len(arts)
            files.append(str(dest))
            time.sleep(6)
    return {"files": files[:50], "records": n, "notes": "%d article records" % n}

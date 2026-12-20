"""Fetch moex-iss-market-history: Moscow Exchange ISS (Informational and Statistical Server) daily trading history.

Keyless web API, documented at https://www.moex.com/a2920. Served over plain http://iss.moex.com (the https endpoint presents a
certificate chain that standard trust stores reject, so http is used; the data is public and unauthenticated).
  /iss/history/engines/{engine}/markets/{market}/securities.json?date=YYYY-MM-DD&start=N   one row per security per date
      (OPEN, HIGH, LOW, CLOSE, VOLUME, VALUE, NUMTRADES, WAPRICE ...), 100 rows a page, history.cursor gives TOTAL
  /iss/history/engines/{engine}/markets/{market}/dates.json   first and last date available
  /iss/engines.json, /iss/engines/{engine}/markets.json, /iss/securities.json   reference data
Markets walked: stock/shares, stock/bonds, stock/index, currency/selt (FX), futures/forts.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: reference lists, plus the first N pages (100 securities each) of the 2024-01-09 history of all five
                markets (a fixed trading day so the sample is reproducible), as one JSON file per market-day. The ISS server is
                slow from outside Russia (several seconds a call), so a full day of the bond market (25 pages) is not sampled.
  limit=None -> every trading day from each market's first date to today (resumable: existing day files skipped);
                about 7,000 days x up to 45 pages
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

ISS = "http://iss.moex.com/iss"
MARKETS = [("stock", "shares"), ("stock", "bonds"), ("stock", "index"), ("currency", "selt"), ("futures", "forts")]


def _j(path, params=None):
    p = {"iss.meta": "off"}
    p.update(params or {})
    return http.get_json(ISS + path, params=p, retries=5)


def _history_day(engine, market, day, out_dir, files, max_pages=None):
    dest = Path(out_dir) / "history" / ("%s_%s" % (engine, market)) / (day + ".json")
    if dest.exists() and not max_pages:
        files.append(str(dest))
        return len(json.loads(dest.read_text()).get("data", []))
    base = "/history/engines/%s/markets/%s/securities.json" % (engine, market)
    columns, rows, start, pages = None, [], 0, 0
    while True:
        d = _j(base, {"date": day, "start": start})
        h = d["history"]
        columns = columns or h["columns"]
        rows.extend(h["data"])
        cur = d.get("history.cursor", {}).get("data", [[0, 0, 100]])[0]
        start += cur[2]
        pages += 1
        if not h["data"] or start >= cur[1] or (max_pages and pages >= max_pages):
            break
    if not rows:
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"columns": columns, "data": rows}, separators=(",", ":"), ensure_ascii=False))
    files.append(str(dest))
    return len(rows)


def _weekdays_back(end, n):
    d, out = end, []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= dt.timedelta(days=1)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for name, path in (("engines.json", "/engines.json"), ("markets_stock.json", "/engines/stock/markets.json")):
        dest = out_dir / name
        dest.write_text(json.dumps(_j(path), ensure_ascii=False))
        files.append(str(dest))
    if limit is not None:
        day = "2024-01-09"
        for engine, market in MARKETS:
            n += _history_day(engine, market, day, out_dir, files, max_pages=max(1, limit))
        return {
            "files": files,
            "records": n,
            "notes": "%d history rows: first %d pages of each of %d markets on %s" % (n, max(1, limit), len(MARKETS), day),
        }
    today = dt.date.today()
    for engine, market in MARKETS:
        dates = _j("/history/engines/%s/markets/%s/dates.json" % (engine, market))["dates"]["data"][0]
        d, last = dt.date.fromisoformat(dates[0]), min(dt.date.fromisoformat(dates[1]), today)
        while d <= last:
            if d.weekday() < 5:
                n += _history_day(engine, market, d.isoformat(), out_dir, files)
            d += dt.timedelta(days=1)
        files = files[-200:]
    return {"files": files, "records": n, "notes": "%d history rows" % n}

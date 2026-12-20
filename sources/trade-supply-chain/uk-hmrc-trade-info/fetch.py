"""Fetch uk-hmrc-trade-info: HMRC UK Trade Info (uktradeinfo.com) overseas trade statistics via the open OData API.

API root: https://api.uktradeinfo.com/  (OData v4, keyless, JSON; documented at https://developer.uktradeinfo.com/)
Reference sets (small, fetched whole): Commodity (CN8 + HS2/4/6 descriptions), Country, Port, SITC, Date, FlowType, Region.
Fact sets (large): OTS (overseas trade by CN8 commodity x country x flow x port, ~123M rows from 2000),
  RTS (regional trade by UK region and SITC, ~5.4M rows), Import / Export (trader x commodity x month, ~58M rows),
  Trader (651k VAT-registered traders: company name and address; the Trader sets are sparse by design).

The API caps a response at 30,000 rows and returns @odata.nextLink; deep $skip is very slow, so the fetcher walks one
month at a time ($filter=MonthId eq YYYYMM) and follows nextLink. The service rate-limits aggressively: the fetcher
keeps to about one request per second (a global 0.2s throttle plus a 0.8s pause).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: reference sets whole plus the first N rows of OTS, RTS, Import, Export and Trader
  limit=None -> reference sets plus every month (newest first) of OTS, RTS, Import, Export, resumable per month file,
                and the whole Trader set.
"""

import json
import time
from pathlib import Path

from ofd import http

BASE = "https://api.uktradeinfo.com/"
REFERENCE = ["Commodity", "Country", "Port", "SITC", "Date", "FlowType", "Region"]
FACTS = ["OTS", "RTS", "Import", "Export"]


def _get(url, params=None):
    time.sleep(0.8)
    return http.get_json(url, params=params, timeout=180)


def _pages(url, params, max_rows=None):
    """Yield rows following @odata.nextLink."""
    n = 0
    while url:
        body = _get(url, params)
        params = None
        for row in body.get("value", []):
            yield row
            n += 1
            if max_rows is not None and n >= max_rows:
                return
        url = body.get("@odata.nextLink")


def _write(path, rows):
    n = 0
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for name in REFERENCE:
        dest = out_dir / (name + ".jsonl")
        records += _write(dest, _pages(BASE + name, None))
        files.append(str(dest))
    months = sorted((int(d["MonthId"]) for d in _pages(BASE + "Date", {"$select": "MonthId"}) if d.get("MonthId")), reverse=True)
    if limit is not None:
        # a month about 14 months old: all fact sets are populated (RTS lags the most)
        idx = min(len(months) - 1, 12 + sum(1 for m in months if m > int(time.strftime("%Y%m"))) + 2)
        for name in FACTS + ["Trader"]:
            dest = out_dir / (name + "_sample.jsonl")
            params = {"$top": min(limit, 30000)}
            if name in ("OTS", "Import", "Export"):  # RTS lags a lot; take its first rows unfiltered
                params["$filter"] = "MonthId eq %d" % months[idx]
            records += _write(dest, _pages(BASE + name, params, max_rows=limit))
            files.append(str(dest))
        return {"files": files, "records": records, "notes": "month used for facts: %d" % months[idx]}
    dest = out_dir / "Trader.jsonl"
    if not dest.exists():
        records += _write(dest, _pages(BASE + "Trader", None))
    files.append(str(dest))
    for month in months:
        for name in FACTS:
            dest = out_dir / name / ("%s_%d.jsonl" % (name, month))
            if dest.exists():
                continue
            dest.parent.mkdir(exist_ok=True)
            tmp = dest.with_suffix(".part")
            records += _write(tmp, _pages(BASE + name, {"$filter": "MonthId eq %d" % month}))
            tmp.replace(dest)
            files.append(str(dest))
    return {"files": files[:30], "records": records, "notes": "%d months" % len(months)}

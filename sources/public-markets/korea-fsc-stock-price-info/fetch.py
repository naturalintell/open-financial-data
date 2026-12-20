"""Fetch korea-fsc-stock-price-info: Korea Financial Services Commission stock price information (data.go.kr).

Official open API GetStockSecuritiesInfoService_V2 (dataset 15094808): one row per KRX-listed security per trading day
with close, change, open, high, low, volume, value, shares and market cap. Operations fetched:
  getStockPriceInfo_V2                      KOSPI / KOSDAQ / KONEX shares
  getSecuritiesPriceInfo_V2                 beneficiary certificates (ETFs and similar)
  getPreemptiveRightCertificatePriceInfo_V2 / getPreemptiveRightSecuritiesPriceInfo_V2   rights (tiny)
The older path /1160100/service/GetStockSecuritiesInfoService/ answers NO_OPENAPI_SERVICE_ERROR (discontinued).
Needs a free data.go.kr service key (DATA_GO_KR_KEY); not testable without it. The dev key allows 10,000 calls per day.

fetch(out_dir, limit=None)
  limit=N    -> sample: N pages of 1000 rows of the shares operation for the last 10 days (written to sample/)
  limit=None -> every month back to 2013-01, all four operations, paged (resumable: a month file is only written
                once all its pages are in; re-run after the daily quota resets)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

BASE = "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V2/"
OPS = {
    "stock": "getStockPriceInfo_V2",
    "securities": "getSecuritiesPriceInfo_V2",
    "rights_certificate": "getPreemptiveRightCertificatePriceInfo_V2",
    "rights_securities": "getPreemptiveRightSecuritiesPriceInfo_V2",
}
START = dt.date(2013, 1, 1)
ROWS = 1000


def pull(key, op, begin, end, max_pages=None):
    """All rows with begin <= basDt < end (YYYYMMDD strings) for one operation, page by page."""
    items, page = [], 1
    while max_pages is None or page <= max_pages:
        try:
            r = http.get_json(
                BASE + OPS[op],
                params={"serviceKey": key, "resultType": "json", "numOfRows": ROWS, "pageNo": page, "beginBasDt": begin, "endBasDt": end},
            )
        except Exception as e:
            raise RuntimeError(
                "data.go.kr returned a non-JSON or error response (bad key, key not yet approved for this "
                "service, or daily quota of 10,000 calls reached): %s" % e
            )
        body = r["response"]["body"]
        got = (body.get("items") or {}).get("item", []) if body.get("items") else []
        if isinstance(got, dict):
            got = [got]
        items.extend(got)
        if page * ROWS >= int(body.get("totalCount", 0)):
            break
        page += 1
    return items


def write(dest, items):
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")


def fetch(out_dir, limit=None):
    key = config.require(
        "DATA_GO_KR_KEY",
        "Free key: https://www.data.go.kr/data/15094808/openapi.do (log in, press 'Request for use', copy the decoding key)",
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    today = dt.date.today()
    if limit is not None:
        begin = (today - dt.timedelta(days=10)).strftime("%Y%m%d")
        items = pull(key, "stock", begin, (today + dt.timedelta(days=1)).strftime("%Y%m%d"), max_pages=limit)
        dest = out_dir / "sample" / ("stock_since_%s.jsonl" % begin)
        write(dest, items)
        return {"files": [str(dest)], "records": len(items), "notes": "%d rows of the shares operation since %s" % (len(items), begin)}
    y, m = today.year, today.month
    while (y, m) >= (START.year, START.month):
        nm = (y + (m == 12), m % 12 + 1)
        begin, end = "%04d%02d01" % (y, m), "%04d%02d01" % nm
        for op in OPS:
            dest = out_dir / op / ("%04d" % y) / ("%04d%02d.jsonl" % (y, m))
            if dest.exists() and (y, m) != (today.year, today.month):
                files.append(str(dest))
                continue
            items = pull(key, op, begin, end)
            if items:
                write(dest, items)
                rows += len(items)
                files.append(str(dest))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return {"files": files[:50], "records": rows, "notes": "%d month files" % len(files)}

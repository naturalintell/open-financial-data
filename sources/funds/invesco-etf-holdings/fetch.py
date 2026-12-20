"""Fetch invesco-etf-holdings: full daily holdings of every Invesco US-listed ETF.

Two keyless JSON endpoints behind invesco.com's own product pages:
  1. product list : https://dng-api.invesco.com/product/search  (Solr; fq=accountType:ETF, country:US)
     -> ticker, CUSIP, ISIN, LEI, asset class, expense ratio per ETF.
  2. holdings     : https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/<CUSIP>/holdings/fund
                    ?idType=cusip&productType=ETF
     -> effectiveDate + one row per holding (ticker, issuerName, units, % of net assets, CUSIP, sector).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the product list plus holdings for the first N ETFs
  limit=None -> product list + holdings of every US ETF as of the latest business day. Files are dated
                by effectiveDate so repeated daily runs build history (existing files are skipped).
"""

import json
from pathlib import Path

from ofd import http

SEARCH = "https://dng-api.invesco.com/product/search"
HOLDINGS = "https://dng-api.invesco.com/cache/v1/accounts/en_US/shareclasses/%s/holdings/fund"
FIELDS = "title,ticker,cusip,isin,legalEntityIdentifier,assetClass,assetSubClass,strategy,investmentMethod,totalExpenseRatio,inceptionDate,url,shareClassStatus"


def list_etfs():
    out, start = [], 0
    while True:
        r = http.get_json(
            SEARCH,
            params={
                "q": "*",
                "fq": ["contentType:Product", "accountType:ETF", "country:US", "url:*financial-products*"],
                "fl": FIELDS,
                "rows": 200,
                "start": start,
                "sort": "ticker asc",
            },
        )
        docs = r["response"]["docs"]
        out.extend(docs)
        start += len(docs)
        if not docs or start >= r["response"]["numFound"]:
            break
    seen, uniq = set(), []
    for d in out:
        if d.get("cusip") and d["cusip"] not in seen:
            seen.add(d["cusip"])
            uniq.append(d)
    return uniq


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    etfs = list_etfs()
    (out_dir / "etf_list.json").write_text(json.dumps(etfs, indent=1), encoding="utf-8")
    files, rows, failed = [str(out_dir / "etf_list.json")], 0, []
    for d in etfs[: (limit if limit else len(etfs))]:
        try:
            h = http.get_json(HOLDINGS % d["cusip"], params={"idType": "cusip", "productType": "ETF"})
        except http.FetchError as e:
            failed.append("%s:%s" % (d.get("ticker"), e.status))
            continue
        h["_ticker"] = d.get("ticker")
        h["_name"] = d.get("title")
        dest = out_dir / ("%s_%s.json" % (d.get("ticker") or d["cusip"], h.get("effectiveDate", "undated")))
        if not dest.exists():
            dest.write_text(json.dumps(h), encoding="utf-8")
        files.append(str(dest))
        rows += len(h.get("holdings", []))
    return {
        "files": files[:30],
        "records": rows,
        "notes": "%d US ETFs listed; holdings failed for: %s" % (len(etfs), failed[:20] or "none"),
    }

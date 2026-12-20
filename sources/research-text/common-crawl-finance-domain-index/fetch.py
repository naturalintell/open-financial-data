"""Fetch common-crawl-finance-domain-index: Common Crawl URL index (CDX) restricted to a list of finance publishers
and issuer investor-relations hosts, plus the byte-range pointers needed to pull just those pages out of the WARCs.

Index API (official, keyless): https://index.commoncrawl.org/<crawl>-index?url=<pattern>&output=json&fl=url,timestamp,filename,offset,length,status,mime
  pattern: ir.tesla.com/*  |  *.fool.com  |  sec.gov/Archives/* ; paging with &page=N (see &showNumPages=true)
Record pull: GET https://data.commoncrawl.org/<filename> with  Range: bytes=<offset>-<offset+length-1>  returns one
  gzip member = one WARC record (headers + HTTP response + HTML).
The API is shared and sometimes answers 502/504; the helper retries, the full run should pause between pages. For bulk
work use the columnar index instead (s3://commoncrawl/cc-index/table/cc-main/warc/, Parquet, query with Athena/DuckDB).

fetch(out_dir, limit=None)
  limit=N    -> for the first 8 domains in DOMAINS, up to N index rows (JSON lines) from one crawl, and the WARC
                records of the first 3 rows (range requests).
  limit=None -> every domain x every crawl in collinfo.json, all result pages, resumable per (crawl, domain);
                WARC records are then fetched by the collection run from the saved offsets.
"""

import json
import re
import time
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://index.commoncrawl.org/"
DATA = "https://data.commoncrawl.org/"
FL = "url,timestamp,filename,offset,length,status,mime,languages"
# Publishers that allow CCBot (reuters.com, ft.com, wsj.com, bloomberg.com, nytimes.com disallow it and are absent).
DOMAINS = [
    "ir.tesla.com/*",
    "*.fool.com",
    "*.investopedia.com",
    "*.marketwatch.com",
    "*.cnbc.com",
    "*.seekingalpha.com",
    "*.morningstar.com",
    "*.kiplinger.com",
    "*.forbes.com",
    "*.barrons.com",
    "*.thestreet.com",
    "*.benzinga.com",
    "*.zacks.com",
    "*.nasdaq.com",
    "*.fortune.com",
    "*.economist.com",
    "*.finance.yahoo.com",
    "*.businesswire.com",
    "*.prnewswire.com",
    "*.globenewswire.com",
    "*.sec.gov",
    "*.federalreserve.gov",
    "*.imf.org",
    "*.bis.org",
    "*.ecb.europa.eu",
    "*.bankofengland.co.uk",
    "ir.apple.com/*",
    "investor.microsoft.com/*",
    "abc.xyz/investor/*",
    "ir.aboutamazon.com/*",
    "investors.coca-colacompany.com/*",
    "investor.nvidia.com/*",
    "*.moneycontrol.com",
    "*.economictimes.indiatimes.com",
    "*.caixin.com",
    "*.nikkei.com",
    "*.handelsblatt.com",
    "*.lesechos.fr",
]


def _crawls():
    """Crawl ids, newest first; falls back to the static listing when the shared index server refuses connections."""
    try:
        return [c["id"] for c in http.get_json(BASE + "collinfo.json", timeout=60, retries=1)]
    except http.FetchError:
        page = http.get_text(DATA + "crawl-data/index.html", timeout=120)
        return sorted(set(re.findall(r"CC-MAIN-20\d\d-\d\d", page)), reverse=True)


def _query(crawl, pattern, limit=None, page=None):
    # The CDX server rejects %2F / %2A, so the query string is built by hand with / and * left literal.
    q = "url=%s&output=json&fl=%s" % (urllib.parse.quote(pattern, safe="/*"), FL)
    if limit:
        q += "&limit=%d" % limit
    if page is not None:
        q += "&page=%d" % page
    r = None
    for attempt in range(4):  # the shared index gateway often answers 502/504; empty after 4 tries = treated as no data
        try:
            r = http.get(BASE + crawl + "-index?" + q, retries=3, timeout=180)
            break
        except http.FetchError as e:
            if e.status == 404:
                return []
            if e.status not in (500, 502, 503, 504):
                raise
            time.sleep(5 * (attempt + 1))
    if r is None:
        return []
    rows = []
    for line in r.text.splitlines():
        line = line.strip()
        if line.startswith("{") and '"message"' not in line[:12]:
            rows.append(json.loads(line))
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        crawl = "CC-MAIN-2025-30"
        picked = []
        for pat in DOMAINS[:8]:
            rows = _query(crawl, pat, limit=limit)
            n += len(rows)
            picked += rows
            dest = out_dir / ("cdx_%s_%s.jsonl" % (crawl, pat.replace("*", "").replace("/", "").strip(".")))
            dest.write_text("".join(json.dumps(r) + "\n" for r in rows))
            files.append(str(dest))
            time.sleep(1)
        got = 0
        for r in picked:
            if got >= 3 or r.get("status") != "200":
                continue
            off, ln = int(r["offset"]), int(r["length"])
            rec = http.get(DATA + r["filename"], headers={"Range": "bytes=%d-%d" % (off, off + ln - 1)}, timeout=120).content
            dest = out_dir / ("record_%d.warc.gz" % got)
            dest.write_bytes(rec)
            files.append(str(dest))
            got += 1
        return {
            "files": files,
            "records": n,
            "notes": "%d index rows over %d patterns plus %d WARC records pulled by range" % (n, min(8, len(DOMAINS)), got),
        }
    for crawl in _crawls():
        for pat in DOMAINS:
            dest = out_dir / crawl / ("%s.jsonl" % pat.replace("*", "").replace("/", "").strip("."))
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            page, rows_all = 0, []
            while True:
                rows = _query(crawl, pat, page=page)
                if not rows:
                    break
                rows_all += rows
                page += 1
                time.sleep(1)
                if page > 200:
                    break
            dest.write_text("".join(json.dumps(r) + "\n" for r in rows_all))
            n += len(rows_all)
    return {"files": files, "records": n, "notes": "index rows written per crawl and pattern"}

"""Fetch wayback-cdx-investor-relations: Internet Archive Wayback Machine captures of corporate investor-relations (IR)
sites, found through the keyless CDX API and pulled as raw archived HTML.

CDX:   http://web.archive.org/cdx/search/cdx?url=<host>/*&output=json&fl=timestamp,original,mimetype,statuscode,digest,length&filter=statuscode:200&collapse=digest
Page:  https://web.archive.org/web/<timestamp>id_/<original>   (id_ = original bytes without the Wayback toolbar)
IR hosts: investor.<co>.com, ir.<co>.com, <co>.com/investor-relations. The host list below is a seed; the scraping
session should generate it from sec-company-tickers (issuer website field in EDGAR submissions) per ticker.
Rate: archive.org asks for about 1 request per second per client; the helper throttles per host.

fetch(out_dir, limit=None)
  limit=N    -> N CDX rows (distinct digests) for each of the first 2 IR hosts, and the HTML of the first 3 captures.
  limit=None -> every distinct capture of every host in IR_HOSTS (all result pages), HTML downloaded for each,
                resumable (existing files skipped).
"""

import json
import time
import urllib.parse
from pathlib import Path

from ofd import http

CDX = "http://web.archive.org/cdx/search/cdx"
IR_HOSTS = [
    "ir.tesla.com",
    "investor.apple.com",
    "investor.nvidia.com",
    "investors.coca-colacompany.com",
    "investor.jpmorganchase.com",
    "investor.fb.com",
    "investor.visa.com",
    "ir.aboutamazon.com",
    "investors.berkshirehathaway.com",
    "investor.goldmansachs.com",
    "investor.walmart.com",
    "ir.netflix.net",
    "investor.exxonmobil.com",
    "ir.salesforce.com",
    "investor.ford.com",
    "investors.boeing.com",
    "investor.gm.com",
    "ir.intel.com",
    "investor.pfizer.com",
    "ir.paypal.com",
]
FL = "timestamp,original,mimetype,statuscode,digest,length"


def _rows(host, limit=None, offset=None):
    q = "url=%s/*&output=json&fl=%s&filter=statuscode:200&filter=mimetype:text/html&collapse=digest" % (urllib.parse.quote(host), FL)
    if limit:
        q += "&limit=%d" % limit
    if offset:
        q += "&offset=%d" % offset
    r = http.get(CDX + "?" + q, retries=5, timeout=180)
    txt = r.text.strip()
    if not txt:
        return []
    data = json.loads(txt)
    return [dict(zip(data[0], row)) for row in data[1:]]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, pages = [], 0, 0
    hosts = IR_HOSTS[:2] if limit is not None else IR_HOSTS
    picked = []
    for h in hosts:
        cached = out_dir / ("cdx_%s.jsonl" % h)
        if limit is None and cached.exists():  # resume: reuse the saved capture list; page downloads skip existing files
            picked += [(h, json.loads(x)) for x in cached.read_text().splitlines() if x.strip()]
            continue
        if limit is not None:
            rows = _rows(h, limit=limit)
        else:
            rows, off = [], 0
            while True:
                part = _rows(h, limit=50000, offset=off)
                rows += part
                if len(part) < 50000:
                    break
                off += 50000
                time.sleep(1)
        dest = cached
        dest.write_text("".join(json.dumps(r) + "\n" for r in rows))
        files.append(str(dest))
        n += len(rows)
        picked += [(h, r) for r in rows]
    want = picked[:3] if limit is not None else picked
    for h, r in want:
        dest = out_dir / h / ("%s_%s.html" % (r["timestamp"], urllib.parse.quote(r["original"], safe="")[:80]))
        if dest.exists():
            continue
        try:
            http.download("https://web.archive.org/web/%sid_/%s" % (r["timestamp"], r["original"]), dest, timeout=120)
        except http.FetchError:
            continue
        pages += 1
        if len(files) < 40:
            files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d CDX rows over %d hosts, %d archived pages downloaded" % (n, len(hosts), pages)}

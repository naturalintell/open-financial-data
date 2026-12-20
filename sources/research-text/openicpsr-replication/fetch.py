"""Fetch openicpsr-replication: metadata of openICPSR replication packages linked to American Economic Association articles.

openICPSR itself (www.openicpsr.org) sits behind a Cloudflare challenge and login-gated downloads, so this fetcher does not
touch it. Every openICPSR project has a DOI under the DataCite prefix 10.3886, and DataCite's public REST API (keyless, CC0
metadata) lists them: title, description, creators, subjects, publication year, version, rights and related identifiers
(the AEA journal article the package replicates, DOI prefix 10.1257).
Selection: prefix 10.3886 AND a related identifier starting 10.1257/ (AEA journals: about 8,800 records, including version DOIs).
  datacite-pNNNN.json   raw DataCite response pages (page[size]=1000, cursor paging, resumable via cursor.txt)
fetch(out_dir, limit=None)
  limit=N    -> sample: first N records (one page of N)
  limit=None -> every matching record, cursor paging 1,000 per page
The replication files (Stata, R, CSV, PDF) are NOT fetched: they need a free ICPSR login and acceptance of terms, which this
directory never completes.
"""

from pathlib import Path

from ofd import http

API = "https://api.datacite.org/dois"
QUERY = "relatedIdentifiers.relatedIdentifier:10.1257/*"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    curfile = out_dir / "cursor.txt"
    page = len(list(out_dir.glob("datacite-p*.json")))
    cursor = curfile.read_text().strip() if curfile.exists() else "1"
    n, total = 0, None
    while cursor != "DONE":
        size = 1000 if limit is None else min(1000, max(limit - n, 1))
        text = http.get_text(API, params={"prefix": "10.3886", "query": QUERY, "page[size]": size, "page[cursor]": cursor}, timeout=120)
        import json

        d = json.loads(text)
        data = d.get("data", [])
        total = (d.get("meta") or {}).get("total", total)
        if data:
            (out_dir / ("datacite-p%04d.json" % page)).write_text(text, encoding="utf-8")
            page += 1
            n += len(data)
        nxt = (d.get("links") or {}).get("next")
        cursor = "DONE"
        if nxt and data:
            from urllib.parse import parse_qs, urlparse

            q = parse_qs(urlparse(nxt).query)
            cursor = (q.get("page[cursor]") or ["DONE"])[0]
        curfile.write_text(cursor)
        if limit is not None and n >= limit:
            break
    files = [str(p) for p in sorted(out_dir.glob("datacite-p*.json"))]
    return {"files": files, "records": n, "notes": "%s DataCite records match; metadata only" % total}

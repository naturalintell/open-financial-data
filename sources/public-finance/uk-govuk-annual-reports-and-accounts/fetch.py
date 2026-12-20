"""Fetch uk-govuk-annual-reports-and-accounts: annual reports and accounts of UK central government departments,
agencies, arm's-length bodies, NHS bodies, public corporations and funds, published on GOV.UK.

Keyless GOV.UK APIs:
  search   https://www.gov.uk/api/search.json   (document type corporate_report, per-year windows, 500 per page)
  content  https://www.gov.uk/api/content/<path> (details.body HTML + details.attachments with PDF URLs)
  files    https://assets.publishing.service.gov.uk/media/<id>/<name>.pdf

A document is kept when its title matches annual report / accounts / financial statements. For each one the
content JSON is saved as meta/<slug>.json and each PDF attachment (the accounts themselves) as pdf/<slug>/<file>.

  limit=N    -> sample mode: N documents drawn from three spread years (2008, 2013, 2024), first search page only
  limit=None -> every matching document 2001 to the current year (resumable: existing files are skipped)
"""

import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"
QUERIES = [
    "annual report and accounts",
    "annual report and financial statements",
    "statement of accounts",
    "annual accounts",
    "consolidated financial statements",
    "report and accounts",
]
TITLE = re.compile(r"annual report|accounts|financial statements|report and account", re.I)
FIELDS = ["title", "link", "public_timestamp", "organisations"]


def _search(query, year, max_pages):
    start, out = 0, []
    for _ in range(max_pages):
        d = http.get_json(
            SEARCH,
            params={
                "q": query,
                "count": 500,
                "start": start,
                "fields[]": FIELDS,
                "filter_content_store_document_type": "corporate_report",
                "filter_public_timestamp": "from:%d-01-01,to:%d-12-31" % (year, year),
                "order": "public_timestamp",
            },
        )
        out += d.get("results", [])
        start += 500
        if start >= d.get("total", 0):
            break
    return out


def _slug(link):
    return link.strip("/").split("/")[-1][:120]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    if limit is None:
        years, queries, pages = range(2001, dt.date.today().year + 1), QUERIES, 20
    else:
        years, queries, pages = [2024, 2013, 2008], QUERIES[:1], 1
    found = {}
    for y in years:
        for q in queries:
            for r in _search(q, y, pages):
                if TITLE.search(r.get("title", "")):
                    found[r["link"]] = r
    docs = sorted(found.values(), key=lambda r: r.get("public_timestamp", ""))
    if limit is not None:
        step = max(1, len(docs) // max(1, limit))
        docs = docs[::step][:limit]
    files, ndocs, npdf, nbytes = [], 0, 0, 0
    for r in docs:
        slug = _slug(r["link"])
        meta = out_dir / "meta" / (slug + ".json")
        try:
            if meta.exists():
                content = json.loads(meta.read_text(encoding="utf-8"))
            else:
                content = http.get_json(CONTENT + r["link"])
                content["_search"] = {k: r.get(k) for k in FIELDS}
                meta.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        except http.FetchError as e:
            if e.status in (404, 410):
                continue
            raise
        ndocs += 1
        if len(files) < 20:
            files.append(str(meta))
        for a in (content.get("details") or {}).get("attachments", []) or []:
            url = a.get("url") or ""
            if not url.lower().split("?")[0].endswith(".pdf"):
                continue
            dest = out_dir / "pdf" / slug / Path(urlparse(url).path).name
            if dest.exists():
                npdf += 1
                continue
            try:
                info = http.download(url, dest, resume=False, retries=2, timeout=180)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            npdf += 1
            nbytes += info["bytes"]
            if len(files) < 20:
                files.append(str(dest))
    return {"files": files, "records": ndocs, "notes": "%d documents, %d PDFs, %d bytes downloaded this run" % (ndocs, npdf, nbytes)}

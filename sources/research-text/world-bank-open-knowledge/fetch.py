"""Fetch world-bank-open-knowledge: World Bank Open Knowledge Repository (OKR, DSpace 7).

  items/page-NNNNN.json    DSpace REST discover/search results (100 items per page, full Dublin Core
                           metadata incl. abstracts, handle, doi/uri, series, country, topic)
  files/<handle>/<name>    the ORIGINAL-bundle PDFs/txt of each item (resumable)

fetch(out_dir, limit=None)
  limit=N  -> sample: first N items (newest accessioned first) with the PDFs of the first 2 of them
              (each capped at 6 MB in sample mode)
  limit=None -> all ~42k items, every ORIGINAL bitstream. Resumable: existing files are skipped.
"""

import json
from pathlib import Path

from ofd import http

API = "https://openknowledge.worldbank.org/server/api"
PAGE = 100


def _bitstreams(uuid):
    d = http.get_json("%s/core/items/%s/bundles" % (API, uuid), params={"embed": "bitstreams"}, timeout=90)
    out = []
    for b in (d.get("_embedded") or {}).get("bundles", []):
        if b.get("name") != "ORIGINAL":
            continue
        for s in b["_embedded"]["bitstreams"]["_embedded"]["bitstreams"]:
            out.append((s["name"], s.get("sizeBytes"), s["_links"]["content"]["href"]))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "items").mkdir(parents=True, exist_ok=True)
    items = []
    page = 0
    total = None
    while True:
        f = out_dir / "items" / ("page-%05d.json" % page)
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
        else:
            d = http.get_json(
                API + "/discover/search/objects",
                timeout=120,
                params={"size": PAGE, "page": page, "sort": "dc.date.accessioned,desc", "dsoType": "ITEM"},
            )
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        sr = d["_embedded"]["searchResult"]
        total = sr["page"]["totalElements"]
        objs = [o["_embedded"]["indexableObject"] for o in sr["_embedded"]["objects"]]
        items += objs
        page += 1  # always full pages, so cached pages from a sample run stay valid for a full run
        if not objs or (limit is not None and len(items) >= limit) or page >= sr["page"]["totalPages"]:
            break
    if limit is not None:
        items = items[:limit]
    n_files = 0
    for i, it in enumerate(items):
        if limit is not None and i >= 2:
            break
        handle = (it.get("handle") or it["uuid"]).replace("/", "_")
        for name, size, href in _bitstreams(it["uuid"]):
            if not name.lower().endswith((".pdf", ".txt")):
                continue
            dest = out_dir / "files" / handle / name
            if dest.exists():
                continue
            http.download(href, dest, max_bytes=6_000_000 if limit is not None else None, timeout=300)
            n_files += 1
            if limit is not None:
                break
    return {"files": [], "records": len(items), "notes": "%d items of %s in repository; %d files downloaded" % (len(items), total, n_files)}

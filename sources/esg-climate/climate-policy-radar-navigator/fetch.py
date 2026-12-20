"""Fetch climate-policy-radar-navigator: Climate Policy Radar "Navigator" families (national climate laws and
policies, UNFCCC submissions, multilateral climate fund projects, climate litigation) with their document lists.

Keyless public JSON API behind app.climatepolicyradar.org: GET /families/?page=N&page_size=100 returns full family
records (title, summary, geographies, category, corpus, events timeline, collections, documents with PDF URLs).
Pages are 1-indexed; the end of the data is the first empty page (about 215 pages of 100 in late 2026).
The PDF documents themselves (cdn.climatepolicyradar.org / source_url) are not downloaded here; the records list them.
Geography codes are carried on every family record (the separate /geographies/ table is no longer served).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N families (one request)
  limit=None -> every page until an empty page (resumable: finished pages are skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.climatepolicyradar.org/"
PAGE_SIZE = 100


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n_fam, n_docs = [], 0, 0
    page = 1
    size = PAGE_SIZE if limit is None else max(1, min(limit, PAGE_SIZE))
    while True:
        dest = out_dir / ("families_p%05d.json" % page)
        if dest.exists() and limit is None:
            data = json.loads(dest.read_text(encoding="utf-8"))
        else:
            data = http.get_json(API + "families/", params={"page": page, "page_size": size}, timeout=180).get("data", [])
            if not data:
                break
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
        n_fam += len(data)
        n_docs += sum(len(f.get("documents", [])) for f in data)
        if limit is not None or not data:
            break
        page += 1
    return {
        "files": files[:20],
        "records": n_fam,
        "notes": "%d families, %d documents listed, %d page files" % (n_fam, n_docs, len(files)),
    }

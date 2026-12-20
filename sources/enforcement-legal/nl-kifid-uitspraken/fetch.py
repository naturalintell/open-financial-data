"""Fetch nl-kifid-uitspraken: Dutch Kifid (financial complaints institute) published decisions, full text.

The Kifid register is a React app over a JSON endpoint (https://www.kifid.nl/api/Search/SearchDecision) that already returns
the extracted PDF text in `pdfContent`, so no PDF parsing is needed.

fetch(out_dir, limit=None):
  limit=N    -> sample: the N newest decisions
  limit=None -> every decision (about 15,100, 2000 to date) in pages of 50 as JSONL, oldest first so page numbers stay stable; resumable by page file (only full 50-row pages are trusted from cache, so a partial last page is refetched)
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.kifid.nl/api/Search/SearchDecision"
PAGE = 50


def _page(n, size, sort):
    return http.get_json(
        API,
        params={
            "searchTerm": "",
            "category": "",
            "authority": "",
            "targetGroup": "",
            "startDate": 0,
            "endDate": 0,
            "page": n,
            "pageSize": size,
            "sort": sort,
        },
        timeout=120,
    )


def fetch(out_dir, limit=None):
    """Sample mode reads the newest decisions; full mode pages oldest-first so page numbers stay stable when new decisions
    are published (they append at the end). The API repeats the last page for page numbers past the end, so the page count
    is taken from totalItems and never from an empty page."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sort = "newest" if limit else "oldest"
    first = _page(1, PAGE, sort)
    if first.get("isError"):
        raise RuntimeError("Kifid API error: %s" % first.get("message"))
    total = first["totalItems"]
    n_pages = -(-total // PAGE)
    if limit:
        n_pages = min(n_pages, -(-limit // PAGE))
    files, n = [], 0
    for page in range(1, n_pages + 1):
        dest = out_dir / ("decisions_p%05d.jsonl" % page)
        rows = None
        if dest.exists() and not limit:
            cached = [json.loads(l) for l in open(dest, encoding="utf-8")]
            if len(cached) == PAGE:
                rows = cached
        if rows is None:
            data = first if page == 1 else _page(page, PAGE, sort)
            if data.get("isError"):
                raise RuntimeError("Kifid API error: %s" % data.get("message"))
            rows = data["decision"]["decisionItemsList"]
            if limit:
                rows = rows[: max(0, limit - n)]
            tmp = dest.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            tmp.replace(dest)
        files.append(str(dest))
        n += len(rows)
    return {
        "files": files,
        "records": n,
        "notes": "API reports %s decisions in total; %d pages of %d, sorted %s" % (total, n_pages, PAGE, sort),
    }

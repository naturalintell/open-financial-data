"""Fetch doj-press-releases: all US Department of Justice press releases (Main Justice + 94 US Attorney offices).

Official keyless API: https://www.justice.gov/api/v1/press_releases.json (pagesize max 50, page is 0-based).
Releases carry HTML body, date, component (office) and topic tags (e.g. Financial Fraud, FCPA, Securities Fraud).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N oldest-first... newest N releases (one page of N, max 50 per request)
  limit=None -> every release (~277k, ~5,550 requests), written in chunks of 20 pages (1,000 releases) per
                file, resumable: chunk files that exist are skipped
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.justice.gov/api/v1/press_releases.json"
PAGE = 50
CHUNK_PAGES = 20


def _page(page, size, order):
    d = http.get_json(API, params={"pagesize": size, "page": page, "sort": "date", "direction": order})
    return d.get("results") or [], int((d.get("metadata", {}).get("resultset", {}) or {}).get("count") or 0)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        rows, total = _page(0, min(limit, PAGE), "DESC")
        rows = rows[:limit]
        out = out_dir / "press_releases_sample.jsonl"
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        return {"files": [str(out)], "records": len(rows), "notes": "API reports %d releases in total" % total}
    _, total = _page(0, 1, "ASC")
    pages = (total + PAGE - 1) // PAGE
    files, n = [], 0
    for start in range(0, pages, CHUNK_PAGES):
        out = out_dir / ("press_releases_p%05d.jsonl" % start)
        files.append(str(out))
        if out.exists():
            continue
        buf = []
        for p in range(start, min(start + CHUNK_PAGES, pages)):
            rows, _ = _page(p, PAGE, "ASC")  # ascending by date so new releases only extend the tail
            buf += rows
        tmp = out.with_name(out.name + ".part")
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in buf), encoding="utf-8")
        tmp.replace(out)
        n += len(buf)
    return {"files": files[:20], "records": n, "notes": "%d pages, %d total releases" % (pages, total)}

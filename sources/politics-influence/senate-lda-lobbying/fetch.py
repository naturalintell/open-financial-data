"""Fetch senate-lda-lobbying: Lobbying Disclosure Act filings (LD-1/LD-2 reports, LD-203 contributions).

Uses the official keyless REST API (lda.gov, formerly lda.senate.gov). Anonymous callers get
25 rows per page and a low rate cap; the http helper retries on 429 with backoff.

Layout:
  filings/<year>/page-00001.jsonl      one JSON line per filing (LD-1 / LD-2 with activities, lobbyists, issues)
  contributions/<year>/page-00001.jsonl  one JSON line per LD-203 contribution report
  registrants/page-*.jsonl, clients/page-*.jsonl, lobbyists/page-*.jsonl  entity tables

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N pages (25 rows each) of the newest complete filing year, plus the first
                page of contributions
  limit=None -> every year 1999..current for filings and contributions, then the entity tables;
                resumable (existing page files are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://lda.gov/api/v1/"
FIRST_YEAR = 1999
PAGE = 25  # anonymous maximum


def _pages(endpoint, out_dir, params, max_pages, fixed_size=PAGE):
    """Walk ?page=N until exhausted. Returns (rows_written, files)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, files, page = 0, [], 1
    while max_pages is None or page <= max_pages:
        dest = out_dir / ("page-%05d.jsonl" % page)
        if dest.exists():
            page += 1
            continue  # resumable; cannot know total here, so rely on the final empty page
        p = dict(params)
        p.update({"page": page, "page_size": fixed_size})
        try:
            data = http.get_json(BASE + endpoint + "/", params=p)
        except http.FetchError as e:
            if e.status == 404:  # past the last page
                break
            raise
        res = data.get("results") or []
        if not res:
            break
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in res), encoding="utf-8")
        rows += len(res)
        files.append(str(dest))
        if not data.get("next"):
            break
        page += 1
    return rows, files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = dt.date.today().year
    total, files = 0, []
    if limit is not None:
        year = this_year - 1
        n, f = _pages("filings", out_dir / "filings" / str(year), {"filing_year": year}, limit)
        total += n
        files += f
        n, f = _pages("contributions", out_dir / "contributions" / str(year), {"filing_year": year}, 1)
        total += n
        files += f
        return {"files": files[:20], "records": total, "notes": "sample: %d pages of %d filings + 1 page of contributions" % (limit, year)}
    for year in range(this_year, FIRST_YEAR - 1, -1):
        for ep in ("filings", "contributions"):
            n, f = _pages(ep, out_dir / ep / str(year), {"filing_year": year}, None)
            total += n
            files += f
    for ep in ("registrants", "clients", "lobbyists"):
        n, f = _pages(ep, out_dir / ep, {}, None)
        total += n
        files += f
    return {"files": files[:20], "records": total, "notes": "full run"}

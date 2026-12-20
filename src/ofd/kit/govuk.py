"""GOV.UK publications through the keyless Search and Content APIs.

``fetch_by_year`` lists every document matching a set of search filters, one
calendar year at a time (newest year first, each year paged under the Search API's
10,000-result cap), fetches the full document JSON of each and writes one JSONL
file per publication year: ``<out_dir>/<year>.jsonl``.

Pure functions: ``year_params``, ``slim_document``. Network: ``list_year``,
``get_document``, ``fetch_by_year`` (through ``ofd.http``).
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"
PAGE_SIZE = 500
MAX_START = 9500  # the Search API refuses offsets past 10,000
KEEP = (
    "title",
    "description",
    "base_path",
    "document_type",
    "schema_name",
    "first_published_at",
    "public_updated_at",
    "locale",
    "withdrawn_notice",
    "details",
    "links",
)
KEEP_LINKS = ("organisations", "primary_publishing_organisation", "taxons", "topics", "parent", "document_collections", "related_policies")


def year_params(filters: Dict[str, str], year: int, start: int = 0) -> Dict[str, Any]:
    """Search parameters for one calendar year of ``filters`` (``filter_organisations`` and the like) from offset ``start``."""
    params: Dict[str, Any] = dict(filters)
    params.update(
        {
            "count": PAGE_SIZE,
            "start": start,
            "order": "-public_timestamp",
            "fields": "format,public_timestamp",
            "filter_public_timestamp": "from:%d-01-01,to:%d-12-31" % (year, year),
        }
    )
    return params


def slim_document(d: Dict[str, Any]) -> Dict[str, Any]:
    """The kept fields of a Content API document; bulky navigation links are dropped, organisation and topic links stay."""
    rec = {k: d.get(k) for k in KEEP if k in d}
    links = d.get("links") or {}
    rec["links"] = {
        k: [{"title": x.get("title"), "base_path": x.get("base_path")} for x in v if isinstance(x, dict)]
        for k, v in links.items()
        if k in KEEP_LINKS
    }
    return rec


def list_year(filters: Dict[str, str], year: int) -> List[Dict[str, Any]]:
    """All search hits of ``filters`` for one calendar year, newest first."""
    out: List[Dict[str, Any]] = []
    start = 0
    while True:
        page = http.get_json(SEARCH, params=year_params(filters, year, start))
        rows = page.get("results") or []
        out.extend(rows)
        start += len(rows)
        if not rows or start >= page.get("total", 0) or start >= MAX_START:
            return out


def get_document(link: str) -> Dict[str, Any]:
    """The slimmed Content API document at ``link`` (a base path such as ``/government/publications/x``)."""
    return slim_document(http.get_json(CONTENT + link))


def fetch_by_year(out_dir: Any, limit: Optional[int], filters: Dict[str, str], start_year: int = 2000) -> Dict[str, Any]:
    """Write every matching document to ``<year>.jsonl``; returns the fetcher result dict.

    ``limit=N`` stops after N documents, newest first. ``limit=None`` is the full
    run: a year whose file exists is skipped, so a rerun resumes. A document that
    cannot be fetched is counted and skipped.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = datetime.date.today().year
    files, n, errors = [], 0, 0
    for year in range(this_year, start_year - 1, -1):
        path = out_dir / ("%d.jsonl" % year)
        if limit is None and path.exists():
            files.append(str(path))
            continue
        rows = list_year(filters, year)
        if not rows:
            continue
        tmp = path.with_suffix(".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            for row in rows:
                link = row.get("_id") or row.get("link")
                try:
                    rec = get_document(link)
                except Exception:  # a withdrawn or odd document must not stop the run
                    errors += 1
                    continue
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
                if limit is not None and n >= limit:
                    break
        tmp.replace(path)
        files.append(str(path))
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d content errors skipped" % errors}

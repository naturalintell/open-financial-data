"""CKAN open-data portals: catalogue search crawling and dataset records.

    from ofd.kit import ckan

    ckan.crawl_catalogue(out_dir, limit, base, terms)   # datasets.jsonl for one portal, one search per term
    ckan.search_pages(api, term, per_term)              # pages of package_search results for one term
    ckan.slim(package, base)                            # the compact catalogue record kept per dataset

A catalogue crawl keeps metadata only (title, description, publisher, tags, licence, resource formats and URLs):
it tells a later session which underlying datasets to fetch. CKAN's Solr index only pages up to ``WINDOW`` rows.
``slim`` and ``search_url`` are pure; ``search_pages`` and ``crawl_catalogue`` call the portal through ``ofd.http``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from .. import http

PAGE = 500
WINDOW = 10000  # CKAN/Solr paging window
SORT = "score desc, metadata_modified desc"
MAX_RESOURCES = 25
MAX_TAGS = 40
MAX_NOTES = 4000


def search_url(base: str) -> str:
    """The ``package_search`` endpoint of the portal at ``base`` (``https://host`` or ``https://host/data``)."""
    return base + "/api/3/action/package_search"


def slim(p: Dict[str, Any], base: str) -> Dict[str, Any]:
    """The compact record kept for one CKAN package: identity, text, publisher, tags, licence, first 25 resources."""
    org = p.get("organization") or {}
    res = []
    for r in (p.get("resources") or [])[:MAX_RESOURCES]:
        res.append(
            {
                "name": r.get("name"),
                "format": r.get("format"),
                "url": r.get("url"),
                "size": r.get("size"),
                "datastore_active": r.get("datastore_active"),
            }
        )
    return {
        "id": p.get("id"),
        "name": p.get("name"),
        "title": p.get("title"),
        "notes": (p.get("notes") or "")[:MAX_NOTES],
        "organization": org.get("title") or org.get("name"),
        "tags": [t.get("name") for t in (p.get("tags") or [])][:MAX_TAGS],
        "license_id": p.get("license_id"),
        "license_title": p.get("license_title"),
        "metadata_created": p.get("metadata_created"),
        "metadata_modified": p.get("metadata_modified"),
        "num_resources": p.get("num_resources"),
        "resources": res,
        "url": "%s/dataset/%s" % (base, p.get("name")),
    }


def per_term_budget(limit: Optional[int], divisor: int, floor: int) -> Optional[int]:
    """Hits to read per search term in sample mode (``limit // divisor``, at least ``floor``); None for a full run."""
    return None if limit is None else max(floor, limit // divisor)


def page_rows(per_term: Optional[int], got: int, page: int = PAGE) -> int:
    """Rows to ask for in the next request: a full page, or what is left of the per-term budget."""
    return page if per_term is None else min(page, per_term - got)


def is_last_page(items: List[Any], start: int, count: int, got: int, per_term: Optional[int], window: int = WINDOW) -> bool:
    """True when paging for a term should stop: an empty page, the end of the hits or window, or the budget is spent."""
    return not items or start >= min(count, window) or (per_term is not None and got >= per_term)


def search_pages(
    api: str, term: str, per_term: Optional[int] = None, sort: Optional[str] = SORT, page: int = PAGE, window: int = WINDOW
) -> Iterator[Tuple[Optional[int], List[Dict[str, Any]]]]:
    """Page through ``package_search`` for ``term``. Yields ``(total hit count, packages)`` for each page read."""
    start = got = 0
    while True:
        params: Dict[str, Any] = {"q": term, "rows": page_rows(per_term, got, page), "start": start}
        if sort:
            params["sort"] = sort
        res = http.get_json(api, params=params)["result"]
        items = res.get("results") or []
        yield res.get("count"), items
        got += len(items)
        start += len(items)
        if is_last_page(items, start, res.get("count", 0), got, per_term, window):
            return


def crawl_catalogue(out_dir: Any, limit: Optional[int], base: str, terms: List[str]) -> Dict[str, Any]:
    """Crawl one portal's catalogue into ``datasets.jsonl``: every hit for every term, de-duplicated by package id.

    Sample mode reads about ``limit // 4`` hits per term and stops once ``limit`` records are written.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "datasets.jsonl"
    api = search_url(base)
    seen: Set[str] = set()
    n = 0
    counts: Dict[str, Optional[int]] = {}
    per_term = per_term_budget(limit, 4, 5)
    with open(out, "w", encoding="utf-8") as fh:
        for term in terms:
            for count, items in search_pages(api, term, per_term):
                counts[term] = count
                for p in items:
                    if p["id"] in seen:
                        continue
                    seen.add(p["id"])
                    fh.write(json.dumps(dict(slim(p, base), matched_term=term), ensure_ascii=False) + "\n")
                    n += 1
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d; per-term hit counts: %s" % (n, json.dumps(counts))}

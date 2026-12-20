"""The Internet Archive (archive.org): item search, OCR text download and Wayback CDX listings.

``fetch_ocr_text`` is the whole fetcher for a collection of scanned books and
reports: one ``advancedsearch`` query lists the items, the OCR file
``<identifier>_djvu.txt`` of each is saved under ``text/<identifier>.txt`` and the
search metadata under ``index.jsonl``.

Pure functions: ``search_params``, ``djvu_url``, ``pick_even``, ``pick_stride``,
``parse_cdx``, ``wayback_url``. Network: ``search``, ``cdx_rows``, ``fetch_ocr_text``
(through ``ofd.http``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ofd import http

SEARCH = "https://archive.org/advancedsearch.php"
DOWNLOAD = "https://archive.org/download/%s/%s"
CDX = "https://web.archive.org/cdx/search/cdx"
WAYBACK = "https://web.archive.org/web/%sid_/%s"  # id_ = the original bytes, without the Wayback toolbar
FIELDS = ["identifier", "title", "date", "creator", "publisher", "downloads"]
PAGE_ROWS = 1000
SAMPLE_TEXT_BYTES = 2_000_000  # per item in sample mode


def search_params(
    query: str, page: int = 1, fields: Sequence[str] = FIELDS, rows: int = PAGE_ROWS, sort: str = "date asc"
) -> Dict[str, Any]:
    """Parameters of one ``advancedsearch.php`` request (oldest item first unless ``sort`` says otherwise)."""
    return {"q": query, "fl[]": list(fields), "rows": rows, "page": page, "sort[]": sort, "output": "json"}


def search(query: str, fields: Sequence[str] = FIELDS, sort: str = "date asc") -> List[Dict[str, Any]]:
    """Every item matching ``query`` (Lucene syntax), as dicts of ``fields``, in ``sort`` order (oldest first by default)."""
    docs: List[Dict[str, Any]] = []
    page = 1
    while True:
        data = http.get_json(SEARCH, params=search_params(query, page, fields, sort=sort))["response"]
        docs += data["docs"]
        if not data["docs"] or len(docs) >= data["numFound"]:
            return docs
        page += 1


def djvu_url(identifier: str) -> str:
    """URL of the OCR text file ``<identifier>_djvu.txt`` of an item."""
    return DOWNLOAD % (identifier, identifier + "_djvu.txt")


def pick_even(docs: Sequence[Any], limit: int) -> List[Any]:
    """``limit`` items spread evenly across the list, so a sample spans every era (all of them when there are no more than ``limit``)."""
    if len(docs) <= limit:
        return list(docs)
    step = len(docs) / float(max(1, limit))
    return [docs[int(k * step)] for k in range(min(limit, len(docs)))]


def pick_stride(docs: Sequence[Any], limit: int) -> List[Any]:
    """Every n-th item with n = len // limit (at least 1), at most ``limit`` of them."""
    step = max(1, len(docs) // max(1, limit))
    return list(docs[::step][:limit])


def fetch_ocr_text(
    out_dir: Any,
    limit: Optional[int],
    query: str,
    even_sample: bool = True,
    skip_status: Tuple[int, ...] = (401, 403, 404),
    sample_bytes: int = SAMPLE_TEXT_BYTES,
) -> Dict[str, Any]:
    """Search ``query`` and save the OCR text of every item; returns the fetcher result dict.

    ``limit=N`` takes N items spread over the date-sorted result list (``even_sample``)
    or every n-th item (not ``even_sample``), each text capped at ``sample_bytes``.
    ``limit=None`` takes every item; existing files are skipped, so a rerun resumes.
    An item whose OCR file answers one of ``skip_status`` (none, or access
    restricted) is skipped.
    """
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    docs = search(query)
    (out_dir / "index.jsonl").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")
    pick = docs
    if limit is not None:
        pick = pick_even(docs, limit) if even_sample else pick_stride(docs, limit)
    files, got, nbytes = [str(out_dir / "index.jsonl")], 0, 0
    for d in pick:
        i = d["identifier"]
        dest = out_dir / "text" / (i + ".txt")
        if not dest.exists():
            try:
                http.download(djvu_url(i), dest, max_bytes=sample_bytes if limit is not None else None)
            except http.FetchError as e:
                if e.status in skip_status:
                    continue
                raise
        got += 1
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d of %d matching items, %d bytes of OCR text" % (got, len(docs), nbytes)}


def parse_cdx(rows: Sequence[Sequence[str]]) -> List[Sequence[str]]:
    """The data rows of a CDX ``output=json`` answer (the first row holds the field names)."""
    return list(rows[1:])


def cdx_rows(url_pattern: str, fl: str, filters: Any = "statuscode:200", timeout: float = 60) -> List[Sequence[str]]:
    """Wayback CDX listing for ``url_pattern`` (``host/path/*``): data rows with the fields named in ``fl`` (comma separated)."""
    rows = http.get_json(CDX, params={"url": url_pattern, "output": "json", "fl": fl, "filter": filters}, timeout=timeout)
    return parse_cdx(rows)


def wayback_url(timestamp: str, original: str) -> str:
    """URL of the raw archived bytes of ``original`` captured at ``timestamp``."""
    return WAYBACK % (timestamp, original)

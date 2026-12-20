"""OAI-PMH harvesting for open-access repositories (DSpace and similar), plus full-text download.

``harvest`` pages through ``ListRecords`` and saves the raw XML pages as
``oai/page-NNNN.xml``; the resumption token is kept in ``oai/token*.txt`` so a
rerun continues where it stopped. ``download_fulltext`` then reads the saved
pages, picks one full-text link per record and downloads it to ``fulltext/``.

Pure functions: ``resumption_token``, ``is_empty_result``, ``fulltext_urls``,
``fulltext_name``. Network: ``harvest``, ``download_fulltext`` (through ``ofd.http``).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, List, Optional, Pattern, Sequence, Set, Tuple

from ofd import http

TOKEN = re.compile(r"<resumptionToken[^>]*>([^<]+)</resumptionToken>")
MAX_FULLTEXT_BYTES = 60_000_000


def resumption_token(page: str) -> Optional[str]:
    """The ``resumptionToken`` of an OAI-PMH page, None on the last page."""
    m = TOKEN.search(page)
    return m.group(1) if m else None


def is_empty_result(page: str) -> bool:
    """True when the page is an OAI error answer saying that no record matches."""
    return "<error" in page and "<record>" not in page and 'code="noRecordsMatch"' in page


def fulltext_urls(record: str, pattern: Pattern[str], seen: Set[str]) -> List[str]:
    """New full-text URLs of one ``<record>`` (``seen`` is updated), the text extraction (.txt) first."""
    urls = []
    for u in pattern.findall(record):
        u = u.replace("&amp;", "&")
        if u not in seen:
            seen.add(u)
            urls.append(u)
    urls.sort(key=lambda u: (not u.endswith(".txt"), u))
    return urls


def fulltext_name(url: str) -> str:
    """File name to save a full-text URL under (the part after ``/bitstream/``, made file-name safe)."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("/bitstream/")[-1])[:150]


def harvest(
    out_dir: Any, oai: str, prefix: str, limit: Optional[int] = None, sets: Optional[Sequence[Optional[str]]] = None
) -> Tuple[int, int]:
    """Save ``ListRecords`` pages of an OAI-PMH endpoint; returns ``(records, pages)``.

    ``sets`` is a list of OAI set names to harvest in turn (None inside it means
    the whole repository); the default is one harvest without a set. Each set
    keeps its own resumption-token file. ``limit=N`` stops after N records.
    Raises ``FetchError`` on an OAI error other than "no records match".
    """
    d = Path(out_dir) / "oai"
    d.mkdir(parents=True, exist_ok=True)
    page = len(list(d.glob("page-*.xml")))
    records = 0
    for sset in [None] if sets is None else sets:
        if sets is None:
            tokfile = d / "token.txt"
        else:
            tokfile = d / ("token-%s.txt" % (sset.replace(":", "_") if sset else "all"))
        token = tokfile.read_text().strip() if tokfile.exists() else None
        while token != "DONE":
            if token:
                params = {"verb": "ListRecords", "resumptionToken": token}
            else:
                params = {"verb": "ListRecords", "metadataPrefix": prefix}
                if sset:
                    params["set"] = sset
            text = http.get_text(oai, params=params, timeout=180)
            if "<error" in text and "<record>" not in text:
                if is_empty_result(text):
                    token = "DONE"
                    tokfile.write_text(token)
                    break
                raise http.FetchError("OAI error: " + text[:300])
            (d / ("page-%04d.xml" % page)).write_text(text, encoding="utf-8")
            page += 1
            records += text.count("<record>")
            token = resumption_token(text) or "DONE"
            tokfile.write_text(token)
            if limit is not None and records >= limit:
                return records, page
    return records, page


def download_fulltext(
    out_dir: Any, pattern: Pattern[str], max_files: Optional[int] = None, record_filter: Optional[Pattern[str]] = None
) -> int:
    """Download one full-text file per harvested record into ``fulltext/``; returns how many files are there.

    ``pattern`` finds the full-text URLs in a record; the text extraction (.txt)
    is preferred over a PDF. Records not matching ``record_filter`` (when given)
    are skipped, so are files over 60 MB and downloads that fail. Existing files
    count and are not fetched again. Stops at ``max_files``.
    """
    out_dir = Path(out_dir)
    ft = out_dir / "fulltext"
    ft.mkdir(exist_ok=True)
    n = 0
    for pg in sorted((out_dir / "oai").glob("page-*.xml")):
        text = pg.read_text(encoding="utf-8")
        seen: Set[str] = set()
        for rec in text.split("<record>")[1:]:
            if record_filter is not None and not record_filter.search(rec):
                continue
            urls = fulltext_urls(rec, pattern, seen)
            if not urls:
                continue
            url = urls[0]
            dest = ft / fulltext_name(url)
            if dest.exists():
                n += 1
            else:
                try:
                    # no Range header: some of these hosts answer 429 to Range requests
                    size = None if url.endswith(".txt") else http.content_length(url)
                    if size is not None and size > MAX_FULLTEXT_BYTES:
                        continue
                    http.download(url, str(dest), timeout=45, retries=1)
                    n += 1
                except http.FetchError:
                    continue
            if max_files is not None and n >= max_files:
                return n
    return n

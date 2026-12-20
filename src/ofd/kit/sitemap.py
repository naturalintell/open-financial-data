"""Sitemap-driven archives of publications (landing pages and their PDFs).

A fetcher gives the sitemap URLs, a regex for the URLs to keep and how many PDFs
to take from each landing page; ``fetch_archive`` does the rest and writes::

    pages/<slug>.html     landing pages (omitted when the sitemap lists the files themselves)
    pdf/<slug>_<n>.pdf    linked PDFs
    index.jsonl           one line per URL: url, lastmod, page, pdfs

Pure functions: ``decode_sitemap``, ``parse_sitemap``, ``select_urls``, ``slug``,
``pdf_links``, ``spread``. Network: ``read_sitemap``, ``save``, ``fetch_archive``
(through ``ofd.http``).
"""

from __future__ import annotations

import gzip
import json
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Pattern, Sequence, Tuple

from ofd import http

LOC = re.compile(r"<url>\s*<loc>\s*([^<]+?)\s*</loc>(?:\s*<lastmod>([^<]*)</lastmod>)?", re.S)
SUB = re.compile(r"<sitemap>\s*<loc>\s*([^<]+?)\s*</loc>", re.S)
PDF_LINK = re.compile(r"\.pdf(?:[?#].*)?$", re.I)
HREF = re.compile(r"""href=["']([^"']+)["']""")
MAX_BYTES = 60_000_000  # per file safety cap
SKIP_STATUS = (400, 401, 403, 404, 410)  # a file the publisher no longer serves


def decode_sitemap(raw: bytes) -> str:
    """Sitemap bytes (plain or gzipped) as text."""
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def parse_sitemap(text: str) -> Tuple[List[str], List[Tuple[str, str]]]:
    """``(sub-sitemap URLs, [(loc, lastmod), ...])`` of one sitemap document.

    A ``<sitemapindex>`` yields sub-sitemaps; a ``<urlset>`` yields entries
    (``lastmod`` is "" when absent). XML ``&amp;`` is unescaped.
    """
    subs = [u.replace("&amp;", "&") for u in SUB.findall(text)] if "<sitemapindex" in text else []
    entries = [(loc.replace("&amp;", "&"), lastmod or "") for loc, lastmod in LOC.findall(text)]
    return subs, entries


def select_urls(entries: Sequence[Tuple[str, str]], include: Pattern[str], exclude: Optional[Pattern[str]] = None) -> List[Tuple[str, str]]:
    """Entries whose URL matches ``include`` and not ``exclude``, first occurrence of each URL only."""
    seen, out = set(), []
    for loc, lastmod in entries:
        if loc in seen or not include.search(loc) or (exclude is not None and exclude.pattern and exclude.search(loc)):
            continue
        seen.add(loc)
        out.append((loc, lastmod))
    return out


def slug(url: str) -> str:
    """A file-name-safe name for ``url`` (path plus query, last 150 characters)."""
    p = urllib.parse.urlparse(url)
    s = (p.path.strip("/") + ("__" + p.query if p.query else "")) or "index"
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s)
    return s[-150:]


def pdf_links(html: str, base: str, same_host_only: bool = True, link: Pattern[str] = PDF_LINK) -> List[str]:
    """Absolute URLs of the PDFs linked from ``html`` (page at ``base``), in order, without repeats."""
    host = urllib.parse.urlparse(base).netloc
    links: List[str] = []
    for h in HREF.findall(html):
        h = h.replace("&amp;", "&")
        if not link.search(h):
            continue
        u = urllib.parse.urljoin(base, h)
        if same_host_only and urllib.parse.urlparse(u).netloc.replace("www.", "") != host.replace("www.", ""):
            continue
        if u not in links:
            links.append(u)
    return links


def spread(items: Sequence[Any], limit: Optional[int]) -> List[Any]:
    """``limit`` items spread evenly across ``items`` (all of them when there are no more than ``limit``)."""
    if limit is None or len(items) <= limit:
        return list(items)
    step = len(items) / float(limit)
    return [items[int(i * step)] for i in range(limit)]


def read_sitemap(url: str, depth: int = 0) -> List[Tuple[str, str]]:
    """All ``(loc, lastmod)`` entries of a sitemap, following sitemap indexes up to three levels (an unreachable sub-sitemap is skipped)."""
    text = decode_sitemap(http.get(url, timeout=120).content)
    if "<sitemapindex" in text and depth < 3:
        out: List[Tuple[str, str]] = []
        for sub in parse_sitemap(text)[0]:
            try:
                out += read_sitemap(sub, depth + 1)
            except http.FetchError:
                continue
        return out
    return parse_sitemap(text)[1]


def save(url: str, dest: Path, max_bytes: int = MAX_BYTES, extra_delay: float = 0) -> bool:
    """Download ``url`` to ``dest`` unless it is already there; False when the publisher answers 400/401/403/404/410."""
    if dest.exists() and dest.stat().st_size > 0:
        return True
    try:
        http.download(url, dest, max_bytes=max_bytes)
    except http.FetchError as e:
        if e.status in SKIP_STATUS:
            return False
        raise
    finally:
        if extra_delay:
            time.sleep(extra_delay)
    return dest.exists()


def fetch_archive(
    out_dir: Any,
    limit: Optional[int],
    sitemaps: Sequence[str],
    include: Pattern[str],
    exclude: Optional[Pattern[str]] = None,
    direct_files: bool = False,
    max_pdfs: int = 2,
    extra_delay: float = 0,
    max_bytes: int = MAX_BYTES,
    same_host_only: bool = True,
) -> Dict[str, Any]:
    """Download the sitemap-listed URLs (and the PDFs their pages link to); returns the fetcher result dict.

    ``direct_files=True``: the sitemap entries are the files themselves (PDFs),
    saved under ``pdf/``. Otherwise each entry is a landing page saved under
    ``pages/`` and up to ``max_pdfs`` PDFs it links to are saved under ``pdf/``.
    ``limit=N`` takes N entries spread evenly over the whole list; ``None`` takes all
    (existing files are skipped, so a rerun resumes). ``extra_delay`` seconds are
    slept after every request, on top of the shared throttle (a robots.txt crawl-delay).
    """
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    entries: List[Tuple[str, str]] = []
    for sm in sitemaps:
        entries += read_sitemap(sm)
    urls = select_urls(entries, include, exclude)
    total = len(urls)
    urls = spread(urls, limit)
    n, files = 0, []
    index = out_dir / "index.jsonl"
    with open(index, "w", encoding="utf-8") as fh:
        for loc, lastmod in urls:
            name = slug(loc)
            rec: Dict[str, Any] = {"url": loc, "lastmod": lastmod, "page": None, "pdfs": []}
            if direct_files:
                ext = Path(urllib.parse.urlparse(loc).path).suffix or ".bin"
                dest = out_dir / "pdf" / (name if name.lower().endswith(ext.lower()) else name + ext)
                if save(loc, dest, max_bytes, extra_delay):
                    rec["pdfs"].append(dest.name)
                    files.append(str(dest))
            else:
                dest = out_dir / "pages" / (name + ".html")
                if save(loc, dest, max_bytes, extra_delay):
                    rec["page"] = dest.name
                    files.append(str(dest))
                    html = dest.read_text(encoding="utf-8", errors="replace")
                    for i, pu in enumerate(pdf_links(html, loc, same_host_only)[:max_pdfs]):
                        pd = out_dir / "pdf" / ("%s_%d.pdf" % (name[-120:], i))
                        if save(pu, pd, max_bytes, extra_delay):
                            rec["pdfs"].append(pd.name)
                            files.append(str(pd))
            fh.write(json.dumps(rec) + "\n")
            n += 1
    return {"files": [str(index), *files], "records": n, "notes": "%d URLs selected from the sitemap(s); %d fetched" % (total, n)}

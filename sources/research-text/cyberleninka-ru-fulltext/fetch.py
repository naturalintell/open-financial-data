"""Fetch cyberleninka-ru-fulltext: Russian open-access journal articles (CyberLeninka, CC BY) in full text, sections "Economics and business" and "Law".

Source: https://cyberleninka.ru (3.87 M articles; every article carries a CC BY label, see https://cyberleninka.ru/about).
robots.txt (checked 2026-12-11) disallows /search, /api/, /article/v/ and the /pdf and /viewer variants for ordinary crawlers; it does NOT
disallow the section listings /article/c/<section>/<page> or the article pages /article/n/<slug>, which are what this fetcher reads.
The page text is in <div class="ocr" itemprop="articleBody"> and the metadata in <meta name="citation_*"> tags. No JavaScript is needed.
If the site ever answers with its "Browser verification" challenge page, the fetcher stops with an error: it must not try to get past it.

fetch(out_dir, limit=None)
  limit=N    -> sample: walk the first listing pages of the section(s) and keep the first N articles as JSON lines.
  limit=None -> every listing page of every section (about 28,800 pages of 20 for economics-and-business, 14,300 for law), one file per
                listing page (<section>/page-NNNNN.jsonl), resumable: finished page files are skipped. env CYBERLENINKA_SECTIONS
                (comma list of section slugs, default economics-and-business,law) selects sections. Requests are spaced at least 1 s apart.
"""

import html
import json
import os
import re
import time
from pathlib import Path

from ofd import http

BASE = "https://cyberleninka.ru"
SECTIONS = [x for x in os.environ.get("CYBERLENINKA_SECTIONS", "economics-and-business,law").split(",") if x]
GAP = 1.0  # seconds between requests (the shared helper only enforces 0.2 s)
_last = [0.0]


def page(url):
    wait = _last[0] + GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    try:
        txt = http.get_text(url, timeout=60)
    finally:
        _last[0] = time.time()
    if "Browser verification" in txt[:3000] or "proof-of-work" in txt[:3000].lower():
        raise http.FetchError("CyberLeninka returned its browser-verification challenge for %s; not bypassing it" % url)
    return txt


def meta(h, name):
    return [html.unescape(x).strip() for x in re.findall(r'<meta name="%s" content="([^"]*)"' % name, h)]


def body_text(h):
    """Paragraph text inside <div class="ocr" itemprop="articleBody"> (div depth counted, the ad banner div is nested)."""
    m = re.search(r'<div class="ocr"[^>]*>', h)
    if not m:
        return ""
    depth, end = 1, len(h)
    for t in re.finditer(r"<div\b|</div>", h[m.end() :]):
        depth += 1 if t.group(0) == "<div" else -1
        if depth == 0:
            end = m.end() + t.start()
            break
    paras = []
    for p in re.findall(r"(?s)<p>(.*?)</p>", h[m.end() : end]):
        s = html.unescape(re.sub(r"<[^>]+>", "", p)).replace("﻿", "").replace("[email\xa0protected]", "").strip()
        if s:
            paras.append(s)
    return "\n\n".join(paras)


def article(slug, section):
    h = page("%s/article/n/%s" % (BASE, slug))
    one = lambda n: (meta(h, n) or [""])[0]
    lic = re.search(r'label-cc"[^>]*>\s*<img[^>]*/>\s*([^<]+)<', h)
    return {
        "slug": slug,
        "url": "%s/article/n/%s" % (BASE, slug),
        "section": section,
        "title": one("citation_title"),
        "authors": meta(h, "citation_author"),
        "year": one("citation_publication_date"),
        "journal": one("citation_journal_title"),
        "issn": one("citation_issn"),
        "publisher": one("citation_publisher"),
        "keywords": one("citation_keywords"),
        "license": (lic.group(1).strip() if lic else ""),
        "abstract": one("description"),
        "text": body_text(h),
    }


def listing(section, n):
    h = page("%s/article/c/%s%s" % (BASE, section, "/%d" % n if n > 1 else ""))
    slugs = list(dict.fromkeys(re.findall(r'href="/article/n/([^"/]+)"', h)))
    last = max([int(x) for x in re.findall(r'href="/article/c/%s/(\d+)"' % re.escape(section), h)] or [n])
    return slugs, last


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, kept, skipped = [], 0, 0
    for section in SECTIONS:
        n, last = 1, 1
        while n <= last and (limit is None or kept < limit):
            dest = out_dir / ("sample.jsonl" if limit is not None else "%s/page-%05d.jsonl" % (section, n))
            if limit is None and dest.exists():
                files.append(str(dest))
                if n == 1:
                    last = listing(section, 1)[1]
                n += 1
                continue
            slugs, last = listing(section, n)
            rows = []
            for slug in slugs:
                if limit is not None and kept + len(rows) >= limit:
                    break
                try:
                    a = article(slug, section)
                except http.FetchError as e:
                    if "verification" in str(e):
                        raise
                    skipped += 1
                    continue
                if a["text"]:
                    rows.append(a)
                else:
                    skipped += 1
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")
            mode = "a" if limit is not None and dest.exists() and files else "w"
            with open(tmp if limit is None else dest, mode, encoding="utf-8") as fh:
                for a in rows:
                    fh.write(json.dumps(a, ensure_ascii=False) + "\n")
            if limit is None:
                tmp.replace(dest)
            if str(dest) not in files:
                files.append(str(dest))
            kept += len(rows)
            n += 1
        if limit is not None and kept >= limit:
            break
    return {
        "files": files[:50],
        "records": kept,
        "notes": "%d articles with body text kept, %d skipped (no body or 404); sections %s" % (kept, skipped, ",".join(SECTIONS)),
    }

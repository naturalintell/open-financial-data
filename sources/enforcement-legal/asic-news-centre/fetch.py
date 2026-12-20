"""Fetch asic-news-centre: ASIC media releases, speeches, news items and articles (English).

Discovery: https://www.asic.gov.au/sitemap.xml lists every page (robots.txt allows crawling, only a Sitemap line).
URLs under /about-asic/news-centre/{find-a-media-release,speeches,news-items,articles}/ are fetched; the text of
<main id="main-content"> plus title and displayDate meta are stored in JSONL.

fetch(out_dir, limit=None)
  limit=N    -> newest N pages by sitemap lastmod
  limit=None -> all (about 7,100 pages), appended to news.jsonl, resumable (URLs already present are skipped)
"""

import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.asic.gov.au/sitemap.xml"
SECTIONS = ("find-a-media-release", "speeches", "news-items", "articles")
URL_RE = re.compile(r"<url>\s*<loc>([^<]+)</loc>\s*(?:<lastmod>([^<]+)</lastmod>)?", re.S)


def _urls():
    xml = http.get_text(SITEMAP, max_bytes=20_000_000)
    out = []
    for loc, lastmod in URL_RE.findall(xml):
        parts = loc.split("/")
        if "news-centre" in parts:
            i = parts.index("news-centre")
            if len(parts) > i + 2 and parts[i + 1] in SECTIONS:
                out.append((loc, lastmod or "", parts[i + 1]))
    out.sort(key=lambda t: t[1], reverse=True)
    return out


def _meta(page, name):
    m = re.search(r'<meta name="%s" content="([^"]*)"' % re.escape(name), page)
    return htmlmod.unescape(m.group(1)) if m else None


def _parse(url, lastmod, section, page):
    title = re.search(r"<title>(.*?)</title>", page, re.S)
    m = re.search(r'<main id="main-content".*?</main>', page, re.S)
    body = m.group(0) if m else page
    body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", body, flags=re.S)
    body = re.sub(r"</(p|div|li|h[1-6]|tr)>", "\n", body)
    body = re.sub(r"<[^>]+>", " ", body)
    body = re.sub(r"[ \t\r\f\v]+", " ", htmlmod.unescape(body))
    body = re.sub(r"\n\s*", "\n", body).strip()
    return {
        "url": url,
        "section": section,
        "lastmod": lastmod,
        "title": htmlmod.unescape(title.group(1)).replace(" | ASIC", "").strip() if title else None,
        "display_date": _meta(page, "displayDate"),
        "created": _meta(page, "dcterms.date.created"),
        "text": body,
    }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "news.jsonl"
    done = set()
    if limit is None and out.exists():
        for line in open(out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["url"])
            except Exception:
                pass
    todo = [u for u in _urls() if u[0] not in done]
    if limit is not None:
        todo = todo[:limit]
    n = 0
    with open(out, "a" if limit is None else "w", encoding="utf-8") as fh:
        for url, lastmod, section in todo:
            try:
                page = http.get_text(url, max_bytes=3_000_000)
            except http.FetchError as e:
                if e.status in (404, 410):
                    continue
                raise
            fh.write(json.dumps(_parse(url, lastmod, section, page), ensure_ascii=False) + "\n")
            n += 1
    return {"files": [str(out)], "records": n, "notes": "%d pages fetched this run, %d already present" % (n, len(done))}

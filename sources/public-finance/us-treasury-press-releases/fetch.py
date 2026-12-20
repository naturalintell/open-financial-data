"""Fetch us-treasury-press-releases: U.S. Department of the Treasury press releases and media advisories (home.treasury.gov).

Index:   https://home.treasury.gov/sitemap.xml (one file, about 2.5 MB; lists every /news/press-releases/<id> and /news/media-advisories/<id> URL with lastmod)
Page:    https://home.treasury.gov/news/press-releases/<id>  (server-rendered Drupal; body is div.field--name-field-news-body)
Output:  press_releases.jsonl, one object per page: {url, lastmod, type, title, text}

fetch(out_dir, limit=None)
  limit=N    -> N pages spread evenly over the sitemap ordered by date (so the sample spans 1996-2026)
  limit=None -> every press release and media advisory (about 16,200 pages), resumable: urls already in the jsonl are skipped
"""

import html
import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://home.treasury.gov/sitemap.xml"
KINDS = ("/news/press-releases/", "/news/media-advisories/")
_BODY = re.compile(r"<div[^>]*field--name-field-news-body[^>]*>(.*?)</div>\s*(?:<div|</article|<footer|<section)", re.S)


def _text(fragment):
    fragment = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", fragment)
    fragment = re.sub(r"(?i)</(p|div|li|h[1-6]|tr|br)>|<br\s*/?>", "\n", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    fragment = html.unescape(fragment)
    return re.sub(r"[ \t\xa0]+", " ", re.sub(r"\n\s*\n+", "\n\n", fragment)).strip()


def _index():
    xml = http.get_text(SITEMAP, max_bytes=20_000_000)
    rows = []
    for loc, last in re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]*)</lastmod>", xml):
        if any(k in loc for k in KINDS) and "placeholder" not in loc:
            rows.append((last, loc))
    rows.sort()
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _index()
    if limit is not None:
        step = max(1, len(rows) // limit)
        rows = rows[::step][:limit]
    path = out_dir / "press_releases.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["url"])
            except Exception:
                pass
    n = 0
    with open(path, "a", encoding="utf-8") as fh:
        for last, url in rows:
            if url in done:
                continue
            try:
                page = http.get_text(url, max_bytes=2_000_000)
            except Exception as e:  # a missing page must not stop a 16,000-page run
                fh.write(json.dumps({"url": url, "lastmod": last, "error": str(e)[:200]}) + "\n")
                continue
            m = _BODY.search(page)
            title = re.search(r"<title>(.*?)</title>", page, re.S)
            fh.write(
                json.dumps(
                    {
                        "url": url,
                        "lastmod": last,
                        "type": "media-advisory" if "/media-advisories/" in url else "press-release",
                        "title": html.unescape(title.group(1)).split(" | ")[0].strip() if title else "",
                        "text": _text(m.group(1)) if m else "",
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            n += 1
    return {"files": [str(path)], "records": n, "notes": "%d pages written (of %d selected from the sitemap)" % (n, len(rows))}

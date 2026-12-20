"""Fetch fsb-consultation-responses: Financial Stability Board public responses to its consultations.

The XML sitemap lists one page per consultation ('.../YYYY/MM/public-responses-to-consultation-on-...'); each page lists every respondent letter as a PDF
under /uploads/.
  - pages/<slug>.html     the responses page
  - responses/<slug>/<file>.pdf
  - index.jsonl           consultation slug, url, response urls

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest consultations, at most 4 letters each
  limit=None -> every consultation page and every letter (resumable by file)
"""

import json
import re
from pathlib import Path
from urllib.parse import unquote, urljoin

from ofd import http

BASE = "https://www.fsb.org"
IDX = BASE + "/consultations/responses-to-past-consultations/"
PAGE_RE = re.compile(r'href="(https://www\.fsb\.org/(20\d\d)/(\d\d)/public-responses[^"#?]*)"')


def _pages():
    """Public-responses pages, newest first, from the site's XML sitemap (the HTML index is not paginated)."""
    xml = http.get_text(BASE + "/sitemap.xml")
    urls = re.findall(r"<loc>(https://www\.fsb\.org/(20\d\d)/(\d\d)/[^<]*public-responses[^<]*)</loc>", xml)
    urls = sorted(set((y, m, u) for u, y, m in urls), reverse=True)
    return [u for _, _, u in urls]


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    for s in ("pages", "responses"):
        (out / s).mkdir(parents=True, exist_ok=True)
    pages = _pages()
    if limit:
        pages = pages[:limit]
    index, nfiles, files = [], 0, []
    for url in pages:
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        t = http.get_text(url)
        (out / "pages" / (slug + ".html")).write_text(t, encoding="utf-8")
        pdfs = [urljoin(BASE, p) for p in dict.fromkeys(re.findall(r'href="([^"]+\.pdf)"', t)) if "/uploads/" in p]
        title = re.search(r"<title>([^<]*)</title>", t)
        index.append({"slug": slug, "url": url, "title": title.group(1).strip() if title else "", "responses": pdfs})
        for u in pdfs[:4] if limit else pdfs:
            dest = out / "responses" / slug / re.sub(r"[^A-Za-z0-9._-]+", "_", unquote(u.rsplit("/", 1)[-1]))
            if dest.exists():
                continue
            try:
                http.download(u, dest, max_bytes=3_000_000 if limit else None, resume=False)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            nfiles += 1
            files.append(str(dest))
    (out / "index.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in index), encoding="utf-8")
    return {
        "files": files[:20],
        "records": len(index),
        "notes": "%d consultations, %d letter urls, %d downloaded" % (len(index), sum(len(r["responses"]) for r in index), nfiles),
    }

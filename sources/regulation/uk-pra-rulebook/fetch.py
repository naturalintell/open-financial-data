"""Fetch uk-pra-rulebook: the Bank of England PRA Rulebook (rules and guidance) with its dated version history.

Route (checked live): sitemap https://www.prarulebook.co.uk/_api/sitemap/getsitemap lists every Part (/pra-rules/<part>)
and every guidance document (/guidance/<kind>/<doc>). Each page shows the current text; links of the form
<page>/DD-MM-YYYY are the dated "as at" versions of the same Part. robots.txt allows these paths.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N pages spread evenly over the sitemap (current version plus up to 2 earlier dated versions each)
  limit=None -> every Part and guidance page, current version and every dated version linked from it (resumable)
Raw HTML is saved; text extraction is the later stage.
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.prarulebook.co.uk"
SITEMAP = BASE + "/_api/sitemap/getsitemap"
DATED = re.compile(r'href="(/(?:pra-rules|guidance)/[^"#]+?/\d{2}-\d{2}-\d{4})(?:#[^"]*)?"')


def _save(url_path, out_dir):
    dest = out_dir / (url_path.strip("/").replace("/", "__") + ".html")
    if not dest.exists():
        http.download(BASE + url_path, dest)
    return dest


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    xml = http.get_text(SITEMAP)
    urls = [u[len(BASE) :] for u in re.findall(r"<loc>([^<]+)</loc>", xml) if "/pra-rules/" in u or "/guidance/" in u]
    urls = [u for u in urls if u.strip("/").count("/") >= 1 and u not in ("/pra-rules/crr-firms", "/guidance")]
    if limit is not None:
        step = max(1, len(urls) // max(1, limit))
        urls = urls[::step][:limit]
    files, n = [], 0
    for u in urls:
        try:
            page = _save(u, out_dir)
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        n += 1
        if len(files) < 30:
            files.append(str(page))
        html = page.read_text(encoding="utf-8", errors="replace")
        prefix = u.rstrip("/")
        versions = sorted({m for m in DATED.findall(html) if m.startswith(prefix + "/")})
        if limit is not None:
            versions = versions[:2]
        for v in versions:
            try:
                _save(v, out_dir)
                n += 1
            except http.FetchError as e:
                if e.status != 404:
                    raise
    return {
        "files": files,
        "records": n,
        "notes": "%d PRA Rulebook HTML pages (current and dated versions) from %d sitemap entries" % (n, len(urls)),
    }

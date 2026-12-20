"""Fetch harvard-corpgov-forum: the Harvard Law School Forum on Corporate Governance (about 13,400 posts since 2006).

Posts (law-firm memos, academic summaries, investor and proxy-advisor commentary on proxy season,
shareholder proposals, say on pay, stewardship, SEC rules) via the site's public WordPress REST API:
  https://corpgov.law.harvard.edu/wp-json/wp/v2/posts?per_page=100&page=N   (X-WP-Total gives the count)
robots.txt declares "Crawl-delay: 600" for all agents. The sample makes one request. A full run sleeps
CRAWL_DELAY seconds between pages (default 600, override with env OFD_CORPGOV_DELAY after asking Harvard);
that is about 134 pages, so it is resumable and each page is its own file.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: one request for the newest N posts
  limit=None -> every page of 100 posts, newest first, skipping pages already saved
"""

import json
import os
import time
from pathlib import Path

from ofd import http

API = "https://corpgov.law.harvard.edu/wp-json/wp/v2/posts"
FIELDS = "id,date,modified,link,slug,title,content,categories,tags,author"
CRAWL_DELAY = float(os.environ.get("OFD_CORPGOV_DELAY", "600"))


def _page(page, per_page):
    return http.get(API, params={"per_page": per_page, "page": page, "_fields": FIELDS, "orderby": "date", "order": "desc"})


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit:
        r = _page(1, min(int(limit), 100))
        posts = r.json()
        dest = out_dir / "posts_sample.json"
        dest.write_text(json.dumps(posts), encoding="utf-8")
        total = int(r.headers.get("x-wp-total", 0))
        return {"files": [str(dest)], "records": len(posts), "notes": "site reports %d posts in total" % total}
    files, n, page, pages = [], 0, 1, None
    while pages is None or page <= pages:
        dest = out_dir / ("posts_p%04d.json" % page)
        if dest.exists():
            posts = json.loads(dest.read_text(encoding="utf-8"))
            if pages is None:
                pages = int((http.head(API, params={"per_page": 100}).get("x-wp-totalpages", 0))) or page
        else:
            try:
                r = _page(page, 100)
            except http.FetchError as e:
                if e.status == 400:  # page beyond the last
                    break
                raise
            pages = int(r.headers.get("x-wp-totalpages", page))
            posts = r.json()
            dest.write_text(json.dumps(posts), encoding="utf-8")
            if page < pages:
                time.sleep(CRAWL_DELAY)
        files.append(str(dest))
        n += len(posts)
        page += 1
    return {"files": files[:30], "records": n, "notes": "%d pages of 100" % (pages or 0)}

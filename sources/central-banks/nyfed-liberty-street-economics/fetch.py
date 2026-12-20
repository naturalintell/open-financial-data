"""Fetch nyfed-liberty-street-economics: Liberty Street Economics, the New York Fed's research blog (full post text).

WordPress REST API, keyless:
  GET https://libertystreeteconomics.newyorkfed.org/wp-json/wp/v2/posts?per_page=100&page=N&_embed=0
Each post has id, date, link, title, rendered HTML content, excerpt, author id and categories. Also saves the category lookup (the users endpoint
is closed to anonymous clients; author names appear in each post's closing bio block).

fetch(out_dir, limit=None)
  limit=N    -> newest N posts
  limit=None -> all posts (about 1,800), 100 per page file; resumable by page
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://libertystreeteconomics.newyorkfed.org/wp-json/wp/v2"
FIELDS = "id,date,modified,slug,link,title,content,excerpt,author,categories,tags"


def _lookup(name, out_dir):
    dest = out_dir / (name + ".json")
    if not dest.exists():
        items, page = [], 1
        while True:
            try:
                batch = http.get_json("%s/%s" % (BASE, name), params={"per_page": 100, "page": page, "_fields": "id,name,slug"})
            except http.FetchError as e:
                if e.status == 400:
                    break
                raise
            items += batch
            if len(batch) < 100:
                break
            page += 1
        dest.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "posts").mkdir(parents=True, exist_ok=True)
    files = [_lookup("categories", out_dir)]
    per_page = 100 if limit is None else min(100, limit)
    page, n = 1, 0
    while True:
        dest = out_dir / "posts" / ("page-%04d.json" % page)
        if dest.exists() and limit is None:
            batch = json.loads(dest.read_text(encoding="utf-8"))
        else:
            try:
                batch = http.get_json(
                    BASE + "/posts", params={"per_page": per_page, "page": page, "_fields": FIELDS, "orderby": "date", "order": "desc"}
                )
            except http.FetchError as e:
                if e.status == 400:  # page beyond the last
                    break
                raise
            dest.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
        n += len(batch)
        if len(batch) < per_page or (limit is not None and n >= limit):
            break
        page += 1
    return {"files": files, "records": n, "notes": "posts newest first"}

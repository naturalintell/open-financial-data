"""Fetch canada-gazette-regulations: Canada Gazette Part I (proposed regulations, notices) and Part II (enacted regulations, SOR/SI).

Structure (English pages, HTML, keyless):
  https://gazette.gc.ca/rp-pr/p2/<year>/index-eng.html                    list of Part II issues for the year
  https://gazette.gc.ca/rp-pr/p2/<year>/<date>/html/index-eng.html        issue contents; links like sor-dors248-eng.html
  https://gazette.gc.ca/rp-pr/p2/<year>/<date>/html/sor-dors248-eng.html  one regulation with its Regulatory Impact Analysis Statement
  same under /p1/ for Part I (proposed regulations with RIAS, ministerial notices, commission notices)
HTML issue pages exist from 2011 (Part I) and 2012 (Part II); some index hrefs carry stray spaces, which the regexes tolerate; older issues are PDF only and are not fetched here.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest Part II issue index plus its first N documents
  limit=None -> every Part I and Part II issue with HTML, from 2011 (Part I) / 2012 (Part II); all documents; resumable (existing files skipped)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

B = "https://gazette.gc.ca"


def get(url):
    try:
        return http.get(url).content
    except http.FetchError as e:
        if e.status in (404, 403):
            return None
        raise


def issues(part, year):
    raw = get("%s/rp-pr/%s/%d/index-eng.html" % (B, part, year))
    if not raw:
        return []
    return sorted(
        set(re.findall(r'href="\s*(/rp-pr/%s/%d/[0-9a-z-]+/html/index-eng\.html)\s*"' % (part, year), raw.decode("utf-8", "replace"))),
        reverse=True,
    )


def docs(issue_path):
    raw = get(B + issue_path)
    if not raw:
        return None, []
    base = issue_path.rsplit("/", 1)[0]
    links = re.findall(r'href="\s*(?:\./)?([A-Za-z0-9_-]+-eng\.html)\s*"', raw.decode("utf-8", "replace"))
    return raw, [base + "/" + l for l in dict.fromkeys(links) if not l.startswith("index-")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    files, n = [], 0
    if limit is not None:
        plan = [("p2", this)]
    else:
        plan = [(p, y) for y in range(this, 2010, -1) for p in ("p2", "p1")]
    for part, year in plan:
        for issue in issues(part, year):
            idx, dlist = docs(issue)
            if idx is None:
                continue
            ipath = out_dir / issue.lstrip("/")
            ipath.parent.mkdir(parents=True, exist_ok=True)
            ipath.write_bytes(idx)
            files.append(str(ipath))
            for d in dlist:
                dest = out_dir / d.lstrip("/")
                if dest.exists() and limit is None:
                    files.append(str(dest))
                    continue
                raw = get(B + d)
                if raw:
                    dest.write_bytes(raw)
                    files.append(str(dest))
                    n += 1
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "sample"}
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample"}
    return {"files": files, "records": n, "notes": "records = document pages"}

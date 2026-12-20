"""Fetch kickstarter-webrobots: Web Robots monthly crawl of every Kickstarter project (reward crowdfunding).

https://webrobots.io/kickstarter-datasets/ lists one scrape per month (since 2014; monthly since March 2016) as JSON.gz and as a
CSV zip on S3: https://s3.amazonaws.com/weruns/forfun/Kickstarter/Kickstarter_<timestamp>.zip. Each scrape is the complete
crawl, so the newest one supersedes older ones except for state changes. The CSV zip (about 143 MB, 35 CSV parts, 689 MB) has one row
per project: name, blurb, goal, pledged, backers_count, state, category (JSON), creator (JSON), location (JSON), country, currency,
created/launched/deadline/state_changed epochs, staff_pick, spotlight, usd_pledged.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N*2 KB of the first CSV part of the newest zip, read by HTTP Range
  limit=None -> download the newest zip (resumable); set ALL_SNAPSHOTS=True to take every monthly zip
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://webrobots.io/kickstarter-datasets/"
ALL_SNAPSHOTS = False


def _zips():
    html = http.get_text(PAGE)
    urls = sorted(set(re.findall(r"https://s3\.amazonaws\.com/weruns/forfun/Kickstarter/Kickstarter_[0-9T_\-]+Z\.zip", html)))
    if not urls:
        raise RuntimeError("no Kickstarter zip links found on %s" % PAGE)
    return urls


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = _zips()
    if limit is not None:
        z = http.open_remote_zip(urls[-1])
        member = z.namelist()[0]
        dest = out_dir / "kickstarter_head.csv"
        with z.open(member) as src:
            blob = src.read(limit * 2048)
        dest.write_bytes(blob)
        return {"files": [str(dest)], "records": blob.count(b'\n"'), "notes": "head of %s in %s" % (member, urls[-1].rsplit("/", 1)[1])}
    files = []
    for u in urls if ALL_SNAPSHOTS else urls[-1:]:
        dest = out_dir / u.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(u, dest, timeout=300)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d snapshot zip(s)" % len(files)}

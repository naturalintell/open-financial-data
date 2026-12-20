"""Fetch fed-board-press-releases: Federal Reserve Board press releases 2006-present with release times.

federalreserve.gov/newsevents/pressreleases.htm links one index page per year: 2006all.htm ... 2015all.htm and
2016-press.htm onward (date, headline, link). Each release page (pressreleases/<category><YYYYMMDD><letter>.htm,
categories: monetary, bcreg (banking and consumer regulation), orders (enforcement), other, enforcement) carries the exact
date, 'For release at 2:00 p.m. EDT' time line, headline and full text: FOMC statements and implementation notes, discount-rate
actions, emergency lending facilities, swap lines, stress-test results, rule proposals and finals, enforcement actions.
These are the timestamped rule/decision events that drive market reactions.

Output: index/<year>.html (raw year index) and releases/<id>.html (the article block of each release page, with the
date and release-time lines kept).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest releases from the newest year index
  limit=None -> every release in every year index since 2006 (resumable: existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://www.federalreserve.gov"
HOME = ROOT + "/newsevents/pressreleases.htm"
LINK = re.compile(r'href="(/newsevents/pressreleases/([a-z]+\d{8}[a-z]?)\.htm)"')


def _year_pages():
    html = http.get_text(HOME)
    pages = re.findall(r'href="(/newsevents/pressreleases/(\d{4})(?:all|-press))\.htm"', html)
    seen, out = set(), []
    for path, year in pages:
        if year not in seen:
            seen.add(year)
            out.append((year, ROOT + path + ".htm"))
    return sorted(out, reverse=True)


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    (out / "index").mkdir(parents=True, exist_ok=True)
    (out / "releases").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for year, url in _year_pages():
        idx = out / "index" / (year + ".html")
        if not idx.exists() or limit:
            idx.write_bytes(http.get(url).content)
        ids = []
        for _, rid in LINK.findall(idx.read_text(encoding="utf-8", errors="replace")):
            if rid not in ids:
                ids.append(rid)
        for rid in ids:
            if limit and n >= limit:
                break
            dest = out / "releases" / (rid + ".html")
            if not dest.exists():
                try:
                    h = http.get(ROOT + "/newsevents/pressreleases/%s.htm" % rid).text
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
                a = h.find('<div id="article">')
                b = h.find("<footer", a)
                dest.write_text(h[a : b if b > a else None] if a >= 0 else h, encoding="utf-8")
            files.append(str(dest))
            n += 1
        files.append(str(idx))
        if limit and n >= limit:
            break
    return {"files": files[:20], "records": n, "notes": "%d release pages" % n}

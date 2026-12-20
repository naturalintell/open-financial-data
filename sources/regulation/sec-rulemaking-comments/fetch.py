"""Fetch sec-rulemaking-comments: SEC rule releases and the public comment letters filed on each rule proposal.

Needs OFD_CONTACT in .env (SEC fair-access policy: a contact email in the User-Agent; sent to sec.gov only).

URL patterns, checked against Internet Archive copies of sec.gov (live access needs the contact header):
  https://www.sec.gov/comments/s7-NN-YY/s7NNYY.htm                      index of comment letters for rule file number S7-NN-YY
  https://www.sec.gov/comments/s7-YYYY-NN/s7YYYYNN.htm                  same index for file numbers from 2024 (new format; e.g. S7-2024-01)
  <index>?page=N                                                        the index is paged (about 60 links per page; climate rule S7-10-22 has 166 pages)
  https://www.sec.gov/comments/{fn}/{compact}-{id}.htm|.html|.pdf       one comment letter (also {compact}-typea.htm form letters)

The file numbers are enumerated directly (S7-01-YY ... S7-99-YY, and S7-YYYY-01 ... for new-format years) because the rule
index page is a JavaScript table; a year's scan stops after MISS_LIMIT consecutive misses. The pager on each index is followed
to its last page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N comment-letter files, starting from the newest year
  limit=None -> every file number back to START_YY, every page of every index (resumable: existing files are skipped)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import config, http

BASE = "https://www.sec.gov/comments/"
MISS_LIMIT = 12
START_YY = 1998  # first year with online S7 comment pages
NEW_FORMAT_FROM = 2023  # file numbers S7-YYYY-NN seen from 2024; probe both formats from 2023 to be safe
PAGE = re.compile(r"\?page=(\d+)")


def _years():
    y = dt.date.today().year
    while y >= START_YY:
        yield y
        y -= 1


def _letters(html, fn, compact):
    """Comment-letter paths linked from an index page (the index itself and pager links excluded)."""
    pattern = r'href="(?:https?://www\.sec\.gov)?(/comments/%s/[^"#?]+\.(?:htm|html|pdf|txt))"' % re.escape(fn)
    return [p for p in sorted(set(re.findall(pattern, html, re.I))) if not p.endswith("/%s.htm" % compact)]


def _fetch_one(out_dir, fn, compact, limit_left, files):
    """Download the paged index of one rule and its letters. Returns letters saved, or None if the index does not exist."""
    n, page, last = 0, 0, 0
    while page <= last:
        name = "%s.htm" % compact if page == 0 else "%s_page%d.htm" % (compact, page)
        idx = out_dir / fn / name
        if not idx.exists():
            url = "%s%s/%s.htm" % (BASE, fn, compact) + ("" if page == 0 else "?page=%d" % page)
            http.download(url, idx)
        html = idx.read_text(encoding="utf-8", errors="replace")
        last = max([last] + [int(x) for x in PAGE.findall(html)])
        for path in _letters(html, fn, compact):
            if limit_left is not None and n >= limit_left:
                return n
            dest = out_dir / fn / path.rsplit("/", 1)[1]
            if not dest.exists():
                try:
                    http.download("https://www.sec.gov" + path, dest)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
            n += 1
            if len(files) < 20:
                files.append(str(dest))
        page += 1
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    files = []
    for year in _years():
        yy = "%02d" % (year % 100)
        styles = []
        if year >= NEW_FORMAT_FROM:
            styles.append((lambda k, y=year: "s7-%d-%02d" % (y, k), lambda k, y=year: "s7%d%02d" % (y, k)))
        styles.append((lambda k, y=yy: "s7-%02d-%s" % (k, y), lambda k, y=yy: "s7%02d%s" % (k, y)))
        for fn_of, compact_of in styles:
            misses = 0
            for num in range(1, 100):
                if misses >= MISS_LIMIT:
                    break
                fn, compact = fn_of(num), compact_of(num)
                try:
                    got = _fetch_one(out_dir, fn, compact, None if limit is None else limit - n, files)
                    misses = 0
                except http.FetchError as e:
                    if e.status in (403, 404):
                        misses += 1
                        if e.status == 403:  # SEC rejects clients that did not declare a contact email
                            config.require("OFD_CONTACT", "SEC answers 403 without a contact email in the User-Agent.")
                        continue
                    raise
                n += got
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "sample of %d comment files" % n}
    return {"files": files, "records": n, "notes": "%d comment files" % n}

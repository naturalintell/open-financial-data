"""Fetch occ-interpretations-and-decisions: OCC "Interpretations and Actions" (monthly, 1996-present).

Each month the OCC lists, with PDF letters: interpretive letters (legal opinions on bank powers), corporate decisions and
conditional approvals (charters, conversions, mergers, branch and capital applications), CRA decisions (merger/branch
approvals with CRA analysis), supervisory conditions letters, no-objection letters, and community development investment
letters. Monthly pages: /topics/charters-and-licensing/interpretations-and-decisions/<YYYY>/interpretations-and-actions-<mon>-<YYYY>.html.
Since 2025 the OCC no longer builds monthly pages; the index page lists the most recent letters, which are also fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N newest letters (index page first, then monthly pages newest first)
  limit=None -> every letter in every monthly page and the index page (resumable)
"""

import datetime
import re
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse

from ofd import http

# www.occ.gov's IPv6 route often black-holes (30 s connect stall per request); prefer IPv4 for that host only.
_getaddrinfo = socket.getaddrinfo


def _prefer_v4(host, *a, **k):
    res = _getaddrinfo(host, *a, **k)
    if str(host).endswith("occ.gov"):
        v4 = [r for r in res if r[0] == socket.AF_INET]
        return v4 or res
    return res


socket.getaddrinfo = _prefer_v4

BASE = "https://www.occ.gov"
ROOT = BASE + "/topics/charters-and-licensing/interpretations-and-decisions/"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
FIRST_YEAR = 1996


def _pdfs(html, page_url):
    out = []
    for h in re.findall(r'href="([^"]+\.pdf)"', html, re.I):
        u = urljoin(page_url, h)
        if "interpretations-and-decisions" in u or "interpretations-and-actions" in u or "/static/" in u:
            if u not in out:
                out.append(u)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(exist_ok=True)
    files, n, pages, seen = [], 0, 0, set()

    def grab(u):
        nonlocal n
        name = "_".join(urlparse(u).path.strip("/").split("/")[-2:])
        if name in seen:
            return False
        seen.add(name)
        dest = out_dir / "pdf" / name
        if not dest.exists():
            try:
                http.download(u, dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    return False
                raise
        files.append(str(dest))
        n += 1
        return limit is not None and n >= limit

    # recent letters listed on the index page
    idx_url = ROOT + "index-interpretations-and-decisions.html"
    idx = http.get_text(idx_url)
    (out_dir / "pages" / "index.html").write_text(idx, encoding="utf-8")
    files.append(str(out_dir / "pages" / "index.html"))
    for u in _pdfs(idx, idx_url):
        if grab(u):
            return {"files": files, "records": n, "notes": "sample: %d letters from the index page" % n}
    today = datetime.date.today()
    for y in range(today.year, FIRST_YEAR - 1, -1):
        for m in range(12, 0, -1):
            if (y, m) > (today.year, today.month):
                continue
            url = "%s%d/interpretations-and-actions-%s-%d.html" % (ROOT, y, MONTHS[m - 1], y)
            try:
                html = http.get_text(url)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            pages += 1
            p = out_dir / "pages" / ("%d-%02d.html" % (y, m))
            p.write_text(html, encoding="utf-8")
            files.append(str(p))
            for u in _pdfs(html, url):
                if grab(u):
                    return {"files": files, "records": n, "notes": "sample: %d letters, %d monthly pages" % (n, pages)}
    return {"files": files, "records": n, "notes": "%d letters from %d monthly pages plus the index page" % (n, pages)}

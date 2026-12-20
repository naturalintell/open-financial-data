"""Fetch occ-bulletins: OCC Bulletins (supervisory and regulatory guidance to national banks, federal savings
associations and federal branches; the OCC's counterpart to Fed SR letters and FDIC FILs), 2000 to present.

The index page links one listing per year (ID, date, title); each bulletin is an HTML page at
/news-issuances/bulletins/<year>/bulletin-<year>-<n>.html (summary, background, links to the rule or guidance).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N bulletins
  limit=None -> every bulletin of every year listing (resumable: existing pages skipped), plus index.jsonl
"""

import html as htmllib
import json
import re
import socket
from pathlib import Path

from ofd import http

BASE = "https://www.occ.gov"
INDEX = BASE + "/news-events/newsroom/news-issuances-by-year/bulletins/index-bulletins.html"
YEAR = re.compile(r'href="(?:https://www\.occ\.gov)?(/news-events/newsroom/news-issuances-by-year/bulletins/(\d{4})-bulletins\.html)"')
ROW = re.compile(r"(?s)<tr[^>]*>(.*?)</tr>")
CELL = re.compile(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>")
HREF = re.compile(r'href="([^"]+)"')
TAG = re.compile(r"<[^>]+>")


def _prefer_ipv4():
    """occ.gov publishes an AAAA record that is unreachable from some networks; urllib then waits out the full
    timeout on IPv6 before falling back. Try IPv4 addresses first (IPv6 stays as fallback)."""
    real = socket.getaddrinfo

    def getaddrinfo(*a, **kw):
        res = real(*a, **kw)
        return sorted(res, key=lambda r: r[0] != socket.AF_INET)

    socket.getaddrinfo = getaddrinfo


def _clean(s):
    return htmllib.unescape(re.sub(r"\s+", " ", TAG.sub(" ", s))).strip()


def fetch(out_dir, limit=None):
    _prefer_ipv4()
    out_dir = Path(out_dir)
    (out_dir / "bulletins").mkdir(parents=True, exist_ok=True)
    years = sorted({(int(y), p) for p, y in YEAR.findall(http.get_text(INDEX))}, reverse=True)
    index = []
    for y, path in years:
        page = http.get_text(BASE + path)
        rows = []
        for row in ROW.findall(page):
            cells = CELL.findall(row)
            m = HREF.search(row)
            if len(cells) >= 3 and m and "/bulletins/" in m.group(1):
                rows.append(
                    {
                        "year": y,
                        "date": _clean(cells[0]),
                        "id": _clean(cells[1]),
                        "title": _clean(cells[2]),
                        "url": m.group(1) if m.group(1).startswith("http") else BASE + m.group(1),
                    }
                )
        rows.sort(key=lambda r: [int(x) for x in re.findall(r"\d+", r["id"])], reverse=True)
        for r in rows:
            index.append(r)
            if limit is not None and len(index) >= limit:
                break
        if limit is not None and len(index) >= limit:
            break
    files = []
    idx = out_dir / "index.jsonl"
    idx.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in index), encoding="utf-8")
    files.append(str(idx))
    for r in index:
        dest = out_dir / "bulletins" / r["url"].rsplit("/", 1)[-1]
        if not dest.exists():
            try:
                dest.write_text(http.get_text(r["url"]), encoding="utf-8")
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
    return {"files": files[:25], "records": len(index), "notes": "%d bulletins from %d year listings" % (len(index), len(years))}

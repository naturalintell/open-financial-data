"""Fetch occ-cra-performance-evaluations: OCC public CRA performance evaluations (PDF), 1996-present.

The OCC publishes, per month, a table (charter number, bank, city, state, evaluation date, rating, exam type) whose
charter-number links point to the examiner-written evaluation PDF at /static/cra/craeval/<MonYY>/<charter>.pdf.
Path: index page -> one page per year -> one page per month -> PDFs.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest evaluations (month tables are saved too)
  limit=None -> every evaluation, all years (resumable: existing PDFs skipped)
"""

import re
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse

from ofd import http

# www.occ.gov publishes AAAA records whose IPv6 route often black-holes (30 s connect stall per request);
# prefer IPv4 for that host only.
_getaddrinfo = socket.getaddrinfo


def _prefer_v4(host, *a, **k):
    res = _getaddrinfo(host, *a, **k)
    if str(host).endswith("occ.gov"):
        v4 = [r for r in res if r[0] == socket.AF_INET]
        return v4 or res
    return res


socket.getaddrinfo = _prefer_v4

BASE = "https://www.occ.gov"
INDEX = BASE + "/topics/consumers-and-communities/cra/perfomance-evaluations-by-month/index-cra-ratings-and-performance-evaluations.html"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _links(html, pattern):
    seen, out = set(), []
    for m in re.finditer(r'href="([^"]*)"', html):
        h = m.group(1)
        if re.search(pattern, h, re.I) and h not in seen:
            seen.add(h)
            out.append(h)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "months").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(exist_ok=True)
    years = sorted(_links(http.get_text(INDEX), r"cra-performance-evaluations-\d{4}\.html$"), reverse=True)
    files, n, n_months = [], 0, 0
    done = False
    for y in years:
        ypage = http.get_text(urljoin(BASE, y))
        months = _links(ypage, r"cra-performance-evaluations-[a-z]{3,4}-\d{4}\.html$")
        # since late 2024 the month entries are OCC news releases whose anchor title mentions CRA evaluations
        for m in re.finditer(r'<a href="([^"]*news-releases/[^"]+)"[^>]*title="[^"]*CRA[^"]*"', ypage):
            if m.group(1) not in months:
                months.append(m.group(1))
        order = {h: i for i, h in enumerate(months)}

        def key(h, order=order):
            m = re.search(r"-([a-z]+)-(\d{4})\.html", h)
            if m and m.group(1)[:3] in MONTHS:
                return MONTHS.index(m.group(1)[:3])
            return 12 - order[h]  # news releases: listed newest first

        for mp in sorted(months, key=key, reverse=True):
            html = http.get_text(urljoin(BASE, mp))
            mpath = out_dir / "months" / Path(mp).name
            mpath.write_text(html, encoding="utf-8")
            files.append(str(mpath))
            n_months += 1
            for pdf in _links(html, r"/static/cra/craeval/.*\.pdf$"):
                dest = out_dir / "pdf" / urlparse(pdf).path.strip("/").replace("static/cra/craeval/", "").replace("/", "_")
                if not dest.exists():
                    try:
                        http.download(urljoin(BASE, pdf), dest, retries=2)
                    except http.FetchError as e:
                        if e.status in (403, 404):
                            continue
                        raise
                files.append(str(dest))
                n += 1
                if limit is not None and n >= limit:
                    done = True
                    break
            if done:
                break
        if done:
            break
    return {
        "files": files,
        "records": n,
        "notes": "%d evaluation PDFs from %d month pages (%d year pages listed)" % (n, n_months, len(years)),
    }

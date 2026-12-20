"""Fetch census-population-estimates: Census Population Estimates Program (PEP) bulk datasets.

https://www2.census.gov/programs-surveys/popest/datasets/<vintage>/<geography>/<topic>/...
Vintages: 1970-1980 ... 2020-2025, intercensal series (2000-2010, 2010-2020), 2020 modified race data. Geographies:
national, state, counties, metro (CBSA/CSA), cities (places, subcounty), puerto-rico. Topics: totals (components of
change) and asrh (age, sex, race, Hispanic origin). Files are csv (some txt).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest vintage only, the files under */totals/ (state, county, metro, city), each cut to
                its header plus N rows via a Range request
  limit=None -> every csv/txt file in every vintage folder (about 14 GB; see full_fetch_notes), resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/popest/datasets/"
KEEP = re.compile(r".*\.(csv|txt)$", re.I)


def _links(url):
    html = http.get_text(url)
    return [h for h in re.findall(r'href="([^"?][^"]*)"', html) if not h.startswith(("/", "http", "#", "?"))]


def _walk(url, depth=4):
    out = []
    for h in _links(url):
        if h.endswith("/"):
            if depth > 0:
                out += _walk(url + h, depth - 1)
        elif KEEP.match(h):
            out.append(url + h)
    return out


def _vintages():
    return sorted(h.rstrip("/") for h in _links(BASE) if re.fullmatch(r"\d{4}(-\d{4})?/", h))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    vint = _vintages()
    if limit is not None:
        latest = [v for v in vint if re.fullmatch(r"20\d\d-20\d\d", v)][-1]
        urls = [u for u in _walk(BASE + latest + "/", 3) if "/totals/" in u]
    else:
        urls = []
        for v in vint:
            urls += _walk(BASE + v + "/", 4)
    files, rows = [], 0
    for u in urls:
        dest = out_dir / u[len(BASE) :].replace("/", "__")
        if limit is None:
            if not dest.exists():
                http.download(u, dest)
            files.append(str(dest))
            continue
        raw = http.get(u, max_bytes=max(4000, limit * 1500)).content
        lines = raw.decode("utf-8", errors="replace").split("\n")[: limit + 1]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d files across %d vintage folders" % (len(urls), len(vint))}

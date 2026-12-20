"""Fetch global-q-factors: the q-factor model data library (global-q.org), Hou, Mo, Xue and Zhang.

https://global-q.org/factors.html links CSV files (q5 factors, 18 and 6 benchmark portfolios) at daily, weekly,
weekly Wednesday-to-Wednesday, monthly, quarterly and annual frequencies, plus an xlsx of recent factor performance.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N linked files
  limit=None -> every linked csv/xlsx on the factors page (resumable)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://global-q.org/factors.html"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    links = []
    for m in re.findall(r'href="(/uploads/[^"]+\.(?:csv|xlsx|xls|pdf))"', html):
        if m not in links:
            links.append(m)
    page = out_dir / "factors.html"
    page.write_text(html, encoding="utf-8")
    files = [str(page)]
    rows = 0
    for m in links[: limit if limit is not None else None]:
        dest = out_dir / m.rsplit("/", 1)[1]
        if not dest.exists():
            http.download("https://global-q.org" + m, dest)
        files.append(str(dest))
        if dest.suffix == ".csv":
            rows += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "%d files linked on the page" % len(links)}

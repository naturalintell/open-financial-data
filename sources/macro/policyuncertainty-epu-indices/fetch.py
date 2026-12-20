"""Fetch policyuncertainty-epu-indices: Baker-Bloom-Davis Economic Policy Uncertainty index family.

policyuncertainty.com publishes news-text-based indices (share of newspaper articles mentioning economy, policy and
uncertainty terms): the daily US index since 1985, the monthly US index since 1900, categorical indices (monetary, fiscal,
trade, health care, regulation...), Trade Policy Uncertainty, Global EPU, 20+ country indices, debt-ceiling/shutdown and
migration-fear series. The site's data pages link .xlsx/.csv files under /media/. The crawler reads the index page and
every linked .html page, collects the data-file links, and downloads each file raw (xlsx must be parsed later).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N data files found (the daily CSV is always included first)
  limit=None -> every data file linked from the site's .html pages (resumable: existing files skipped)
"""

import re
from pathlib import Path
from urllib.parse import quote, urljoin

from ofd import http

ROOT = "https://www.policyuncertainty.com/"
FIRST = ["media/All_Daily_Policy_Data.csv", "media/All_Daily_TPU_Data.csv"]


def _links(html, base):
    return [urljoin(base, h) for h in re.findall(r'href="([^"#]+)"', html)]


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pages = {ROOT}
    home = http.get_text(ROOT)
    pages.update(u for u in _links(home, ROOT) if u.startswith(ROOT) and u.endswith(".html"))
    data = [ROOT + f for f in FIRST]
    for p in sorted(pages):
        try:
            html = http.get_text(p)
        except http.FetchError:
            continue
        for u in _links(html, p):
            u = u.replace("://policyuncertainty.com", "://www.policyuncertainty.com")
            if "/media/" in u and re.search(r"\.(xlsx|xls|csv|zip)$", u, re.I) and u not in data:
                data.append(u)
        if limit and len(data) >= limit + 3:
            break
    files, total = [], 0
    for u in data[:limit] if limit else data:
        dest = out / u.rsplit("/", 1)[-1].replace("%20", " ")
        if not dest.exists():
            try:
                http.download(quote(u, safe=":/%"), dest)
            except http.FetchError:
                continue
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files[:20], "records": len(files), "notes": "%d data files, %d bytes" % (len(files), total)}

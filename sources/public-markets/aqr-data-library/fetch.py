"""Fetch aqr-data-library: AQR Capital Management's public factor datasets (xlsx).

The index https://www.aqr.com/Insights/Datasets links one page per dataset (Betting Against Beta, Quality Minus Junk,
Value and Momentum Everywhere, The Devil in HML's Details, Momentum Indices). Each page links one or more
/-/media/AQR/Documents/Insights/Data-Sets/*.xlsx (or .pdf methodology) files, which are saved raw.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N files found
  limit=None -> every xlsx/pdf linked from every dataset page (resumable, existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.aqr.com"
INDEX = BASE + "/Insights/Datasets"
MEDIA = re.compile(r"/-/media/AQR/Documents/Insights/Data-Sets/[A-Za-z0-9_.%-]+\.(?:xlsx|xls|csv|pdf)")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = http.get_text(INDEX)
    pages = sorted(set(re.findall(r'href="(/Insights/Datasets/[^"?#]+)"', index)))
    links = []
    for p in pages:
        html = http.get_text(BASE + p)
        for m in MEDIA.findall(html):
            if m not in links:
                links.append(m)
    for m in MEDIA.findall(index):
        if m not in links:
            links.append(m)
    files = []
    for m in links[: limit if limit is not None else None]:
        dest = out_dir / m.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(BASE + m, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d dataset pages, %d data/methodology files linked" % (len(pages), len(links))}

"""Fetch uk-ons-funded-pension-schemes: ONS Funded occupational pension schemes in the UK, and Ownership of UK quoted shares.

Dataset pages on www.ons.gov.uk (re-read every run); every linked workbook under /file?uri= is downloaded:
  /economy/investmentspensionsandtrusts/datasets/fundedoccupationalpensionschemesintheuk   quarterly reference tables
  /economy/investmentspensionsandtrusts/datasets/ownershipofukshares                       biennial tables 2010-2024 (holders include pension funds)
Older editions of the pension dataset are on /previous/v1.. pages when they exist.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N workbooks
  limit=None -> every workbook linked (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.ons.gov.uk"
PAGES = [
    BASE + "/economy/investmentspensionsandtrusts/datasets/fundedoccupationalpensionschemesintheuk",
    BASE + "/economy/investmentspensionsandtrusts/datasets/fundedoccupationalpensionschemesintheuk/previous",
    BASE + "/economy/investmentspensionsandtrusts/datasets/ownershipofukshares",
]
HREF = re.compile(r'href="(/file\?uri=[^"]+\.xlsx?)"', re.I)


def _links():
    seen, out = set(), []
    pages = list(PAGES)
    for page in pages:
        try:
            html = http.get_text(page)
        except http.FetchError:
            continue
        if page.endswith("/previous"):
            for v in re.findall(r'href="([^"]*/previous/v\d+)"', html):
                pages.append(BASE + v if v.startswith("/") else v)
        for h in HREF.findall(html):
            url = BASE + urllib.parse.quote(urllib.parse.unquote(h.replace("&amp;", "&")), safe="/?=:()")
            if url not in seen:
                seen.add(url)
                out.append(url)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for url in _links():
        if limit is not None and n >= limit:
            break
        path = urllib.parse.unquote(url.split("uri=", 1)[1])
        name = path.split("/datasets/", 1)[-1].replace("/", "__").replace(" ", "_")
        dest = out_dir / name
        if not dest.exists():
            http.download(url, dest, timeout=300)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d ONS workbooks" % n}

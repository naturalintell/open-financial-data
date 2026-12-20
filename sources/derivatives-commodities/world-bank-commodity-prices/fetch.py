"""Fetch world-bank-commodity-prices: World Bank Commodity Price Data ("The Pink Sheet") and Commodity Markets Outlook.

The World Bank publishes monthly and annual nominal/real prices and price indices for about 70
commodities (energy, fertilizers, grains, oils and meals, other food, beverages, metals, precious
metals, raw materials) back to 1960, plus the monthly Pink Sheet PDF and the twice-yearly Commodity
Markets Outlook (CMO). The files sit on thedocs.worldbank.org under hash-bearing paths that change
each release, so the links are scraped from the landing page:
  https://www.worldbank.org/en/research/commodity-markets

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N linked files (Monthly xlsx, Annual xlsx first)
  limit=None -> every linked file (xlsx data, Pink Sheet PDF, CMO forecast PDFs): about 1.5 MB
Raw xlsx/pdf are saved unparsed. Re-run monthly: each release replaces the hash in the URLs, so
file names are normalised (CMO-Historical-Data-Monthly.xlsx, ...) and overwritten on update.
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.worldbank.org/en/research/commodity-markets"
LINK = re.compile(r"https://thedocs\.worldbank\.org/en/doc/[0-9a-f]+-\d+/related/[A-Za-z0-9._%-]+\.(?:xlsx?|pdf)")
ORDER = ["CMO-Historical-Data-Monthly", "CMO-Historical-Data-Annual", "CMO-Pink-Sheet"]


def _rank(url):
    name = url.rsplit("/", 1)[1]
    for i, key in enumerate(ORDER):
        if name.startswith(key):
            return (i, name)
    return (len(ORDER), name)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    links = sorted(set(LINK.findall(html)), key=_rank)
    if not links:
        raise RuntimeError("no thedocs.worldbank.org links on %s (page layout changed?)" % PAGE)
    chosen = links if limit is None else links[:limit]
    files, nbytes = [], 0
    for url in chosen:
        dest = out_dir / url.rsplit("/", 1)[1]
        http.download(url, dest, resume=False)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d of %d linked files, %d bytes" % (len(chosen), len(links), nbytes)}

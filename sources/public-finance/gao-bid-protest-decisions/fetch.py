"""Fetch gao-bid-protest-decisions: GAO bid protest and appropriations-law decisions (B-numbers), 1989-2008 via GovInfo.

gao.gov answers automated clients with HTTP 403, so decisions after 2008 cannot be fetched politely. GovInfo's
GAOREPORTS collection is open and holds the Comptroller General decisions of 1989-2008 as packages named
GAOREPORTS-B-<number>[-<suffix>] next to the ordinary GAO reports (which are the gao-reports node):

  https://www.govinfo.gov/sitemap/GAOREPORTS_sitemap_index.xml            -> one sitemap per year
  https://www.govinfo.gov/sitemap/GAOREPORTS_{year}_sitemap.xml           -> .../app/details/{packageId}
  https://www.govinfo.gov/content/pkg/{packageId}/html/{packageId}.htm    decision text (plain text in <pre>)
  https://www.govinfo.gov/metadata/pkg/{packageId}/mods.xml               title, date, B-number

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest decisions (2008 first), html + mods each
  limit=None -> every GAOREPORTS-B-* package of every year (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/GAOREPORTS_sitemap_index.xml"
SITEMAP = "https://www.govinfo.gov/sitemap/GAOREPORTS_%s_sitemap.xml"
HTML = "https://www.govinfo.gov/content/pkg/%s/html/%s.htm"
MODS = "https://www.govinfo.gov/metadata/pkg/%s/mods.xml"


def _packages(limit):
    years = sorted(set(re.findall(r"GAOREPORTS_(\d{4})_sitemap\.xml", http.get_text(INDEX))), reverse=True)
    n = 0
    for y in years:
        body = http.get_text(SITEMAP % y)
        for pid in sorted(set(re.findall(r"/app/details/(GAOREPORTS-B-[A-Za-z0-9_.-]+)", body))):
            yield y, pid
            n += 1
            if limit is not None and n >= limit:
                return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes = [], 0, 0
    for year, pid in _packages(limit):
        html = out_dir / year / (pid + ".htm")
        mods = out_dir / year / (pid + ".mods.xml")
        try:
            if not html.exists():
                http.download(HTML % (pid, pid), html)
            if not mods.exists():
                http.download(MODS % pid, mods)
        except http.FetchError as e:
            if e.status == 404:  # package without an HTML rendition
                continue
            raise
        n += 1
        nbytes += html.stat().st_size
        if len(files) < 20:
            files.append(str(html))
    return {"files": files, "records": n, "notes": "%d decisions (%.1f MB text), GovInfo 1989-2008" % (n, nbytes / 1e6)}

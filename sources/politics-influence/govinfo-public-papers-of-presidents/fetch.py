"""Fetch govinfo-public-papers-of-presidents: Public Papers of the Presidents (PPP) and the Daily Compilation of Presidential Documents (DCPD).

GovInfo keyless sitemaps and content URLs:
  DCPD: https://www.govinfo.gov/sitemap/DCPD_sitemap_index.xml -> DCPD_<year>_sitemap.xml -> /app/details/DCPD-<yyyy><nnnnn>
        document html: https://www.govinfo.gov/content/pkg/<pkg>/html/<pkg>.htm  (each package is one presidential document:
        remarks, statements, executive orders, proclamations, letters; 2009 to present, about 1,200 a year)
  PPP:  https://www.govinfo.gov/sitemap/PPP_sitemap_index.xml -> PPP_<year>_sitemap.xml -> PPP-<year>-book<n>
        2009-2016 volumes as structured XML: https://www.govinfo.gov/bulkdata/PPP/<year>/<pkg>.xml
        1993-2008 volumes as text PDFs: https://www.govinfo.gov/content/pkg/<pkg>/pdf/<pkg>.pdf (3-5 MB each)
        Volumes before 1993 are scanned page images of 100-800 MB each and are not fetched here.

Output: dcpd/<year>/<pkg>.htm, ppp/<pkg>.xml or ppp/<pkg>.pdf
fetch(out_dir, limit=None)
  limit=N    -> the N newest DCPD documents plus the smallest XML volume and one PDF volume
  limit=None -> all DCPD documents and all PPP 1993-2016 volumes, resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

DCPD_INDEX = "https://www.govinfo.gov/sitemap/DCPD_sitemap_index.xml"
PPP_INDEX = "https://www.govinfo.gov/sitemap/PPP_sitemap_index.xml"


def _dcpd_newest_first():
    sitemaps = re.findall(r"<loc>(.*?)</loc>", http.get_text(DCPD_INDEX))
    for sm in sorted(sitemaps, reverse=True):
        year = re.search(r"DCPD_(\d{4})_", sm).group(1)
        pk = re.findall(r"/details/(DCPD-\d+)</loc>", http.get_text(sm))
        for p in sorted(set(pk), reverse=True):
            yield year, p


def _ppp_books():
    out = []
    for sm in re.findall(r"<loc>(.*?)</loc>", http.get_text(PPP_INDEX)):
        for p in re.findall(r"/details/(PPP-\d{4}-book\d+)</loc>", http.get_text(sm)):
            if int(p[4:8]) >= 1993:
                out.append(p)
    return sorted(set(out), reverse=True)


def _ppp_get(p, out_dir):
    year = int(p[4:8])
    if 2009 <= year <= 2016:
        url, dest = "https://www.govinfo.gov/bulkdata/PPP/%d/%s.xml" % (year, p), out_dir / "ppp" / (p + ".xml")
    else:
        url, dest = "https://www.govinfo.gov/content/pkg/%s/pdf/%s.pdf" % (p, p), out_dir / "ppp" / (p + ".pdf")
    if dest.exists():
        return str(dest)
    return http.download(url, dest)["path"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n = [], 0
    for year, pkg in _dcpd_newest_first():
        if limit is not None and n >= limit:
            break
        dest = out_dir / "dcpd" / year / (pkg + ".htm")
        n += 1
        if dest.exists():
            continue
        try:
            http.download("https://www.govinfo.gov/content/pkg/%s/html/%s.htm" % (pkg, pkg), dest)
            files.append(str(dest))
        except http.FetchError as e:
            if e.status not in (404, 403):
                raise
    books = _ppp_books()
    pick = books if limit is None else [b for b in books if b in ("PPP-2016-book2", "PPP-2005-book1")]
    for b in pick:
        try:
            files.append(_ppp_get(b, out_dir))
            n += 1
        except http.FetchError as e:
            if e.status not in (404, 403):
                raise
    return {"files": files[:20], "records": n, "notes": "%d DCPD documents and PPP volumes" % n}

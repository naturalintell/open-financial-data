"""Fetch fed-orders-bank-applications: Federal Reserve Board orders on banking applications, 1997-present.

The Board posts, by year, (a) orders under the Bank Holding Company Act (ordersbhc<YYYY>.htm: Section 3 and 4
acquisitions, mergers, conversions) and (b) orders under the Bank Merger Act, FDI Act, Federal Reserve Act, HOLA and
International Banking Act (ordersother<YYYY>.htm). Each entry links to a press-release page (older years: a
/boarddocs/press/ page) and, since ~2006, to the full order as a PDF with the legal analysis, competitive review,
financial/managerial factors, CRA record and commenter discussion.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N newest order pages (+ their PDFs) from the current and previous year
  limit=None -> every order page and PDF, all years and both series (resumable)
"""

import datetime
import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

BASE = "https://www.federalreserve.gov"
SERIES = ["ordersbhc", "ordersother"]


def _hrefs(html):
    return re.findall(r'href="([^"#]+)"', html)


def _order_links(html):
    out, seen = [], set()
    for h in _hrefs(html):
        if (
            re.search(r"/(newsevents/pressreleases/orders|newsevents/pressreleases/enf|boarddocs/press/|newsevents/press/|boarddocs/)", h)
            and h not in seen
        ):
            seen.add(h)
            out.append(h)
    return out


def _save(url, dest):
    if dest.exists():
        return True
    try:
        http.download(url, dest, retries=2)
        return True
    except http.FetchError as e:
        if e.status in (403, 404):
            return False
        raise


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "index").mkdir(parents=True, exist_ok=True)
    (out_dir / "orders").mkdir(exist_ok=True)
    this_year = datetime.date.today().year
    years = list(range(this_year, 1996, -1))
    files, n_pages, n_pdf = [], 0, 0
    for year in years:
        for series in SERIES:
            url = "%s/supervisionreg/%s%d.htm" % (BASE, series, year)
            try:
                html = http.get_text(url)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            ipath = out_dir / "index" / ("%s%d.htm" % (series, year))
            ipath.write_text(html, encoding="utf-8")
            files.append(str(ipath))
            for link in _order_links(html):
                full = urljoin(BASE, link)
                name = full.replace(BASE, "").strip("/").replace("/", "__")
                if not re.search(r"\.(htm|html|pdf)$", name):
                    name += "__index.htm"
                dest = out_dir / "orders" / name
                if not _save(full, dest):
                    continue
                files.append(str(dest))
                n_pages += 1
                if dest.suffix in (".htm", ".html"):
                    page = dest.read_text(encoding="utf-8", errors="replace")
                    for p in re.findall(r'href="([^"]+\.pdf)"', page):
                        if "/pressreleases/files/" in p or "/boarddocs/" in p or "/newsevents/press/orders/" in p:
                            pf = urljoin(full, p)
                            pdest = out_dir / "orders" / pf.replace(BASE, "").strip("/").replace("/", "__")
                            if _save(pf, pdest):
                                files.append(str(pdest))
                                n_pdf += 1
                if limit is not None and n_pages >= limit:
                    return {"files": files, "records": n_pages, "notes": "%d order pages, %d order PDFs (sample)" % (n_pages, n_pdf)}
    return {"files": files, "records": n_pages, "notes": "%d order pages, %d order PDFs" % (n_pages, n_pdf)}

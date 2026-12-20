"""Fetch sec-sro-rule-filing-releases: SEC releases and Exhibit 5 rule text for every SRO rule filing.

Needs OFD_CONTACT in .env (SEC fair-access policy: contact email in the User-Agent, sent to sec.gov only).

Route (checked live): the SEC publishes one HTML table per SRO, 10 releases per page, paged with ?page=N:
  /rules-regulations/self-regulatory-organization-rulemaking/national-securities-exchanges/all-years   (all exchanges, ~2,730 pages)
  /rules-regulations/self-regulatory-organization-rulemaking/<slug>                                    (finra, nasd, msrb, dtc, nscc, ficc, occ, icc, ...)
Each row links the release PDF  /files/rules/sro/<org>/<year>/34-NNNNN.pdf  (notice of filing, order of approval, extension)
and, from about 2010, the proposed rule text  /files/rules/sro/<org>/<year>/34-NNNNN-ex5.pdf  (Exhibit 5, redlined rule text).
The slug list is discovered from the index page, so new SROs are picked up.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: pages spread evenly across the whole listing of the first SROs, 2 releases per page, up to N PDFs
  limit=None -> every page of every SRO, every release PDF and Exhibit 5 (resumable: existing files are skipped)
Raw output: listing pages as .html, PDFs as .pdf. Text extraction (pdftotext) is the later stage.
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.sec.gov"
ROOT = BASE + "/rules-regulations/self-regulatory-organization-rulemaking"
EXCHANGES = "national-securities-exchanges/all-years"
SKIP = {"national-securities-exchanges"}
ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
PDF = re.compile(r'href="(/files/rules/sro/[^"]+?\.pdf)"')


def _slugs():
    html = http.get_text(ROOT)
    found = re.findall(r'href="/rules-regulations/self-regulatory-organization-rulemaking/([a-z0-9\-]+)(?:\?[^"]*)?"', html)
    slugs = [EXCHANGES]
    for s in found:
        if s not in SKIP and s not in slugs:
            slugs.append(s)
    return slugs


def _listing(slug, page):
    url = "%s/%s?page=%d" % (ROOT, slug, page)
    return http.get_text(url, max_bytes=2_000_000)


def _last_page(html):
    pages = [int(x) for x in re.findall(r"[?&;]page=(\d+)", html)]
    return max(pages) if pages else 0


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    slugs = _slugs()
    for slug in slugs:
        name = slug.split("/")[0]
        first = _listing(slug, 0)
        last = _last_page(first)
        if limit is None:
            pages = range(0, last + 1)
            per_page = 10
        else:
            step = max(1, (last + 1) // max(1, limit // 2))
            pages = range(0, last + 1, step)
            per_page = 2
        for p in pages:
            html = first if p == 0 else _listing(slug, p)
            lp = out_dir / name / ("list_%04d.html" % p)
            lp.parent.mkdir(parents=True, exist_ok=True)
            if not lp.exists():
                lp.write_text(html, encoding="utf-8")
            rows = [r for r in ROW.findall(html) if "/files/rules/sro/" in r][:per_page]
            for r in rows:
                for path in dict.fromkeys(PDF.findall(r)):
                    dest = out_dir / name / path.split("/files/rules/sro/")[1].replace("/", "__")
                    if not dest.exists():
                        try:
                            http.download(BASE + path, dest)
                        except http.FetchError as e:
                            if e.status == 404:
                                continue
                            raise
                    n += 1
                    if len(files) < 30:
                        files.append(str(dest))
                    if limit is not None and n >= limit:
                        return {"files": files, "records": n, "notes": "sample of %d SRO release PDFs spread over the listing" % n}
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d SRO release and Exhibit 5 PDFs from %d SRO listings" % (n, len(slugs))}

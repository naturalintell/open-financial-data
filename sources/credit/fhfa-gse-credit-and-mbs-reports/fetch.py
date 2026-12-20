"""Fetch fhfa-gse-credit-and-mbs-reports: FHFA periodic reports on GSE credit risk, MBS prepayments, loss mitigation and pricing.

Report series, one page each on fhfa.gov, each listing PDFs (links under /document/): Credit Risk Transfer Progress
Report, Prepayment Monitoring Report, Foreclosure Prevention, Refinance and Forbearance (FPM) Report,
Single-Family Guarantee Fees, Enterprise Non-Performing Loan Sales Report, Conservatorship Scorecards, Annual Housing
Report, and the Dodd-Frank stress-test scenarios. robots.txt blocks /document only for named SEO bots, not for generic agents.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N PDFs of each series page (so every series is exercised)
  limit=None -> every PDF linked from every series page, following ?page=N pagination (resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.fhfa.gov"
SERIES = {
    "crt-progress": "credit-risk-transfer-progress-report",
    "prepayment-monitoring": "prepayment-monitoring-report",
    "foreclosure-prevention-refi": "foreclosure-prevention-refinance-and-fpm",
    "guarantee-fees": "single-family-guarantee-fees",
    "npl-sales": "enterprise-non-performing-loan-sales-report",
    "scorecard": "conservatorships-performance-goals-scorecard",
    "annual-housing-report": "annual-housing-report",
    "stress-tests": "stress-tests-report",
}
LINK = re.compile(r'href="(/(?:document/[^"#?]+|AboutUs/Reports/ReportDocuments/[^"#?]+\.pdf))"')


def _series_links(page, limit=None):
    """Document links of one series page; large series (prepayment, FPM) paginate with ?page=N at 25 per page."""
    seen, pg = set(), 0
    while True:
        url = "%s/reports/%s%s" % (BASE, page, "?page=%d" % pg if pg else "")
        new = set(LINK.findall(http.get_text(url))) - seen
        if not new:
            break
        seen |= new
        if limit and len(seen) >= limit:
            break  # sample mode: the first page is enough
        pg += 1
        if pg > 50:
            break
    return sorted(seen)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for key, page in SERIES.items():
        links = _series_links(page, limit)
        if not links:
            raise http.FetchError("no document links on series page " + page)
        if limit:
            links = links[:limit]
        for href in links:
            name = href.rstrip("/").rsplit("/", 1)[-1]
            if not name.lower().endswith(".pdf"):
                name += ".pdf"
            dest = out_dir / key / name
            if not (dest.exists() and dest.stat().st_size > 1000):
                try:
                    http.download(BASE + href, dest, timeout=300)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
                with open(dest, "rb") as fh:
                    if fh.read(4) != b"%PDF":  # a linked web page, not a report
                        dest.unlink()
                        continue
            files.append(str(dest))
            total += dest.stat().st_size
    return {
        "files": files[:50],
        "records": len(files),
        "notes": "%d PDFs, %.1f MB across %d series" % (len(files), total / 1e6, len(SERIES)),
    }

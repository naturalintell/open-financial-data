"""Fetch calpers-investment-reports: CalPERS annual investment reports, ACFRs and private-equity fund performance.

  1. https://www.calpers.ca.gov/a/investments/about-investment-office/investment-organization/pep-fund-performance-print
     HTML table of every private equity fund (vintage, committed, cash in/out, net IRR, multiple), saved raw
     plus a parsed CSV.
  2. https://www.calpers.ca.gov/investments/about-investment-office/investment-financial-reports
     index page: every linked /documents/<slug>/download PDF (annual investment reports with the full
     security-by-security PERF holdings, ACFRs, financial statements, program reviews, divestment reports).
  3. Older reports not on the index, fetched by slug: annual-investment-report-fy-2022 and acfr-2021/2022.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the PE fund table plus the first N PDFs; PDFs over 4 MB are cut at 1 MB
  limit=None -> the table plus every PDF in full (resumable: existing files skipped)
PDFs are saved raw (text extraction is a later stage).
"""

import csv
import html
import re
from pathlib import Path

from ofd import http

BASE = "https://www.calpers.ca.gov"
PE_PAGE = BASE + "/a/investments/about-investment-office/investment-organization/pep-fund-performance-print"
INDEX = BASE + "/investments/about-investment-office/investment-financial-reports"
EXTRA = ["annual-investment-report-fy-2022", "acfr-2022", "acfr-2021"]
DOC = re.compile(r'href="(?:https://www\.calpers\.ca\.gov)?(/documents/([a-z0-9\-]+)/download)[^"]*"')
ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _pe_table(page):
    rows = []
    for tr in ROW.findall(page):
        cells = [_clean(c) for c in CELL.findall(tr)]
        if len(cells) >= 8:
            rows.append(cells[:8])
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    page = http.get_text(PE_PAGE)
    (out_dir / "pe_fund_performance.html").write_text(page, encoding="utf-8")
    rows = _pe_table(page)
    with open(out_dir / "pe_fund_performance.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "fund",
                "vintage_year",
                "capital_committed",
                "cash_in",
                "cash_out",
                "cash_out_and_remaining_value",
                "net_irr",
                "investment_multiple",
            ]
        )
        w.writerows(rows)
    files += [str(out_dir / "pe_fund_performance.csv"), str(out_dir / "pe_fund_performance.html")]

    slugs = []
    for _, slug in DOC.findall(http.get_text(INDEX)):
        if slug not in slugs:
            slugs.append(slug)
    for s in EXTRA:
        if s not in slugs:
            slugs.append(s)
    n = 0
    for slug in slugs:
        if limit is not None and n >= limit:
            break
        dest = out_dir / "pdf" / (slug + ".pdf")
        url = BASE + "/documents/%s/download" % slug
        if not dest.exists():
            try:
                size = http.content_length(url) or 0
                cap = 1 << 20 if (limit is not None and size > 4 << 20) else None
                http.download(url, dest, max_bytes=cap, timeout=300)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": len(rows) + n, "notes": "%d PE funds, %d PDFs of %d listed" % (len(rows), n, len(slugs))}

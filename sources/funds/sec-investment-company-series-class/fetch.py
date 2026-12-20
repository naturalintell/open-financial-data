"""Fetch sec-investment-company-series-class: SEC Investment Company Series and Class Information.

One row per fund series and share class registered with the SEC: registrant CIK, series ID (S0000...),
class ID (C0000...), class name and ticker symbol, since 2010. Yearly CSV files, plus the
company_tickers_mf.json mutual-fund ticker map (class ID / series ID / CIK / ticker).

Links are scraped from https://www.sec.gov/open/datasets-investment_company (directory names and
file names vary by year, so they are never guessed); a hard-coded list of the known paths is the fallback.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the newest yearly CSV and first N entries' worth of bytes
                of company_tickers_mf.json
  limit=None -> every yearly CSV and company_tickers_mf.json (resumable)
"""

import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

PAGE = "https://www.sec.gov/open/datasets-investment_company"
MF_JSON = "https://www.sec.gov/files/company_tickers_mf.json"
BASE = "https://www.sec.gov/files/investment/data/other/"
FALLBACK = [
    BASE + "investment-company-series-class-information/investment-company-series-class-2026.csv",
    BASE + "investment-company-series-class-information/investment-company-series-class-2025.csv",
    BASE + "investment-company-series-and-class-information/investment-company-series-class-2024.csv",
    BASE + "investment-company-series-class-information/investment_company_series_class_2023.csv",
] + [
    BASE + "investment-company-series-and-class-information/investment_company_series_class_%d.csv" % y
    for y in range(2022, 2010, -1)
    if y != 2016
]
HREF = re.compile(r'href=["\']([^"\']+\.csv)["\']', re.I)


def _csv_urls():
    try:
        html = http.get_text(PAGE)
        urls = [urljoin(PAGE, h) for h in HREF.findall(html) if "series" in h.lower()]
    except http.FetchError:
        urls = []
    return urls or FALLBACK


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for url in _csv_urls():
        dest = out_dir / url.rsplit("/", 1)[-1]
        try:
            if limit is not None:
                text = http.get(url, max_bytes=max(20000, 300 * limit)).content.decode("utf-8", "replace")
                lines = text.splitlines()[: limit + 1]
                dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
                rows += len(lines)
            elif not dest.exists():
                http.download(url, dest)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        files.append(str(dest))
        if limit is not None:
            break
    mf = out_dir / "company_tickers_mf.json"
    if limit is not None:
        mf.write_bytes(http.get(MF_JSON, max_bytes=max(20000, 200 * limit)).content)
    elif not mf.exists():
        http.download(MF_JSON, mf)
    files.append(str(mf))
    return {"files": files[:20], "records": rows, "notes": "%d CSV file(s) plus company_tickers_mf.json" % (len(files) - 1)}

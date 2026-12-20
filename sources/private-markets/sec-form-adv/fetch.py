"""Fetch sec-form-adv: SEC monthly Form ADV Part 1 data (registered investment advisers and exempt reporting advisers).

SEC publishes one zip per month per population (ia<MMDDYY>.zip for RIAs, ia<MMDDYY>-exempt.zip for ERAs),
June 2006 onward, listed on one index page. Each zip holds the spreadsheet of Part 1A / Schedule D answers
(AUM, clients, private funds, owners, disciplinary flags). File names and folders are irregular, so the
fetcher reads the real links from the index page instead of building them.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest data files (zip/xlsx) on the index page
  limit=None -> every zip/xlsx on the page, saved as-is (resumable: existing files are skipped)

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent).
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar

INDEX = "https://www.sec.gov/data-research/sec-markets-data/information-about-registered-investment-advisers-exempt-reporting-advisers"
PATTERN = r"/ia[^/]*\.(zip|xlsx)$"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = edgar.page_links(INDEX, PATTERN)
    if limit is not None:
        urls = urls[:limit]
    files = []
    for u in urls:
        try:
            files.append(str(edgar.save_download(u, out_dir)))
        except http.FetchError as e:
            if e.status not in (403, 404):  # a few listed months are placeholders / missing
                raise
    return {"files": files, "records": len(files), "notes": "%d of %d links on the index page" % (len(files), len(urls))}

"""Fetch sec-ncen-data-sets: Form N-CEN data sets: annual census reports of registered funds (service providers, fees, ETF details).

Source page: https://www.sec.gov/data-research/sec-markets-data/form-n-cen-data-sets  (zip links are scraped from this page, newest first;
if the page cannot be parsed a generated list of candidate names is tried instead.)
File pattern: YYYYqN_ncen.zip (2018q3 onward; 2024q1-2025q2 carry a _0 suffix)
Each zip holds tab-separated tables; see the SEC readme linked from the page for table definitions.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest available zip only, first N rows of every table, read through
                HTTP Range requests (the zip is not downloaded)
  limit=None -> every zip listed on the page, saved as-is (resumable: existing files are skipped)
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-n-cen-data-sets"
SUFFIX = "_ncen"
CANDIDATES = "https://www.sec.gov/files/dera/data/form-n-cen-data-sets/%dq%d_ncen.zip"  # tried when the page lists no zips
CANDIDATES_START = (2018, 3)


def fetch(out_dir, limit=None):
    return edgar.fetch_zip_pages(out_dir, limit, PAGE, SUFFIX, CANDIDATES, CANDIDATES_START)

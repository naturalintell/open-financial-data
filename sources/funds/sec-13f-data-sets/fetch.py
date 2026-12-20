"""Fetch sec-13f-data-sets: Form 13F data sets: quarterly holdings of every institutional investment manager over $100M.

Source page: https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets  (zip links are scraped from this page, newest first;
if the page cannot be parsed a generated list of candidate names is tried instead.)
File pattern: YYYYqN_form13f.zip through 2023q4, then DDmmmYYYY-DDmmmYYYY_form13f.zip (multi-month windows from 2024)
Each zip holds tab-separated tables; see the SEC readme linked from the page for table definitions.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest available zip only, first N rows of every table, read through
                HTTP Range requests (the zip is not downloaded)
  limit=None -> every zip listed on the page, saved as-is (resumable: existing files are skipped)
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
SUFFIX = "_form13f.zip"
CANDIDATES = "https://www.sec.gov/files/structureddata/data/form-13f-data-sets/%dq%d_form13f.zip"  # tried when the page lists no zips
CANDIDATES_START = (2013, 2)


def fetch(out_dir, limit=None):
    return edgar.fetch_zip_pages(out_dir, limit, PAGE, SUFFIX, CANDIDATES, CANDIDATES_START)

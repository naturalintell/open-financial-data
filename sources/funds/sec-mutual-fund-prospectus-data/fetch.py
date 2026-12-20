"""Fetch sec-mutual-fund-prospectus-data: Mutual Fund Prospectus Risk/Return Summary data sets: fees, expenses, returns and risk text extracted from fund XBRL.

Source page: https://www.sec.gov/data-research/sec-markets-data/mutual-fund-prospectus-riskreturn-summary-data-sets  (zip links are scraped from this page, newest first;
if the page cannot be parsed a generated list of candidate names is tried instead.)
File pattern: YYYY_rr1.zip (2011-2024), YYYYqN_rr1.zip (2025+), YYYY-MM_rr1.zip (latest months)
Each zip holds tab-separated tables; see the SEC readme linked from the page for table definitions.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest available zip only, first N rows of every table, read through
                HTTP Range requests (the zip is not downloaded)
  limit=None -> every zip listed on the page, saved as-is (resumable: existing files are skipped)
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/mutual-fund-prospectus-riskreturn-summary-data-sets"
SUFFIX = "_rr1.zip"
CANDIDATES = "https://www.sec.gov/files/dera/data/mutual-fund-prospectus-risk/return-summary-data-sets/%dq%d_rr1.zip"  # tried when the page lists no zips
CANDIDATES_START = (2011, 1)


def fetch(out_dir, limit=None):
    return edgar.fetch_zip_pages(out_dir, limit, PAGE, SUFFIX, CANDIDATES, CANDIDATES_START)

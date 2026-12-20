"""Fetch sec-nport-data-sets: Form N-PORT data sets: monthly portfolio holdings of registered funds (public quarter-end reports).

Source page: https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets  (zip links are scraped from this page, newest first;
if the page cannot be parsed a generated list of candidate names is tried instead.)
File pattern: YYYYqN_nport.zip (2019q4 onward)
Each zip holds tab-separated tables; see the SEC readme linked from the page for table definitions.

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email in the User-Agent.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest available zip only, first N rows of every table, read through
                HTTP Range requests (the zip is not downloaded)
  limit=None -> every zip listed on the page, saved as-is (resumable: existing files are skipped)
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets"
SUFFIX = "_nport.zip"
CANDIDATES = "https://www.sec.gov/files/dera/data/form-n-port-data-sets/%dq%d_nport.zip"  # tried when the page lists no zips
CANDIDATES_START = (2019, 4)


def fetch(out_dir, limit=None):
    return edgar.fetch_zip_pages(out_dir, limit, PAGE, SUFFIX, CANDIDATES, CANDIDATES_START)

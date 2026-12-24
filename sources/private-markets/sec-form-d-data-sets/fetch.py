"""Fetch sec-form-d-data-sets: SEC's quarterly structured extracts of every Form D / D-A notice.

Source page: https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets  (zip links are read from this page,
newest first: the file names and folders changed over the years, so they cannot be generated from the quarter.)

Each quarter is one zip of tab-separated tables (FORMDSUBMISSION, ISSUERS, OFFERING,
RECIPIENTS, RELATEDPERSONS, SIGNATURES). 2008 Q1 to present.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest available quarter only, first N rows of each table,
                read through HTTP Range requests (the zip is not downloaded)
  limit=None -> every quarterly zip, saved as-is (resumable)

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email.
"""

from ofd.kit import edgar

PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets"
IN_LINK = "/form-d-data-sets/"
CANDIDATES = "https://www.sec.gov/files/structureddata/data/form-d-data-sets/%dq%d_d.zip"  # tried when the page lists no zips
CANDIDATES_START = (2008, 1)


def fetch(out_dir, limit=None):
    return edgar.fetch_zip_pages(out_dir, limit, PAGE, IN_LINK, CANDIDATES, CANDIDATES_START)

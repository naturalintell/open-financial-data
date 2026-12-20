"""Fetch hawaii-campaign-finance: Hawaii Campaign Spending Commission: contributions and expenditures.

Socrata SODA API, one resource per dataset: hicscdata.hawaii.gov/jexd-xbcg, hicscdata.hawaii.gov/3maa-4fgr.
Rows are requested as CSV (header once per page, no repeated JSON keys) and paged with $limit/$offset ordered by :id so paging is stable.
  limit=N    -> sample mode: first N rows of each dataset (same requests as the full run, one page)
  limit=None -> every row, written as CSV, one file per page of 25000 rows; pages that already exist are skipped (resumable)
"""

from ofd.kit import socrata

DATASETS = {
    "contributions": ("hicscdata.hawaii.gov", "jexd-xbcg"),
    "expenditures": ("hicscdata.hawaii.gov", "3maa-4fgr"),
}  # name -> (host, resource id)
PAGE = 25000


def fetch(out_dir, limit=None):
    return socrata.fetch_csv_pages(out_dir, DATASETS, limit, page=PAGE, count_timeout=180, page_timeout=240)

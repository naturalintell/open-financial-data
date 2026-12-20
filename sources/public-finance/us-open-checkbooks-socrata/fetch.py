"""Fetch us-open-checkbooks-socrata: US city and state open checkbooks: Los Angeles, Delaware, Austin, Kansas City vendor payments.

Socrata SODA API, one resource per dataset: controllerdata.lacity.org/pggv-e4fn, data.delaware.gov/7bip-nb4g, datahub.austintexas.gov/8c6z-qnmj, data.kcmo.org/4mdg-usvj.
Rows are requested as CSV (header once per page, no repeated JSON keys) and paged with $limit/$offset ordered by :id so paging is stable.
  limit=N    -> sample mode: first N rows of each dataset (same requests as the full run, one page)
  limit=None -> every row, written as CSV, one file per page of 25000 rows; pages that already exist are skipped (resumable)
"""

from ofd.kit import socrata

DATASETS = {
    "los-angeles": ("controllerdata.lacity.org", "pggv-e4fn"),
    "delaware": ("data.delaware.gov", "7bip-nb4g"),
    "austin": ("datahub.austintexas.gov", "8c6z-qnmj"),
    "kansas-city": ("data.kcmo.org", "4mdg-usvj"),
}  # name -> (host, resource id)
PAGE = 25000


def fetch(out_dir, limit=None):
    return socrata.fetch_csv_pages(out_dir, DATASETS, limit, page=PAGE, count_timeout=180, page_timeout=240)

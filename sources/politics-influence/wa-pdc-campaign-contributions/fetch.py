"""Fetch wa-pdc-campaign-contributions: Washington PDC campaign finance: contributions, expenditures and lobbyist compensation.

Socrata SODA API, one resource per dataset: data.wa.gov/kv7h-kjye, data.wa.gov/tijg-9zyp.
Rows are requested as CSV (header once per page, no repeated JSON keys) and paged with $limit/$offset ordered by :id so paging is stable.
  limit=N    -> sample mode: first N rows of each dataset (same requests as the full run, one page)
  limit=None -> every row, written as CSV, one file per page of 50000 rows; pages that already exist are skipped (resumable)
"""

from ofd.kit import socrata

DATASETS = {"contributions": ("data.wa.gov", "kv7h-kjye"), "expenditures": ("data.wa.gov", "tijg-9zyp")}  # name -> (host, resource id)
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_csv_pages(out_dir, DATASETS, limit, page=PAGE, count_timeout=180, page_timeout=240)

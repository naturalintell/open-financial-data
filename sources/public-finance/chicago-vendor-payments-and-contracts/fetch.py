"""Fetch chicago-vendor-payments-and-contracts: Chicago vendor payments and city contracts.

Socrata SODA API on data.cityofchicago.org, dataset(s) s4vu-giwb, rsxa-ify5. Rows are requested as CSV (header once per page, no repeated JSON keys) and paged with $limit/$offset ordered by :id so paging is stable.
  limit=N    -> sample mode: first N rows of each dataset (same requests as the full run, one page)
  limit=None -> every row, written as one CSV file per page of 50000 rows; pages that already exist are skipped (resumable)
"""

from ofd.kit import socrata

HOST = "data.cityofchicago.org"
DATASETS = {"payments": "s4vu-giwb", "contracts": "rsxa-ify5"}
PAGE = 50000


def fetch(out_dir, limit=None):
    datasets = {name: (HOST, rid) for name, rid in DATASETS.items()}
    return socrata.fetch_csv_pages(out_dir, datasets, limit, page=PAGE, count_timeout=60, page_timeout=180)

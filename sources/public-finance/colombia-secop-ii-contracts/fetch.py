"""Fetch colombia-secop-ii-contracts: Colombia SECOP II electronic contracts (Colombia Compra Eficiente).

Socrata SODA API on www.datos.gov.co, dataset(s) jbjy-vk9h. Rows are requested as CSV (header once per page, no repeated JSON keys) and paged with $limit/$offset ordered by :id so paging is stable.
  limit=N    -> sample mode: first N rows of each dataset (same requests as the full run, one page)
  limit=None -> every row, written as one CSV file per page of 20000 rows; pages that already exist are skipped (resumable)
"""

from ofd.kit import socrata

HOST = "www.datos.gov.co"
DATASETS = {"contracts": "jbjy-vk9h"}
PAGE = 20000


def fetch(out_dir, limit=None):
    datasets = {name: (HOST, rid) for name, rid in DATASETS.items()}
    return socrata.fetch_csv_pages(out_dir, datasets, limit, page=PAGE, count_timeout=60, page_timeout=180)

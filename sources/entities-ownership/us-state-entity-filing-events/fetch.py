"""Fetch us-state-entity-filing-events: state entity formation and filing events (NY daily filings, CO transaction history, OR new businesses)

Socrata SODA API, no key needed at this volume. Datasets:
  ny-daily-entity-filings: https://data.ny.gov/resource/k4vb-judh
  co-entity-transaction-history: https://data.colorado.gov/resource/casm-dbbj
  or-new-businesses-last-month: https://data.oregon.gov/resource/esjy-u4fc

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows (ordered by :id) of every dataset
  limit=None -> every row of every dataset, paged 50000 rows at a time into page files, resumable per page
"""

from ofd.kit import socrata

DATASETS = [
    ("ny-daily-entity-filings", "data.ny.gov", "k4vb-judh"),
    ("co-entity-transaction-history", "data.colorado.gov", "casm-dbbj"),
    ("or-new-businesses-last-month", "data.oregon.gov", "esjy-u4fc"),
]
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_csv_chunks(out_dir, DATASETS, limit, page=PAGE)

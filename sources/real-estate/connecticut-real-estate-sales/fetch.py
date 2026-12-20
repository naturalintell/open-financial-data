"""Fetch connecticut-real-estate-sales: Connecticut Real Estate Sales (OPM), via the Socrata SODA API.

Datasets (host, resource id): ct_real_estate_sales=data.ct.gov/5mzw-sjtu
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page (resumable: finished page
files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

DATASETS = {"ct_real_estate_sales": ["data.ct.gov", "5mzw-sjtu"]}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_offset(out_dir, DATASETS, limit, page=PAGE, timeout=240)

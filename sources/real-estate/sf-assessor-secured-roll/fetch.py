"""Fetch sf-assessor-secured-roll: San Francisco Assessor historical secured property tax rolls, via the Socrata SODA API.

Datasets (host, resource id): sf_secured_roll=data.sf.gov/wv5m-vpq2
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page (resumable: finished page
files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

DATASETS = {"sf_secured_roll": ["data.sf.gov", "wv5m-vpq2"]}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_offset(out_dir, DATASETS, limit, page=PAGE, timeout=240)

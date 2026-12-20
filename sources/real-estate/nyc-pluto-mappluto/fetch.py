"""Fetch nyc-pluto-mappluto: NYC PLUTO tax lot land-use file (attributes, no geometry) via the Socrata SODA API on data.cityofnewyork.us.

Datasets (data.cityofnewyork.us resource ids): pluto=64uk-42ks.
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page
(resumable: finished page files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

HOST = "data.cityofnewyork.us"
DATASETS = {"pluto": "64uk-42ks"}
PAGE = 50000


def fetch(out_dir, limit=None):
    datasets = {name: (HOST, ds) for name, ds in DATASETS.items()}
    return socrata.fetch_jsonl_offset(out_dir, datasets, limit, page=PAGE, timeout=180)

"""Fetch wa-cpa-licensees: Washington State Board of Accountancy: licensed CPAs (individuals) and registered CPA firms.

Socrata SODA open-data API on data.wa.gov (keyless; unauthenticated requests are throttled but work).
Each dataset is read as JSON rows with $limit/$offset paging ordered by :id, so a run can be repeated safely.
Datasets:
  cpas -> https://data.wa.gov/resource/6du3-3h9e.json
  cpa_firms -> https://data.wa.gov/resource/pzcu-jpab.json

fetch(out_dir, limit=None)
  limit=N    -> first N rows of every dataset
  limit=None -> every row of every dataset (page size 50000); a finished dataset file with a .done marker is skipped on re-run
"""

from ofd.kit import socrata

HOST = "data.wa.gov"
DATASETS = {"cpas": "6du3-3h9e", "cpa_firms": "pzcu-jpab"}
PAGE = 50000


def fetch(out_dir, limit=None):
    datasets = {name: (HOST, rid) for name, rid in DATASETS.items()}
    return socrata.fetch_jsonl_files(out_dir, datasets, limit, page=PAGE, timeout=180)

"""Fetch nyc-dob-violations-complaints: NYC DOB violations, ECB violations and DOB complaints, via the Socrata SODA API.

Datasets (host, resource id): dob_violations=data.cityofnewyork.us/3h2n-5cm9, dob_ecb_violations=data.cityofnewyork.us/6bgk-3dad, dob_complaints_received=data.cityofnewyork.us/eabe-havv
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page (resumable: finished page
files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

DATASETS = {
    "dob_violations": ["data.cityofnewyork.us", "3h2n-5cm9"],
    "dob_ecb_violations": ["data.cityofnewyork.us", "6bgk-3dad"],
    "dob_complaints_received": ["data.cityofnewyork.us", "eabe-havv"],
}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_offset(out_dir, DATASETS, limit, page=PAGE, timeout=240)

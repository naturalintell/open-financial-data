"""Fetch nyc-hpd-housing-maintenance: NYC HPD violations, complaints, housing litigation and building registrations, via the Socrata SODA API.

Datasets (host, resource id): hpd_violations=data.cityofnewyork.us/wvxf-dwi5, hpd_complaints_and_problems=data.cityofnewyork.us/ygpa-z7cr, hpd_litigations=data.cityofnewyork.us/59kj-x8nc, hpd_registrations=data.cityofnewyork.us/tesw-yqqr
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page (resumable: finished page
files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

DATASETS = {
    "hpd_violations": ["data.cityofnewyork.us", "wvxf-dwi5"],
    "hpd_complaints_and_problems": ["data.cityofnewyork.us", "ygpa-z7cr"],
    "hpd_litigations": ["data.cityofnewyork.us", "59kj-x8nc"],
    "hpd_registrations": ["data.cityofnewyork.us", "tesw-yqqr"],
}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_offset(out_dir, DATASETS, limit, page=PAGE, timeout=240)

"""Fetch nyc-dob-permits: NYC Department of Buildings job filings, permits and certificates of occupancy via the Socrata SODA API on data.cityofnewyork.us.

Datasets (data.cityofnewyork.us resource ids): dob_job_application_filings=ic3t-wcy2, dob_permit_issuance=ipu4-2q9a, dob_now_build_job_filings=w9ak-ipjd, dob_now_approved_permits=rbx6-tga4, dob_now_certificate_of_occupancy=pkdm-hqz6.
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page
(resumable: finished page files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

HOST = "data.cityofnewyork.us"
DATASETS = {
    "dob_job_application_filings": "ic3t-wcy2",
    "dob_permit_issuance": "ipu4-2q9a",
    "dob_now_build_job_filings": "w9ak-ipjd",
    "dob_now_approved_permits": "rbx6-tga4",
    "dob_now_certificate_of_occupancy": "pkdm-hqz6",
}
PAGE = 50000


def fetch(out_dir, limit=None):
    datasets = {name: (HOST, ds) for name, ds in DATASETS.items()}
    return socrata.fetch_jsonl_offset(out_dir, datasets, limit, page=PAGE, timeout=180)

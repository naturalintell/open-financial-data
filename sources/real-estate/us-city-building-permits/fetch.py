"""Fetch us-city-building-permits: building permit registers of Chicago, Seattle, Los Angeles and San Francisco, via the Socrata SODA API.

Datasets (host, resource id): chicago_building_permits=data.cityofchicago.org/ydr8-5enu, seattle_building_permits=data.seattle.gov/76t5-zqzr, la_building_permits=data.lacity.org/pi9x-tg5x, sf_building_permits=data.sf.gov/i98e-djp9
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page (resumable: finished page
files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

DATASETS = {
    "chicago_building_permits": ["data.cityofchicago.org", "ydr8-5enu"],
    "seattle_building_permits": ["data.seattle.gov", "76t5-zqzr"],
    "la_building_permits": ["data.lacity.org", "pi9x-tg5x"],
    "sf_building_permits": ["data.sf.gov", "i98e-djp9"],
}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_offset(out_dir, DATASETS, limit, page=PAGE, timeout=240)

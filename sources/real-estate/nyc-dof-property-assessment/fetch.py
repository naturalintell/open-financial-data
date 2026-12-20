"""Fetch nyc-dof-property-assessment: NYC Department of Finance property valuation and assessment, and sales via the Socrata SODA API on data.cityofnewyork.us.

Datasets (data.cityofnewyork.us resource ids): valuation_assessment_tax_classes_1_2_3_4=8y4t-faws, rolling_calendar_sales=usep-8jbt.
Paging: tables of more than ~1M rows use keyset paging (`<key> > last ORDER BY <key>`, 50,000 rows per request, pages cut at
key-group boundaries) because Socrata offset paging times out beyond a few million rows; small tables use $order=:id with
$limit/$offset. One JSONL file per page, resumable (finished pages and <table>.done markers are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

HOST = "data.cityofnewyork.us"
DATASETS = {  # name: (resource id, keyset column or None for small tables)
    "valuation_assessment_tax_classes_1_2_3_4": ("8y4t-faws", "parid"),
    "rolling_calendar_sales": ("usep-8jbt", None),
}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_mixed(out_dir, HOST, DATASETS, limit, page=PAGE)

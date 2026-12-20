"""Fetch nyc-dof-exemptions-tax-liens-housing-production: NYC DOF property exemption detail, DOF tax lien sale lists and HPD affordable housing production by building, via the Socrata SODA API.

Datasets (host, resource id): dof_property_exemption_detail=data.cityofnewyork.us/muvi-b6kx, dof_tax_lien_sale_lists=data.cityofnewyork.us/9rz4-mjek, hpd_affordable_housing_production=data.cityofnewyork.us/hg8x-zxpr
Paging uses $order=:id with $limit/$offset, 50,000 rows per request, one JSONL file per page (resumable: finished page
files are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

DATASETS = {
    "dof_property_exemption_detail": ["data.cityofnewyork.us", "muvi-b6kx"],
    "dof_tax_lien_sale_lists": ["data.cityofnewyork.us", "9rz4-mjek"],
    "hpd_affordable_housing_production": ["data.cityofnewyork.us", "hg8x-zxpr"],
}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_offset(out_dir, DATASETS, limit, page=PAGE, timeout=240)

"""Fetch nyc-acris: NYC Dept of Finance ACRIS real property records via the NYC Open Data (Socrata) SODA API.

Datasets (all on data.cityofnewyork.us): Real Property Master (documents: type, dates, amount, CRFN),
Legals (borough/block/lot each document touches), Parties (grantor/grantee names and addresses),
Remarks, References, plus the code tables that decode document types and party types.

Paging: tables of more than ~1M rows use keyset paging (`<key> > last ORDER BY <key>`, 50,000 rows per request, pages cut at
key-group boundaries) because Socrata offset paging times out beyond a few million rows; small tables use $order=:id with
$limit/$offset. One JSONL file per page, resumable (finished pages and <table>.done markers are skipped). Set the optional env var SOCRATA_APP_TOKEN to lift
throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

HOST = "data.cityofnewyork.us"
DATASETS = {  # name: (resource id, keyset column or None for small tables)
    "real_property_master": ("bnx9-e6tj", "document_id"),
    "real_property_legals": ("8h5j-fqxa", "document_id"),
    "real_property_parties": ("636b-3b5g", "document_id"),
    "real_property_remarks": ("9p4w-7npp", "document_id"),
    "real_property_references": ("pwkr-dpni", "document_id"),
    "document_control_codes": ("7isb-wh4c", None),
    "property_types_codes": ("94g4-w6xz", None),
    "state_codes": ("5c9e-33xj", None),
    "country_codes": ("j2iz-mwzu", None),
    "ucc_collateral_codes": ("q9kp-jvxv", None),
}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_mixed(out_dir, HOST, DATASETS, limit, page=PAGE)

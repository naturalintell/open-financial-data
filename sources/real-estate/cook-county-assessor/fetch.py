"""Fetch cook-county-assessor: Cook County Assessor open data (parcel sales, assessed values, characteristics) via the Socrata SODA API on datacatalog.cookcountyil.gov.

Datasets (datacatalog.cookcountyil.gov resource ids): parcel_sales=wvhk-k5uv, assessed_values=uzyt-m557, parcel_universe_current=pabr-t5kh, parcel_universe_historical=nj4t-kc8j, residential_characteristics=x54s-btds, condo_characteristics=3r7i-mrz4, commercial_valuation=csik-bsws, parcel_addresses=3723-97qp, permits=6yjf-dfxs, appeals=y282-6ig3, tax_exempt_parcels=vgzx-68gb.
Paging: tables of more than ~1M rows use keyset paging (`<key> > last ORDER BY <key>`, 50,000 rows per request, pages cut at
key-group boundaries) because Socrata offset paging times out beyond a few million rows; small tables use $order=:id with
$limit/$offset. One JSONL file per page, resumable (finished pages and <table>.done markers are skipped). Optional env var SOCRATA_APP_TOKEN lifts throttling (never required).
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset
"""

from ofd.kit import socrata

HOST = "datacatalog.cookcountyil.gov"
DATASETS = {  # name: (resource id, keyset column or None for small tables)
    "parcel_sales": ("wvhk-k5uv", "pin"),
    "assessed_values": ("uzyt-m557", "pin"),
    "parcel_universe_current": ("pabr-t5kh", "pin"),
    "parcel_universe_historical": ("nj4t-kc8j", "pin"),
    "residential_characteristics": ("x54s-btds", "pin"),
    "condo_characteristics": ("3r7i-mrz4", "pin"),
    "commercial_valuation": ("csik-bsws", None),
    "parcel_addresses": ("3723-97qp", "pin"),
    "permits": ("6yjf-dfxs", None),
    "appeals": ("y282-6ig3", "pin"),
    "tax_exempt_parcels": ("vgzx-68gb", None),
}
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_jsonl_mixed(out_dir, HOST, DATASETS, limit, page=PAGE)

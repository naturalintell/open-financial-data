"""Fetch us-city-business-licenses: municipal business licences (Chicago, NYC) and Delaware state business licences

Socrata SODA API, no key needed at this volume. Datasets:
  chicago-business-licenses: https://data.cityofchicago.org/resource/r5kz-chrr
  chicago-business-owners: https://data.cityofchicago.org/resource/ezma-pppn
  nyc-issued-licenses: https://data.cityofnewyork.us/resource/w7w3-xahh
  nyc-doing-business-entities: https://data.cityofnewyork.us/resource/72mk-a8z7
  de-business-licenses: https://data.delaware.gov/resource/5zy2-grhr
  de-historical-business-licenses: https://data.delaware.gov/resource/khpy-2pnr

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows (ordered by :id) of every dataset
  limit=None -> every row of every dataset, paged 50000 rows at a time into page files, resumable per page
"""

from ofd.kit import socrata

DATASETS = [
    ("chicago-business-licenses", "data.cityofchicago.org", "r5kz-chrr"),
    ("chicago-business-owners", "data.cityofchicago.org", "ezma-pppn"),
    ("nyc-issued-licenses", "data.cityofnewyork.us", "w7w3-xahh"),
    ("nyc-doing-business-entities", "data.cityofnewyork.us", "72mk-a8z7"),
    ("de-business-licenses", "data.delaware.gov", "5zy2-grhr"),
    ("de-historical-business-licenses", "data.delaware.gov", "khpy-2pnr"),
]
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_csv_chunks(out_dir, DATASETS, limit, page=PAGE)

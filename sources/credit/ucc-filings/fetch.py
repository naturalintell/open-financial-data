"""Fetch ucc-filings: state UCC (Uniform Commercial Code) lien filings from open-data portals

Socrata SODA API, no key needed at this volume. Datasets:
  co-ucc-filings: https://data.colorado.gov/resource/wffy-3uut
  co-ucc-debtors: https://data.colorado.gov/resource/8upq-58vz
  co-ucc-secured-parties: https://data.colorado.gov/resource/ap62-sav4
  co-ucc-collateral: https://data.colorado.gov/resource/4am6-w6u4
  ct-ucc-lien-filings: https://data.ct.gov/resource/xfev-8smz
  or-ucc-filings-last-month: https://data.oregon.gov/resource/snfi-f79b
  or-ucc-secured-parties: https://data.oregon.gov/resource/2kf7-i54h

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows (ordered by :id) of every dataset
  limit=None -> every row of every dataset, paged 50000 rows at a time into page files, resumable per page
"""

from ofd.kit import socrata

DATASETS = [
    ("co-ucc-filings", "data.colorado.gov", "wffy-3uut"),
    ("co-ucc-debtors", "data.colorado.gov", "8upq-58vz"),
    ("co-ucc-secured-parties", "data.colorado.gov", "ap62-sav4"),
    ("co-ucc-collateral", "data.colorado.gov", "4am6-w6u4"),
    ("ct-ucc-lien-filings", "data.ct.gov", "xfev-8smz"),
    ("or-ucc-filings-last-month", "data.oregon.gov", "snfi-f79b"),
    ("or-ucc-secured-parties", "data.oregon.gov", "2kf7-i54h"),
]
PAGE = 50000


def fetch(out_dir, limit=None):
    return socrata.fetch_csv_chunks(out_dir, DATASETS, limit, page=PAGE)

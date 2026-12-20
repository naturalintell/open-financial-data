"""Fetch wa-pdc-lobbyist-and-financial-affairs: Washington Public Disclosure Commission: lobbyist registrations, compensation and expenses, and elected officials' financial affairs (F-1) disclosures.

Socrata SODA open-data API on data.wa.gov (keyless; unauthenticated requests are throttled but work).
Each dataset is read as JSON rows with $limit/$offset paging ordered by :id, so a run can be repeated safely.
Datasets:
  lobbyist_reporting_history -> https://data.wa.gov/resource/nuwx-ay5h.json
  lobbyist_compensation_expenses -> https://data.wa.gov/resource/9nnw-c693.json
  financial_affairs_disclosures -> https://data.wa.gov/resource/ehbc-shxw.json

fetch(out_dir, limit=None)
  limit=N    -> first N rows of every dataset
  limit=None -> every row of every dataset (page size 50000); a finished dataset file with a .done marker is skipped on re-run
"""

from ofd.kit import socrata

HOST = "data.wa.gov"
DATASETS = {
    "lobbyist_reporting_history": "nuwx-ay5h",
    "lobbyist_compensation_expenses": "9nnw-c693",
    "financial_affairs_disclosures": "ehbc-shxw",
}
PAGE = 50000


def fetch(out_dir, limit=None):
    datasets = {name: (HOST, rid) for name, rid in DATASETS.items()}
    return socrata.fetch_jsonl_files(out_dir, datasets, limit, page=PAGE, timeout=180)

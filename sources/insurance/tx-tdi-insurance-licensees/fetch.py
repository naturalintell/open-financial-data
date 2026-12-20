"""Fetch tx-tdi-insurance-licensees: Texas Department of Insurance licensed insurance agents, adjusters, agencies and their relationships and carrier appointments.

Socrata SODA open-data API on data.texas.gov (keyless; unauthenticated requests are throttled but work).
Each dataset is read as JSON rows with $limit/$offset paging ordered by :id, so a run can be repeated safely.
Datasets:
  agents_adjusters -> https://data.texas.gov/resource/kxv3-diwf.json
  agent_agency_relationships -> https://data.texas.gov/resource/kvqi-vsrr.json
  agency_appointments -> https://data.texas.gov/resource/avjc-7u2m.json
  agent_appointments -> https://data.texas.gov/resource/bupb-23s9.json
  surplus_lines -> https://data.texas.gov/resource/7isd-ex6t.json

fetch(out_dir, limit=None)
  limit=N    -> first N rows of every dataset
  limit=None -> every row of every dataset (page size 50000); a finished dataset file with a .done marker is skipped on re-run
"""

from ofd.kit import socrata

HOST = "data.texas.gov"
DATASETS = {
    "agents_adjusters": "kxv3-diwf",
    "agent_agency_relationships": "kvqi-vsrr",
    "agency_appointments": "avjc-7u2m",
    "agent_appointments": "bupb-23s9",
    "surplus_lines": "7isd-ex6t",
}
PAGE = 50000


def fetch(out_dir, limit=None):
    datasets = {name: (HOST, rid) for name, rid in DATASETS.items()}
    return socrata.fetch_jsonl_files(out_dir, datasets, limit, page=PAGE, timeout=180)

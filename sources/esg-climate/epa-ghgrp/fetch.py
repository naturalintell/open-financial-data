"""Fetch epa-ghgrp: EPA Greenhouse Gas Reporting Program, facility-level emissions (2010-present).

Uses the keyless Envirofacts REST service (data.epa.gov/efservice). Each table is paged with
/rows/{first}:{last}/csv in blocks of 10,000 rows and saved as <table>/<table>_<first>.csv.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of every table
  limit=None -> every row of every table (resumable: finished blocks are skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://data.epa.gov/efservice"
PAGE = 10000
TABLES = [
    "pub_dim_facility",  # facility, location, NAICS, FRS id, parent company (per year)
    "pub_dim_sector",
    "pub_dim_subsector",
    "pub_dim_ghg",
    "pub_facts_sector_ghg_emission",  # facility x year x sector x gas, tonnes CO2e
    "ghg_emitter_facilities",
    "ghg_emitter_sector",
    "ghg_emitter_gas",
    "ghg_emitter_subpart",
]


def _count(table):
    return int(http.get_json("%s/%s/count/JSON" % (BASE, table))[0]["TOTALQUERYRESULTS"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, rows, notes = [], 0, []
    for table in TABLES:
        total = _count(table)
        want = total if limit is None else min(limit, total)
        first = 0
        while first < want:
            last = min(first + PAGE, want) - 1
            dest = out_dir / table / ("%s_%07d.csv" % (table, first))
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                text = http.get_text("%s/%s/rows/%d:%d/csv" % (BASE, table, first, last), timeout=120)
                dest.write_text(text, encoding="utf-8")
            files.append(str(dest))
            first = last + 1
        rows += want
        notes.append("%s=%d/%d" % (table, want, total))
    return {"files": files[:20], "records": rows, "notes": "rows fetched/total: " + ", ".join(notes)}

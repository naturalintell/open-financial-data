"""Fetch scb-sweden-statistical-database: Statistics Sweden Statistical Database via its keyless PxWeb API (https://api.scb.se/OV0104/v1/doris/en/ssd).

Every statistical table is a PxWeb node. We walk the subject tree, record the catalogue, then pull each table as CSV
(all values of every variable). Saved files:
  structure/tables.jsonl      one line per table: path, id, title, variable codes, cell count
  data/<path>.csv             one CSV per table (long format, one observation per row, labels not codes)
  data/_failed.txt            tables that could not be fetched (too large for the API cell cap, errors)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N tables found (preferring economy subjects), latest 3 time periods only
  limit=None -> the whole tree, every table in full (split by time period when a table exceeds the cell cap), resumable:
                existing CSVs are skipped and the catalogue is reused if present.
"""

import re

from ofd.kit import pxweb

pxweb.prefer_ipv4()

BASE = "https://api.scb.se/OV0104/v1/doris/en/ssd"
SLEEP = 0.4  # extra pause between calls (publisher limit: 30 calls per 10 seconds, 150,000 cells per query)
PREFER = re.compile(r"national acc|financial|prices|labour|economy|trade|public|enterprise", re.I)

DB = pxweb.PxWeb(BASE, SLEEP, PREFER)


def fetch(out_dir, limit=None):
    return DB.fetch(out_dir, limit)

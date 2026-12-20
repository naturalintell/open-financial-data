"""Fetch france-boamp-procurement: BOAMP, the French official bulletin of public procurement notices (DILA).

DILA publishes the whole BOAMP corpus (1.7 million notices since March 2015: appels d'offres, avis
d'attribution with winners and amounts, rectificatifs, JOUE-linked notices, concessions) on an
OpenDataSoft portal. The dataset `boamp` carries both flattened fields (buyer, titulaire/winner, CPV
descriptors, procedure, dates) and the complete notice content as JSON in `donnees`. The export endpoint
streams JSON lines for any filter without a key:
  GET https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/exports/jsonl
      ?where=dateparution>='YYYY-01-01' AND dateparution<'YYYY+1-01-01'

  limit=N    -> sample mode: the N most recent notices (export with limit and order_by dateparution desc)
  limit=None -> one JSONL file per year from 2015 to today in years/ (resumable: finished years skipped;
                the current year is re-fetched each run)
"""

import datetime as dt
from pathlib import Path

from ofd import http

EXPORT = "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/exports/jsonl"
FIRST_YEAR = 2015


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest = out_dir / "boamp_latest.jsonl"
        http.download(EXPORT, dest, params={"limit": limit, "order_by": "dateparution desc"}, resume=False)
        n = dest.read_bytes().count(b"\n")
        return {"files": [str(dest)], "records": n, "notes": "%d most recent notices" % n}
    this = dt.date.today().year
    files, total = [], 0
    for year in range(this, FIRST_YEAR - 1, -1):
        dest = out_dir / "years" / ("boamp_%d.jsonl" % year)
        if year == this or not dest.exists():
            http.download(
                EXPORT,
                dest,
                params={"where": "dateparution>='%d-01-01' AND dateparution<'%d-01-01'" % (year, year + 1)},
                resume=False,
                timeout=600,
            )
        files.append(str(dest))
        total += dest.read_bytes().count(b"\n")
    return {"files": files, "records": total, "notes": "%d yearly files" % len(files)}

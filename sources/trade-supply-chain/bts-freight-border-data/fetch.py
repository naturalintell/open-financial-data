"""Fetch bts-freight-border-data: US Bureau of Transportation Statistics freight, port and border datasets (Socrata).

Open Socrata API at https://data.bts.gov/resource/<id>.json (keyless, 50k rows per page via $limit/$offset, ordered by :id).
Datasets: keg4-3bc2 Border Crossing Entry Data (inbound crossings by port, border, measure), y5ut-ibwt Supply Chain and
Freight Indicators, rd72-aq8r Monthly TEU Data (container throughput at the largest ports), sn74-xpkp Top 25 Container Ports
by TEU, 5rpz-kgm9 Port Data (port-level facilities and tonnage), btpt-uxhx Vehicles Entering the U.S. by Country.
The Socrata metadata (name, description, columns, update date) is saved next to each dataset as <id>.meta.json.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of each dataset
  limit=None -> all rows of all datasets (about 320k rows)
"""

import json
from pathlib import Path

from ofd import http

DATASETS = ["keg4-3bc2", "y5ut-ibwt", "rd72-aq8r", "sn74-xpkp", "5rpz-kgm9", "btpt-uxhx"]
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for ds in DATASETS:
        meta = http.get_json("https://data.bts.gov/api/views/%s.json" % ds)
        mpath = out_dir / (ds + ".meta.json")
        mpath.write_text(
            json.dumps({k: meta.get(k) for k in ("id", "name", "description", "attribution", "rowsUpdatedAt", "columns")}, default=str),
            encoding="utf-8",
        )
        files.append(str(mpath))
        dest = out_dir / (ds + ".jsonl")
        n, offset = 0, 0
        with open(dest, "w", encoding="utf-8") as fh:
            while True:
                size = PAGE if limit is None else min(PAGE, limit - n)
                if size <= 0:
                    break
                rows = http.get_json(
                    "https://data.bts.gov/resource/%s.json" % ds, params={"$limit": size, "$offset": offset, "$order": ":id"}
                )
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += len(rows)
                offset += len(rows)
                if len(rows) < size:
                    break
        files.append(str(dest))
        records += n
        notes.append("%s %s: %d rows" % (ds, meta.get("name", "")[:30], n))
    return {"files": files, "records": records, "notes": "; ".join(notes)}

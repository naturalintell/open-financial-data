"""Fetch ct-municipal-pension-funding: Connecticut Municipal Fiscal Indicators: pension funding and OPEB of local governments.

Socrata SODA API on data.ct.gov, datasets 73q3-sgr8, civu-w22d, sa26-46h8, ei7n-pnn9, paged with $limit/$offset ordered by :id.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows of each dataset
  limit=None -> every row of every dataset (resumable per dataset: a finished file is skipped)
"""

import json
from pathlib import Path

from ofd import http

DOMAIN = "data.ct.gov"
DATASETS = ["73q3-sgr8", "civu-w22d", "sa26-46h8", "ei7n-pnn9"]
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for ds in DATASETS:
        dest = out_dir / ("%s.jsonl" % ds)
        done = out_dir / ("%s.done" % ds)
        if limit is None and done.exists():
            files.append(str(dest))
            rows += sum(1 for _ in dest.open())
            continue
        n, offset = 0, 0
        with dest.open("w", encoding="utf-8") as fh:
            while True:
                size = PAGE if limit is None else min(PAGE, limit - n)
                if size <= 0:
                    break
                batch = http.get_json(
                    "https://%s/resource/%s.json" % (DOMAIN, ds), params={"$limit": size, "$offset": offset, "$order": ":id"}, timeout=300
                )
                for rec in batch:
                    fh.write(json.dumps(rec) + "\n")
                n += len(batch)
                offset += len(batch)
                if len(batch) < size:
                    break
        if limit is None:
            done.write_text("ok")
        rows += n
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d datasets" % len(files)}

"""Fetch harvard-dataverse-econ-replication: Harvard Dataverse dataset records in economics, business and law.

Source: Dataverse Search API (https://dataverse.harvard.edu/api/search), keyless. Three selections:
  business  subject "Business and Management"
  law       subject "Law"
  econ      subject "Social Sciences" AND an economics/finance keyword query
Output datasets.jsonl (one search item per dataset: title, description, authors, subjects, DOI, file counts)
and files/<doi>.json (the full dataset JSON with file list, descriptions, sizes, content types) for each dataset.
fetch(out_dir, limit=None)
  limit=N    -> sample: first N datasets of the business selection, with file listings for the first min(3, N)
  limit=None -> all three selections, then the file listing of every dataset (resumable; OFD_SKIP_FULLTEXT=1 skips)
Replication files themselves (Stata/R/CSV, PDFs) are fetched later from the file listings via /api/access/datafile/<id>.
"""

import json
import os
import re
from pathlib import Path

from ofd import http

BASE = "https://dataverse.harvard.edu/api"
ECON_Q = "economics OR economic OR finance OR financial OR accounting OR banking OR macroeconomic OR labor OR trade"
SELECTIONS = [
    ("business", "*", 'subject_ss:"Business and Management"'),
    ("law", "*", 'subject_ss:"Law"'),
    ("econ", ECON_Q, 'subject_ss:"Social Sciences"'),
]
PAGE = 1000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "datasets.jsonl"
    n = 0
    dois = []
    seen = set()
    totals = {}
    with open(out, "w", encoding="utf-8") as fh:
        for name, q, fq in SELECTIONS:
            start = 0
            while True:
                size = PAGE if limit is None else min(PAGE, limit - n)
                if size <= 0:
                    break
                d = http.get_json(
                    BASE + "/search",
                    params={"q": q, "type": "dataset", "fq": fq, "per_page": size, "start": start, "sort": "date", "order": "asc"},
                )["data"]
                totals[name] = d["total_count"]
                items = d.get("items", [])
                for it in items:
                    if it["global_id"] in seen:
                        continue
                    seen.add(it["global_id"])
                    it["_selection"] = name
                    fh.write(json.dumps(it, ensure_ascii=False) + "\n")
                    dois.append(it["global_id"])
                    n += 1
                start += len(items)
                if not items or start >= d["total_count"]:
                    break
            if limit is not None and n >= limit:
                break
    files = [str(out)]
    want = min(3, limit) if limit is not None else (0 if os.environ.get("OFD_SKIP_FULLTEXT") else len(dois))
    got = 0
    for gid in dois:
        if got >= want:
            break
        dest = out_dir / "files" / (re.sub(r"[^A-Za-z0-9._-]+", "_", gid) + ".json")
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            try:
                data = http.get_json(BASE + "/datasets/:persistentId/", params={"persistentId": gid})
            except http.FetchError:
                continue
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
        got += 1
    return {"files": files, "records": n, "notes": "selection totals %s; %d dataset file listings saved" % (totals, got)}

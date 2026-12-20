"""Fetch harvard-dataverse-cooperative-election-study: Cooperative (Congressional) Election Study common content, 2006-2025.

The CES/CCES (Harvard, Stephen Ansolabehere and team) is a 50,000-60,000 respondent annual survey of US voters with
vote choice, issue positions, party ID, validated turnout and legislator roll-call match-ups. Files live in the Harvard
Dataverse collection 'cces' (https://dataverse.harvard.edu/dataverse/cces), CC0 data.
  search: /api/search?q=*&subtree=cces&type=dataset   -> dataset persistent ids
  files:  /api/datasets/:persistentId/versions/:latest/files?persistentId=<doi>
  data:   /api/access/datafile/<fileId>     (ingested .tab files come back as tab-separated text)

Selected: datasets whose title has 'Common Content', 'Cumulative' or 'Panel Survey' (the national common content and
cumulative files, not the many small team modules). Data files (csv, tab, dta, sav, rds, feather) are saved; PDF codebooks
under 5 MB are saved too.

Output: <doi suffix>/<filename>, plus datasets.jsonl (one metadata line per dataset with its file list)
fetch(out_dir, limit=None)
  limit=N    -> N datasets (newest-listed first), each file cut at 3 MB (sample cut: tab/csv files truncated mid-row)
  limit=None -> every selected dataset, whole files, resumable (existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

HOST = "https://dataverse.harvard.edu"
KEYS = ("Common Content", "Cumulative", "Panel Survey")
DATA_EXT = (".csv", ".tab", ".tsv", ".dta", ".sav", ".rds", ".feather")


def _datasets():
    start, items = 0, []
    while True:
        d = http.get_json(HOST + "/api/search", params={"q": "*", "subtree": "cces", "type": "dataset", "per_page": 100, "start": start})[
            "data"
        ]
        items += d["items"]
        start += 100
        if start >= d["total_count"]:
            break
    sel = [i for i in items if any(k in i["name"] for k in KEYS) and "Team" not in i["name"]]
    return sorted(sel, key=lambda i: i["name"], reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nds = [], 0
    meta = open(out_dir / "datasets.jsonl", "w", encoding="utf-8")
    for ds in _datasets():
        if limit is not None and nds >= limit:
            break
        doi = ds["global_id"]
        fl = http.get_json(HOST + "/api/datasets/:persistentId/versions/:latest/files", params={"persistentId": doi})["data"]
        meta.write(
            json.dumps(
                {
                    "doi": doi,
                    "name": ds["name"],
                    "files": [
                        {"id": f["dataFile"]["id"], "name": f["dataFile"]["filename"], "bytes": f["dataFile"].get("filesize")} for f in fl
                    ],
                }
            )
            + "\n"
        )
        nds += 1
        d = out_dir / doi.split("/")[-1]
        for f in fl:
            df = f["dataFile"]
            name = df["filename"]
            size = df.get("filesize") or 0
            is_data = name.lower().endswith(DATA_EXT)
            if not is_data and not (name.lower().endswith(".pdf") and size < 5_000_000):
                continue
            dest = d / name.replace("/", "_")
            if dest.exists():
                continue
            r = http.download("%s/api/access/datafile/%d" % (HOST, df["id"]), dest, max_bytes=3_000_000 if limit is not None else None)
            files.append(r["path"])
    meta.close()
    return {"files": files, "records": nds, "notes": "%d datasets, %d files" % (nds, len(files))}

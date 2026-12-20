"""Fetch harvard-atlas-economic-complexity: Harvard Growth Lab Atlas of Economic Complexity data (Dataverse).

Ten CC0 datasets in the dataverse https://dataverse.harvard.edu/dataverse/atlas: bilateral and country-product
trade (HS92, HS12, HS22, SITC rev.2), services trade, trade as reported by country, classification and
concordance tables, product space networks, and growth projections / complexity rankings (ECI, PCI, COI).
File lists come from the Dataverse JSON API; files are streamed from /api/access/datafile/<id>.

fetch(out_dir, limit=None)
  limit=N    -> sample: the metadata of every dataset, the smallest file of each dataset (capped at 2 MB), and the
                first N*400 bytes of the largest file of the HS92 dataset
  limit=None -> every file of every dataset (about 55 GB), resumable (existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://dataverse.harvard.edu/api"
DOIS = [
    "doi:10.7910/DVN/T4CHWJ",
    "doi:10.7910/DVN/3BAL1O",
    "doi:10.7910/DVN/H8SFD2",
    "doi:10.7910/DVN/FCDZBN",
    "doi:10.7910/DVN/XTAQMC",
    "doi:10.7910/DVN/YAVJDF",
    "doi:10.7910/DVN/NDDMSN",
    "doi:10.7910/DVN/6AADMR",
    "doi:10.7910/DVN/5NGVOB",
    "doi:10.7910/DVN/FTUUJU",
]


def _files(doi):
    d = http.get_json(API + "/datasets/:persistentId/versions/:latest", params={"persistentId": doi})["data"]
    title = [f for f in d["metadataBlocks"]["citation"]["fields"] if f["typeName"] == "title"][0]["value"]
    files = [
        {"id": f["dataFile"]["id"], "name": f["label"], "bytes": f["dataFile"].get("filesize") or 0, "dir": f.get("directoryLabel", "")}
        for f in d["files"]
    ]
    return title, d, files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out, total_bytes, n = [], 0, 0
    for doi in DOIS:
        title, meta, files = _files(doi)
        sub = out_dir / doi.rsplit("/", 1)[1]
        sub.mkdir(exist_ok=True)
        (sub / "dataset.json").write_text(json.dumps({"doi": doi, "title": title, "files": files}, indent=1))
        total_bytes += sum(f["bytes"] for f in files)
        n += len(files)
        if limit:
            files_sorted = sorted(files, key=lambda f: f["bytes"])
            picks = [(files_sorted[0], 2_000_000)]
            if doi == DOIS[0]:
                picks.append((files_sorted[-1], limit * 400))
        else:
            picks = [(f, None) for f in files]
        for f, cap in picks:
            dest = sub / f["name"]
            if dest.exists() and not limit:
                continue
            http.download("%s/access/datafile/%s" % (API, f["id"]), dest, max_bytes=cap, resume=not limit, timeout=900)
            out.append(str(dest))
    return {
        "files": out[:20],
        "records": n,
        "notes": "%d datasets, %d files, %.1f GB listed by Dataverse" % (len(DOIS), n, total_bytes / 1e9),
    }

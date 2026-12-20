"""Fetch penn-world-table: Penn World Table 11.0 (Groningen Growth and Development Centre), the standard cross-country database of
real GDP, productivity, capital, employment, labour share, relative prices and PPPs for 185 economies, 1950-2023.

Files live in a DataverseNL dataset (doi:10.34894/FABVLR). The fetcher asks the public Dataverse API for the file list of the latest
version, so it follows future releases if the DOI is updated (change DOI below to the new release's DOI, e.g. when PWT 12 appears), then
downloads each file through /api/access/datafile/{id} (keyless, follows a signed redirect).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the main data files (pwt110.dta/.xlsx) first, then the smallest others
  limit=None -> every file in the dataset (a few dozen MB: data, capital/labour/trade detail, user guide, program package)
"""

import json
import re
from pathlib import Path

from ofd import http

DOI = "doi:10.34894/FABVLR"
API = "https://dataverse.nl/api"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(API + "/datasets/:persistentId/versions/:latest-published", params={"persistentId": DOI})["data"]
    (out_dir / "dataset_metadata.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    entries = [
        (f["dataFile"]["id"], f.get("directoryLabel", ""), f["dataFile"]["filename"], f["dataFile"]["filesize"]) for f in meta["files"]
    ]
    entries.sort(
        key=lambda e: (not re.fullmatch(r"pwt\d+\.(xlsx|dta)", e[2].lower()), e[3])
    )  # main data files first, then the rest by size
    chosen = entries if limit is None else entries[:limit]
    files, nbytes = [str(out_dir / "dataset_metadata.json")], 0
    for fid, folder, name, size in chosen:
        dest = out_dir / folder / name if folder else out_dir / name
        if not dest.exists():
            http.download("%s/access/datafile/%d" % (API, fid), dest, params={"format": "original"}, timeout=300)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(chosen),
        "notes": "%d of %d files, %d bytes (version %s.%s)"
        % (len(chosen), len(entries), nbytes, meta.get("versionNumber"), meta.get("versionMinorNumber")),
    }

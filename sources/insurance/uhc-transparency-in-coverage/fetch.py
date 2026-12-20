"""Fetch uhc-transparency-in-coverage: UnitedHealthcare machine-readable files (federal Transparency in Coverage rule).

Under 45 CFR 147.212 / 29 CFR 2590.715-2715A3 every health plan and insurer must publish, monthly, machine-readable
files of negotiated in-network rates per provider and procedure, out-of-network allowed amounts, and a table-of-contents
(index) file per plan. UnitedHealthcare lists all of its files through one open JSON API:

  GET https://transparency-in-coverage.uhc.com/api/v1/uhc/blobs/   -> {"blobs":[{name, downloadUrl, size}, ...]}
  downloadUrl redirects to a time-limited Azure Blob URL; Range requests work.

File kinds by name suffix: *_index.json (plan table of contents), *_in-network-rates.json.gz (the huge ones, up to
15 GB gzip each), *_allowed-amounts.json.gz (small). The fetcher keeps a copy of the blob listing and downloads files.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the listing, N plan index files and N small in-network-rates files (about 1-5 MB gzip)
  limit=None -> the listing plus one representative in-network-rates file per 2 percent size bucket (about 250
                files, 155 GB gzip; the 8,309 listed files total 108 TB because the same network is repeated per
                employer plan). Set ALL_BLOBS = True to take literally everything (108 TB, 150k small files)
"""

import json
import math
from pathlib import Path

from ofd import http

LISTING = "https://transparency-in-coverage.uhc.com/api/v1/uhc/blobs/"
MAX_FILE = None  # set to a byte cap to skip giant files in a partial full run
ALL_BLOBS = False  # True: every blob (108 TB gzip plus about 150k small index and allowed-amount files)
BUCKET = 1.02  # in-network files within 2 percent of each other in size are treated as one network repeated per plan


def _kind(name):
    if name.endswith("_index.json"):
        return "index"
    if "_allowed-amounts" in name:
        return "allowed"
    return "in-network"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    listing = http.get_json(LISTING, timeout=300)["blobs"]
    meta = out_dir / "blob_listing_summary.json"
    sizes = {}
    for b in listing:
        k = _kind(b["name"])
        s = sizes.setdefault(k, {"files": 0, "bytes": 0})
        s["files"] += 1
        s["bytes"] += b["size"]
    meta.write_text(json.dumps({"total_blobs": len(listing), "by_kind": sizes}, indent=1), encoding="utf-8")
    files = [str(meta)]
    if limit is None and ALL_BLOBS:
        chosen = [b for b in listing if MAX_FILE is None or b["size"] <= MAX_FILE]
    elif limit is None:
        reps = {}
        for b in sorted(listing, key=lambda b: b["name"]):
            if _kind(b["name"]) == "in-network" and (MAX_FILE is None or b["size"] <= MAX_FILE):
                reps.setdefault(int(math.log(max(b["size"], 1)) / math.log(BUCKET)), b)
        chosen = sorted(reps.values(), key=lambda b: b["size"])
    else:
        idx = sorted((b for b in listing if _kind(b["name"]) == "index" and b["size"] > 2000), key=lambda b: b["size"])
        inn = sorted(
            (b for b in listing if _kind(b["name"]) == "in-network" and 1_000_000 < b["size"] < 5_000_000), key=lambda b: b["size"]
        )
        chosen = idx[len(idx) // 2 : len(idx) // 2 + limit] + inn[:limit]
    for b in chosen:
        dest = out_dir / "blobs" / b["name"]
        if not dest.exists():
            http.download(b["downloadUrl"], dest, timeout=600)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(chosen),
        "notes": "%d blobs listed; downloaded %d (records counts files)" % (len(listing), len(chosen)),
    }

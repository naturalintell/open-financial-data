"""Fetch maud-merger-agreements: Merger Agreement Understanding Dataset (MAUD) from The Atticus Project.

100 public-company merger agreements (full text, from SEC EDGAR exhibits) with expert annotations of 92 deal-point
questions (MAE definition, termination fees, ordinary-course covenants, ...), published on Hugging Face under CC BY 4.0.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the README, annotation CSVs and the first N contract text files
  limit=None -> every file in the dataset repository; existing files are skipped
"""

from pathlib import Path

from ofd import http

REPO = "theatticusproject/maud"
API = "https://huggingface.co/api/datasets/" + REPO
RESOLVE = "https://huggingface.co/datasets/" + REPO + "/resolve/main/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = http.get_json(API)
    names = sorted(s["rfilename"] for s in info.get("siblings", []) if s["rfilename"] != ".gitattributes")
    meta = [n for n in names if "/contracts/" not in n]
    contracts = [n for n in names if "/contracts/" in n]
    if limit is not None:
        contracts = contracts[:limit]
    files, nbytes = [], 0
    for name in meta + contracts:
        dest = out_dir / name
        if not dest.exists():
            from urllib.parse import quote

            # annotation CSVs are 20-80 MB each: cap them in sample mode
            http.download(RESOLVE + quote(name), dest, max_bytes=(1_000_000 if limit is not None and name.endswith(".csv") else None))
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files[:25],
        "records": len(contracts),
        "notes": "repo lists %d files (%d contract texts); fetched %d files, %d bytes"
        % (len(names), len([n for n in names if "/contracts/" in n]), len(files), nbytes),
    }

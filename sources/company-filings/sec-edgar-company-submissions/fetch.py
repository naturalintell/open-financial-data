"""Fetch sec-edgar-company-submissions: filing history of every EDGAR filer (one JSON per CIK).

Bulk file: submissions.zip (about 1.5 GB zipped, ~900k+ members CIK##########.json plus
CIK##########-submissions-NNN.json overflow pages). Equivalent per-CIK API: data.sec.gov/submissions/CIK##########.json

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N members read from the remote zip by HTTP Range (no full download)
  limit=None -> download submissions.zip whole (resumable), kept zipped
"""

from pathlib import Path

from ofd import http

URL = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "submissions.zip"
        http.download(URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "whole zip; parse later"}
    z = http.open_remote_zip(URL)
    names = [n for n in z.namelist() if n.endswith(".json")]
    files = []
    # newest CIKs are at the end; mix: take evenly spaced members for variety
    step = max(1, len(names) // limit)
    for name in names[::step][:limit]:
        dest = out_dir / name
        with z.open(name) as src:
            dest.write_bytes(src.read(3_000_000))
        files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "%d members in zip; sampled %d" % (len(names), len(files))}

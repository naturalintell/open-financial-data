"""Fetch canada-federal-corporations: Corporations Canada open data (all federally incorporated entities).

Discovers the current English CSV resources through the open.canada.ca CKAN API (package 0032ce54-...):
active and inactive/dissolved CBCA business corporations and 'other' (non-CBCA: NFP, co-operatives) corporations.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N rows of each English CSV (Range-limited download, then cut at N lines)
  limit=None -> full English CSVs (~280 MB), resumable
"""

from pathlib import Path

from ofd import http

CKAN = "https://open.canada.ca/data/api/3/action/package_show"
PKG = "0032ce54-c5dd-4b66-99a0-320a7b5e99f2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = http.get_json(CKAN, params={"id": PKG})["result"]["resources"]
    files = []
    for r in res:
        url = r.get("url") or ""
        if (r.get("format") or "").upper() != "CSV" or not url.endswith("-en.csv"):
            continue
        dest = out_dir / url.rsplit("/", 1)[1]
        if not dest.exists():
            if limit:
                raw = http.get(url, max_bytes=limit * 600 + 4096).content
                lines = raw.split(b"\n")[: limit + 1]
                dest.write_bytes(b"\n".join(lines) + b"\n")
            else:
                http.download(url, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d CSV files" % len(files)}

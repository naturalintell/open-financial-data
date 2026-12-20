"""Fetch unece-unlocode: UN/LOCODE, the UN code list of ports, airports, rail and road terminals and trade places.

UNECE's own download pages (unece.org, service.unece.org) answer scripted clients with HTTP 403 (Cloudflare), so this
fetcher reads the maintained community mirror https://github.com/datasets/un-locode (built from UNECE's pre-release files,
CSV: code-list, subdivision-codes, country-codes, function-classifiers, status-indicators, alias).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~N rows of code-list.csv (partial read cut at a line) plus the small lookup tables
  limit=None -> every file in full (about 10 MB)
"""

from pathlib import Path

from ofd import http

RAW = "https://raw.githubusercontent.com/datasets/un-locode/main/data/%s.csv"
FILES = ["code-list", "subdivision-codes", "country-codes", "function-classifiers", "status-indicators", "alias"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for name in FILES:
        dest = out_dir / (name + ".csv")
        if limit is not None and name == "code-list":
            raw = http.get(RAW % name, max_bytes=limit * 110 + 2000).content
            raw = raw[: raw.rfind(b"\n") + 1]
        else:
            raw = http.get(RAW % name).content
        dest.write_bytes(raw)
        records += max(0, raw.count(b"\n") - 1)
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "community mirror of UNECE UN/LOCODE"}

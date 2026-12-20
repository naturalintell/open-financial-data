"""Fetch crunchbase-2015-open-export: the December 2015 Crunchbase open data export as CSV.

Community mirror github.com/notpeter/crunchbase-data (one CSV per worksheet of crunchbase_export.xlsx).
Files: companies, rounds, investments, acquisitions, additions. The CSVs are fetched from
raw.githubusercontent.com; file sizes come from the GitHub contents API so nothing is hard-coded.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N*350 bytes of each CSV (about N rows), cut at a line boundary
  limit=None -> every CSV in full (about 75 MB), skipping files already complete on disk
"""

from pathlib import Path

from ofd import http

API = "https://api.github.com/repos/notpeter/crunchbase-data/contents"
BYTES_PER_ROW = 350


def _trim_to_line(path):
    data = path.read_bytes()
    cut = data.rfind(b"\n")
    if cut > 0:
        path.write_bytes(data[: cut + 1])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    listing = http.get_json(API)
    items = [x for x in listing if x["name"].endswith(".csv") or x["name"] in ("LICENSE", "readme.md")]
    files, rows = [], 0
    for it in items:
        dest = out_dir / it["name"]
        is_csv = it["name"].endswith(".csv")
        if limit and is_csv:
            http.download(it["download_url"], dest, max_bytes=limit * BYTES_PER_ROW, resume=False)
            _trim_to_line(dest)
        elif not dest.exists() or dest.stat().st_size != it["size"]:
            http.download(it["download_url"], dest, resume=False)
        files.append(str(dest))
        if is_csv:
            rows += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "csv rows across %d files" % sum(f.endswith(".csv") for f in files)}

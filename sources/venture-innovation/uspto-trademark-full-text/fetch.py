"""Fetch uspto-trademark-full-text: USPTO trademark case files (applications and registrations, 1870s-present)
as normalized Parquet tables, from the keyless Hugging Face mirror illeatmyhat/uspto-trademarks.

The mirror is built from USPTO's own bulk trademark case-file XML (annual baseline plus daily files) into
tables that follow the USPTO Office of the Chief Economist Trademark Case Files layout: case_file, owner,
classification, intl_class, us_class, statement (goods/services text), event (prosecution history),
design_search, prior_mark, foreign_app, madrid_intl_file, owner_name_change, correspondent, plus lookups/
and profile/. US government work, public domain. It carries the latest state of each case file.

The official route (USPTO Open Data Portal bulk products TRTYRAP, TRTDXFAP, TRTYRAG, TRTDXFAG, TTABYR,
TTABTDXF with an ID.me-verified X-API-KEY) additionally has trademark assignments and TTAB proceedings,
which this mirror does not; see leads in source.json. That route is not used here.

Listing: https://huggingface.co/api/datasets/illeatmyhat/uspto-trademarks/tree/main/<dir>?recursive=true
Files:   https://huggingface.co/datasets/illeatmyhat/uspto-trademarks/resolve/main/<path>

Parquet is saved as-is (read later with pyarrow or DuckDB).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the lookups/ and profile/ files plus the N smallest data/ parquet files
  limit=None -> every file under data/, lookups/ and profile/ (about 4.7 GB, resumable: existing files skipped)
"""

from pathlib import Path

from ofd import http

REPO = "illeatmyhat/uspto-trademarks"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/%%s" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def _listing(directory):
    entries = http.get_json(TREE % directory, params={"recursive": "true"})
    return [e for e in entries if e.get("type") == "file"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    small = _listing("lookups") + _listing("profile")
    small = [e for e in small if e["path"].endswith((".csv", ".json"))]
    data = [e for e in _listing("data") if e["path"].endswith(".parquet")]
    if limit is not None:
        data = sorted(data, key=lambda e: e.get("size", 0))[:limit]
    files, total = [], 0
    for e in small + sorted(data, key=lambda e: e["path"]):
        dest = out_dir / e["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            http.download(RESOLVE + e["path"], dest, timeout=300)
        files.append(str(dest))
        total += e.get("size", 0)
    return {
        "files": files[:20],
        "records": 0,
        "notes": "%d files, %.1f MB (parquet tables; row counts in profile/row_counts.csv)" % (len(files), total / 1e6),
    }

"""Fetch korea-dart-docs-hf-dartlab: DART periodic-report section text per company (Hugging Face eddmpython/dartlab-data, dart/docs).

One Parquet (or Arrow) file per company, named <stock_code>.parquet, holding every section of every business
(사업보고서), half-year (반기보고서) and quarterly (분기보고서) report since 2015: columns corp_code, corp_name,
stock_code, year, rcept_date, rcept_no, report_type, section_order, section_title, section_url,
section_content (raw DART XML), section_content_mixed (cleaned text with simple HTML tables), ...
3,141 files, 42.5 GB. Keyless.

fetch(out_dir, limit=None)
  limit=N    -> the N smallest-named parquet files under 6 MB (about 1-6 MB each) plus the dataset README
  limit=None -> every file under dart/docs/ (42.5 GB), resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

DS = "eddmpython/dartlab-data"
API = "https://huggingface.co/api/datasets/%s?blobs=true" % DS
BASE = "https://huggingface.co/datasets/%s/resolve/main/" % DS
PREFIX = "dart/docs/"


def _listing():
    info = http.get_json(API, timeout=180)
    files = [(s["rfilename"], s.get("size") or 0) for s in info.get("siblings", []) if s["rfilename"].startswith(PREFIX)]
    return sorted(files)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _listing()
    if limit is not None:
        files = [f for f in files if f[0].endswith(".parquet") and 500_000 < f[1] < 6_000_000][:limit]
    out, n = [], 0
    readme = out_dir / "README.md"
    http.download(BASE + "README.md", readme)
    out.append(str(readme))
    for rel, _size in files:
        dest = out_dir / Path(rel).name
        if not dest.exists():
            http.download(BASE + rel, dest)
        out.append(str(dest))
        n += 1
    return {"files": out, "records": n, "notes": "one file per company; read with pyarrow/DuckDB; use section_content_mixed for text"}

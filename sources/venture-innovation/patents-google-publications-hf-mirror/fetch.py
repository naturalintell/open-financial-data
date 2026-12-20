"""Fetch patents-google-publications-hf-mirror: a Parquet export of Google Patents Public Data
`patents.publications` (166.9M publications from about 100 offices, with title, abstract, claims and
description text in the original language) published on Hugging Face as labofsahil/patents-publications-dataset.
56 parquet files, 1.03 TB, keyless CDN downloads.

Files: https://huggingface.co/datasets/labofsahil/patents-publications-dataset/resolve/main/patents-publications-NNNNNNNNNNNN.parquet
Listing: https://huggingface.co/api/datasets/labofsahil/patents-publications-dataset/tree/main

fetch(out_dir, limit=None)
  limit=N    -> sample mode: reads the Parquet footer of file 0 with Range requests (per-column text byte
                counts, no big download), then decodes the first data pages of the publication_number,
                country_code, title and abstract columns of the first row group (a few MB) with a
                small pure-Python Parquet/Snappy reader and writes the first N publications to sample.jsonl.
  limit=None -> every parquet file, saved as-is and resumable (about 1.03 TB). Parse later with
                pyarrow/DuckDB; read only the *_localized text columns (not the *_html columns,
                which duplicate them with markup).
"""

import json
from pathlib import Path

from ofd import http
from ofd.kit import parquet

REPO = "labofsahil/patents-publications-dataset"
TREE = "https://huggingface.co/api/datasets/%s/tree/main" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
FIRST = RESOLVE + "patents-publications-000000000000.parquet"
TEXT_COLS = ("title_localized", "abstract_localized", "claims_localized", "description_localized")


def _files():
    try:
        entries = http.get_json(TREE)
        names = sorted(e["path"] for e in entries if e.get("type") == "file" and e["path"].endswith(".parquet"))
        sizes = {e["path"]: e["size"] for e in entries if e.get("type") == "file"}
        if names:
            return names, sizes
    except http.FetchError:
        pass
    return ["patents-publications-%012d.parquet" % i for i in range(56)], {}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names, sizes = _files()
    if limit is not None:
        get = parquet.range_reader(FIRST, identity=True)
        n = parquet.remote_size(FIRST)
        meta = parquet.read_footer(get, n, tail_bytes=8)
        stats = {}
        for rg in meta[4]:
            for c in rg[1]:
                k = parquet.column_path(c[3])
                stats[k] = stats.get(k, 0) + c[3][6]
        want = {
            "publication_number": "publication_number",
            "country_code": "country_code",
            "kind_code": "kind_code",
            "title": "title_localized.list.element.text",
            "abstract": "abstract_localized.list.element.text",
        }
        cols = {}
        for k, path in want.items():
            cols[k] = parquet.first_values(parquet.read_column(get, meta, 0, path, max_bytes=4_000_000 if k == "abstract" else 1_800_000))
        k = min(limit, *(len(v) for v in cols.values()))
        dest = out_dir / "sample.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            for i in range(k):
                fh.write(
                    json.dumps(
                        {f: (v[i].decode("utf-8", "replace") if v[i] is not None else None) for f, v in cols.items()}, ensure_ascii=False
                    )
                    + "\n"
                )
        sfile = out_dir / "file0_footer_stats.json"
        sfile.write_text(
            json.dumps({"file_bytes": n, "rows": meta[3], "row_groups": len(meta[4]), "uncompressed_bytes_by_column": stats}, indent=1),
            encoding="utf-8",
        )
        return {
            "files": [str(dest), str(sfile)],
            "records": k,
            "notes": "first %d publications of row group 0 of file 0 (title+abstract decoded from the first "
            "pages; row group has %d rows) plus column byte counts from the footer" % (k, meta[4][0][3]),
        }
    out, total = [], 0
    for nme in names:
        dest = out_dir / nme
        if not dest.exists():
            http.download(RESOLVE + nme, dest, timeout=900)
        out.append(str(dest))
        total += dest.stat().st_size
    return {"files": out[:20], "records": 0, "notes": "%d parquet files, %.1f GB" % (len(out), total / 1e9)}

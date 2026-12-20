"""Fetch patents-inpi-france-fulltext-hf: French patent publications (kind A1, full text of claims and
description, XML stripped) from the INPI XML files, published by INPI-France on Hugging Face as
INPI-France/Brevets-Francais-1981-2026-Raw (Parquet, 67 files, 9.3 GB, 822,310 documents of kinds A1-A4; the file
starts in 1970 with OCR-era publications). It supersedes the sibling datasets 2000-2026-Raw and 2020-2026-Raw, which are
subsets. Keyless CDN downloads.

Files: https://huggingface.co/datasets/INPI-France/Brevets-Francais-1981-2026-Raw/resolve/main/train-NNNNN.parquet
Listing: https://huggingface.co/api/datasets/INPI-France/Brevets-Francais-1981-2026-Raw/tree/main
Columns: publication_number, kind, publication_date, text, text_len

fetch(out_dir, limit=None)
  limit=N    -> sample mode: Parquet footer of train-00000 via Range requests, then the first data page(s) of
                the text column (a few MB) decoded with a small pure-Python Parquet/Snappy reader; the first N
                documents are written to sample.jsonl
  limit=None -> all parquet files saved as-is (about 9.3 GB), resumable
"""

import json
from pathlib import Path

from ofd import http
from ofd.kit import parquet

REPO = "INPI-France/Brevets-Francais-1981-2026-Raw"
TREE = "https://huggingface.co/api/datasets/%s/tree/main" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
FIRST = RESOLVE + "train-00000.parquet"


def _files():
    try:
        e = http.get_json(TREE)
        names = sorted(x["path"] for x in e if x.get("type") == "file" and x["path"].endswith(".parquet"))
        if names:
            return names
    except http.FetchError:
        pass
    return ["train-%05d.parquet" % i for i in range(67)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = _files()
    if limit is not None:
        get = parquet.range_reader(FIRST, identity=True)
        meta = parquet.read_footer(get, parquet.remote_size(FIRST), tail_bytes=8)
        cols = {
            k: parquet.first_values(parquet.read_column(get, meta, 0, k, max_bytes=3_000_000 if k == "text" else 400_000))
            for k in ("publication_number", "kind", "publication_date", "text")
        }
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
        return {
            "files": [str(dest)],
            "records": k,
            "notes": "first %d rows of train-00000.parquet (%d rows in the file, %d files)" % (k, meta[3], len(names)),
        }
    out = []
    for nme in names:
        dest = out_dir / nme
        if not dest.exists():
            http.download(RESOLVE + nme, dest, timeout=600)
        out.append(str(dest))
    return {"files": out[:20], "records": 0, "notes": "%d parquet files" % len(out)}

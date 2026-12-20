"""Fetch pleias-french-science-commons: PleIAs French Science Commons, 1.25 M French-origin open-access publications as page-level Markdown.

Source: https://huggingface.co/datasets/PleIAs/French-Science-Commons (not gated, no token). Files:
french_open_science/*.parquet (48 files, 5.6 GB) and hal_open_access/*.parquet (300 files, 31.5 GB). One row = one PDF page
(columns id, title, author, publication_date, doi, language, license, terms, discipline, source, page, text, word_count, supra).

fetch(out_dir, limit=None)
  limit=N    -> sample: the Hugging Face dataset-viewer rows API (JSON, keyless) at three offsets spread over the 42.6 M rows,
                N rows kept in all, written as sample.jsonl. The parquet files themselves cannot be parsed with the standard library.
  limit=None -> list both folders through the Hub tree API and download every parquet file (about 37 GB), resumable.
                Parse them with pyarrow or duckdb in the collection run and keep rows with discipline / supra / title that match
                economics, management, finance or law.
"""

import json
import re
from pathlib import Path

from ofd import http

REPO = "PleIAs/French-Science-Commons"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
ROWS = "https://datasets-server.huggingface.co/rows"
TOTAL_ROWS = 42_639_321


def list_files():
    files = []
    for folder in ("french_open_science", "hal_open_access"):
        url, params = TREE + folder, {"limit": 1000}
        while url:
            r = http.get(url, params=params)
            files += [(x["path"], x["size"]) for x in r.json() if x["type"] == "file" and x["path"].endswith(".parquet")]
            m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("link", ""))
            url, params = (m.group(1) if m else None), None
    return sorted(files)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        rows, per = [], max(1, min(100, -(-limit // 3)))
        for off in (0, TOTAL_ROWS // 3, 2 * TOTAL_ROWS // 3):
            page = http.get_json(
                ROWS, params={"dataset": REPO, "config": "default", "split": "train", "offset": off, "length": per}, timeout=120
            )
            rows += [r["row"] for r in page["rows"]]
        rows = rows[:limit]
        dest = out_dir / "sample.jsonl"
        dest.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        return {
            "files": [str(dest)],
            "records": len(rows),
            "notes": "page-level rows from 3 offsets of the viewer rows API; docs: %d" % len({r["id"] for r in rows}),
        }
    done = []
    for path, size in list_files():
        dest = out_dir / path.replace("/", "__")
        if not (dest.exists() and dest.stat().st_size == size):
            http.download(RESOLVE + path, dest, timeout=900)
        done.append(str(dest))
    return {"files": done, "records": None, "notes": "%d parquet files downloaded" % len(done)}

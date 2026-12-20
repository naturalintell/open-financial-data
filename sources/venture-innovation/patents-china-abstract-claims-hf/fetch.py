"""Fetch patents-china-abstract-claims-hf: 46.6M Chinese patent records (invention, utility model and design
publications 1985 to 2025-02) with applicant, IPC, citation counts, the Chinese abstract and the first (independent)
claim, as one 98.6 GB CSV on Hugging Face (LiuHongwei1992/ChinesePatentsFrom1985to2025). The records were compiled
from CNIPA publications by a third party (some abstracts end with a source credit to an aggregator site), so treat the
licence as unclear: no licence is declared on the dataset card.

File: https://huggingface.co/datasets/LiuHongwei1992/ChinesePatentsFrom1985to2025/resolve/main/<file>.csv
Columns (Chinese headers): patent name, type, applicant..., application number/date, publication number/date, IPC,
inventors, abstract (摘要文本), first claim (主权项内容), assignee, citation counts.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: a 3 MB Range read from the middle of the file (about 60 GB in, 2018-2019 filings),
                parsed with the csv module; the first N complete records are written to sample.jsonl with the
                text fields (name, type, number, dates, IPC, abstract, first claim)
  limit=None -> the whole CSV saved as-is (98.6 GB), resumable
"""

import csv
import io
import json
import urllib.parse
from pathlib import Path

from ofd import http

FILE = "中国专利数据库1985-2025.2.csv"
URL = "https://huggingface.co/datasets/LiuHongwei1992/ChinesePatentsFrom1985to2025/resolve/main/" + urllib.parse.quote(FILE)
SAMPLE_OFFSET = 60_000_000_000
HEAD_BYTES = 6000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        head = http.get(URL, max_bytes=HEAD_BYTES).content.decode("utf-8", "ignore")
        header = next(csv.reader(io.StringIO(head)))
        span = max(3_000_000, limit * 4_000)
        r = http.get(URL, headers={"Range": "bytes=%d-%d" % (SAMPLE_OFFSET, SAMPLE_OFFSET + span), "Accept-Encoding": "identity"})
        text = r.content.decode("utf-8", "ignore")
        text = text[text.find("\n") + 1 :]  # drop the partial first line
        rows = [x for x in list(csv.reader(io.StringIO(text)))[:-1] if len(x) >= 22]  # last row may be cut
        dest = out_dir / "sample.jsonl"
        n = 0
        with open(dest, "w", encoding="utf-8") as fh:
            for x in rows[:limit]:
                rec = dict(zip(header, x))
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
        if n == 0:
            raise http.FetchError("no parsable CSV rows at offset %d" % SAMPLE_OFFSET)
        return {"files": [str(dest)], "records": n, "notes": "%d rows parsed from a Range read at byte %d" % (len(rows), SAMPLE_OFFSET)}
    dest = out_dir / "chinese_patents_1985_2025.csv"
    if not dest.exists():
        http.download(URL, dest, timeout=1800)
    return {"files": [str(dest)], "records": 0, "notes": "single 98.6 GB CSV"}

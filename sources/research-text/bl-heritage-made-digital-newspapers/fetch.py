"""Fetch bl-heritage-made-digital-newspapers: British Library Heritage Made Digital newspapers, 14 titles, 1801-1871, financial articles only.

Source: Zenodo record 15056046 (CC BY 4.0), file hmd-csv.zip, 5.98 GB, 14 CSV files (one per newspaper title, NLP identifier as
file name) with one row per article: article_headline, item_type, ocr_quality_mean, ocr_quality_sd, word_count, date,
newspaper_title, location, text, year, month, day, NLP, issue, art_num. Built by the British Library with Findmypast from
METS/ALTO page OCR with the Living with Machines alto2txt and alto2txt2csv tools (MIT).

The CSV members are streamed out of the remote zip with HTTP Range requests (no 6 GB file is stored), every article is scored with
a money-market keyword rule, and only the financial articles are written, one finance/<NLP>.jsonl per newspaper title.

fetch(out_dir, limit=None)
  limit=N    -> scans the first 4,000 articles of each of six medium-sized members and keeps about N financial articles spread over them
  limit=None -> scans every article of all 14 members (about 2.9M articles, 13.9 GB of CSV, 6 GB of Range reads), resumable per
                member (an existing finance/<NLP>.jsonl is skipped)
"""

import csv
import io
import json
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://zenodo.org/api/records/15056046/files/%s/content"
KEEP = ["article_headline", "item_type", "word_count", "ocr_quality_mean", "date", "newspaper_title", "location", "NLP", "text"]

# Money-market vocabulary of Victorian newspapers. An article is financial when it has at least MIN_HITS hits and at least
# MIN_SHARE of its words belong to these terms (a multi-word term counts all its words).
TERMS = [
    "consols",
    "per cent",
    "stock exchange",
    "dividend",
    "debenture",
    "bullion",
    "bankers",
    "scrip",
    "exchequer bill",
    "discount",
    "shares",
    "bank of england",
    "bankrupt",
    "market price",
    "quotation",
    "money market",
    "bills of exchange",
    "foreign exchange",
    "joint stock",
    "bank rate",
]
MIN_HITS = 3
MIN_SHARE = 0.008
MIN_WORDS = 15
SAMPLE_SCAN_PER_MEMBER = 4000


def is_financial(text):
    low = text.lower()
    words = len(low.split())
    if words < MIN_WORDS:
        return False
    hits = term_words = 0
    for t in TERMS:
        c = low.count(t)
        hits += c
        term_words += c * (t.count(" ") + 1)
    return hits >= MIN_HITS and term_words / float(words) >= MIN_SHARE


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "finance").mkdir(parents=True, exist_ok=True)
    titles = out_dir / "hmd-titles.txt"
    http.download(BASE % "hmd-titles.txt", str(titles))
    files = [str(titles)]
    csv.field_size_limit(10**9)
    z = zipfile.ZipFile(http.RangeFile(BASE % "hmd-csv.zip", block_size=8 << 20, max_blocks=6))
    members = [i for i in z.infolist() if i.filename.endswith(".csv")]
    if limit is not None:
        members.sort(key=lambda i: i.file_size)
        members = members[len(members) // 3 : len(members) // 3 + 6] or members[:6]  # medium-sized titles: fast to reach
    kept = scanned = 0
    per_cap = None if limit is None else -(-limit // len(members))  # sample: spread over the members
    for m in members:
        dest = out_dir / "finance" / (Path(m.filename).stem + ".jsonl")
        if limit is None and dest.exists():  # resumable: a finished member is never re-read
            files.append(str(dest))
            continue
        tmp = dest.with_suffix(".part")
        member_kept = 0
        with z.open(m.filename) as raw, open(tmp, "w", encoding="utf-8") as fh:
            rd = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""))
            for k, row in enumerate(rd):
                if limit is not None and (k >= SAMPLE_SCAN_PER_MEMBER or member_kept >= per_cap):
                    break
                scanned += 1
                if is_financial(row.get("text") or ""):
                    fh.write(json.dumps({c: row.get(c) for c in KEEP}, ensure_ascii=False) + "\n")
                    kept += 1
                    member_kept += 1
        tmp.replace(dest)
        files.append(str(dest))
    return {
        "files": files,
        "records": kept,
        "notes": "%d financial articles kept of %d scanned, %d of 14 CSV members read through zip Range requests"
        % (kept, scanned, len(members)),
    }

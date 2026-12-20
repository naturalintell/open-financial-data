"""Fetch courtlistener: Free Law Project CourtListener monthly bulk CSV dumps (public S3 bucket).

Tables (bz2 CSV, latest quarterly snapshot): opinions (full text, ~55 GB), opinion-clusters,
dockets (~5 GB), citations, citation-map, parentheticals, courts, people_db_* and more.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N opinions (decoded from the first few MB of the opinions bz2 via a
                streaming decompressor) as JSONL, plus the small `courts` table and the SQL schema
  limit=None -> download the latest snapshot of every table in TABLES (resumable; existing files skipped)
"""

import bz2
import csv
import io
import json
import re
from pathlib import Path

from ofd import http

BUCKET = "https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/"
TABLES = [
    "opinions",
    "opinion-clusters",
    "dockets",
    "citations",
    "citation-map",
    "parentheticals",
    "courts",
    "courthouses",
    "people-db-people",
    "people-db-positions",
    "people-db-schools",
    "people-db-educations",
    "people-db-retention-events",
    "people-db-political-affiliations",
    "financial-disclosures",
    "financial-disclosure-investments",
    "search_opinion_joined_by",
]
OPINION_COLS = [
    "id",
    "date_created",
    "date_modified",
    "author_str",
    "per_curiam",
    "joined_by_str",
    "type",
    "sha1",
    "page_count",
    "download_url",
    "local_path",
    "plain_text",
    "html",
    "html_lawbox",
    "html_columbia",
    "html_anon_2020",
    "xml_harvard",
    "xml_scan",
    "html_with_citations",
    "extracted_by_ocr",
    "author_id",
    "cluster_id",
]
TEXT_COLS = ["plain_text", "html_with_citations", "xml_harvard", "html_columbia", "html", "html_lawbox", "html_anon_2020", "xml_scan"]
csv.field_size_limit(10**9)


def latest_keys():
    """Newest dated key per table, from the public S3 listing (keys look like bulk-data/<table>-YYYY-MM-DD.csv.bz2)."""
    best = {}
    marker = ""
    while True:
        t = http.get_text(BUCKET, params={"prefix": "bulk-data/", "marker": marker, "max-keys": 1000})
        keys = re.findall(r"<Key>(.*?)</Key>.*?<Size>(\d+)</Size>", t)
        for key, size in keys:
            m = re.match(r"bulk-data/(.+?)-(\d{4}-\d\d-\d\d)\.(csv\.bz2|sql)$", key)
            if m and int(size) > 100:
                name, date = m.group(1), m.group(2)
                if name not in best or date > best[name][0]:
                    best[name] = (date, key, int(size))
        if "<IsTruncated>true" in t and keys:
            marker = keys[-1][0]
        else:
            return best


def _sample_opinions(key, limit, out):
    nbytes = 1_500_000 + limit * 6000
    raw = http.get(BUCKET + key, max_bytes=nbytes).content
    text = bz2.BZ2Decompressor().decompress(raw).decode("utf-8", "replace")
    rd = csv.reader(io.StringIO(text), escapechar="\\", doublequote=False)
    hdr = next(rd)
    n = 0
    with open(out, "w", encoding="utf-8") as fh:
        for row in rd:
            if len(row) != len(hdr):
                break  # truncated last row
            d = dict(zip(hdr, row))
            best = max(TEXT_COLS, key=lambda c: len(d.get(c, "")))
            rec = {k: d[k] for k in ("id", "cluster_id", "type", "author_str", "date_created", "sha1") if k in d}
            rec["text_field"] = best
            rec["text"] = d.get(best, "")
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            if n >= limit:
                break
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    latest = latest_keys()
    files, notes = [], []
    if limit is not None:
        date, key, size = latest["opinions"]
        out = out_dir / "opinions_sample.jsonl"
        n = _sample_opinions(key, limit, out)
        files.append(str(out))
        d2, k2, _ = latest["courts"]
        dest = out_dir / Path(k2).name
        http.download(BUCKET + k2, dest)
        files.append(str(dest))
        sk = latest.get("schema")
        if sk:
            dest = out_dir / Path(sk[1]).name
            http.download(BUCKET + sk[1], dest)
            files.append(str(dest))
        return {
            "files": files,
            "records": n,
            "notes": "opinions snapshot %s is %.1f GB compressed; sample decoded from its first bytes" % (date, size / 1e9),
        }
    total = 0
    for t in TABLES + ["schema"]:
        if t not in latest:
            notes.append("missing table " + t)
            continue
        date, key, size = latest[t]
        dest = out_dir / Path(key).name
        if not dest.exists():
            http.download(BUCKET + key, dest, timeout=300)
        files.append(str(dest))
        total += size
    return {"files": files, "records": len(files), "notes": "%.1f GB downloaded; %s" % (total / 1e9, "; ".join(notes))}

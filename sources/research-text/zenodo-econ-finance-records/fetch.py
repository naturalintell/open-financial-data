"""Fetch zenodo-econ-finance-records: Zenodo publications tagged economics, finance, accounting, business or law.

Source: Zenodo REST API (https://zenodo.org/api/records), keyless (60 requests/min anonymous, 25 records per page).
Selection: type=publication AND subject keyword in the list below. Search is capped at 10,000 hits per query, so
the harvest partitions by publication year (and by month when a year still exceeds 10,000).
  records.jsonl       one JSON per record (title, description, creators, keywords, DOI, licence, file list)
  files/<id>-<name>   first PDF of each record (full text), resumable
fetch(out_dir, limit=None)
  limit=N    -> sample: first N records of the newest year partition and PDFs of the first min(3, N) with a PDF
  limit=None -> all years 1990 to current year, then every PDF (OFD_SKIP_FULLTEXT=1 skips the PDFs)
"""

import datetime
import json
import os
import re
from pathlib import Path

from ofd import http

http.set_min_interval("zenodo.org", 1.1)  # 60 requests per minute anonymous
API = "https://zenodo.org/api/records"
TERMS = (
    'economics OR finance OR financial OR accounting OR "financial markets" OR banking OR macroeconomics '
    'OR microeconomics OR econometrics OR "business administration" OR "financial law" OR "company law" '
    'OR "tax law" OR "commercial law" OR "banking law" OR "securities regulation" OR "corporate governance"'
)
QUERY = "metadata.subjects.subject:(%s)" % TERMS
SIZE = 25
CAP = 10000  # Zenodo refuses to page past 10,000 hits per query


def _count(q):
    d = http.get_json(API, params={"q": q, "type": "publication", "size": 1}, timeout=90)
    t = d["hits"]["total"]
    return t if isinstance(t, int) else t.get("value", 0)


def _page(q, page):
    return http.get_json(API, params={"q": q, "type": "publication", "size": SIZE, "page": page, "sort": "oldest"}, timeout=90)


def _ranges(start, end):
    """Yield (start, end) date ranges whose hit count fits under the 10,000 cap, newest year first."""
    q = "%s AND publication_date:[%s TO %s]" % (QUERY, start, end)
    if start == end or _count(q) <= CAP:
        yield start, end
        return
    a = datetime.date.fromisoformat(start)
    b = datetime.date.fromisoformat(end)
    mid = a + (b - a) // 2
    # newest half first so the sample comes from recent records
    yield from _ranges((mid + datetime.timedelta(days=1)).isoformat(), end)
    yield from _ranges(start, mid.isoformat())


def _harvest_range(rdir, start, end, budget):
    """Write one partition to rdir/<start>_<end>.jsonl (atomic, so reruns skip finished partitions)."""
    dest = rdir / ("%s_%s.jsonl" % (start, end))
    if dest.exists():
        return sum(1 for _ in open(dest, encoding="utf-8"))
    q = "%s AND publication_date:[%s TO %s]" % (QUERY, start, end)
    tmp = dest.with_suffix(".part")
    n = 0
    with open(tmp, "w", encoding="utf-8") as fh:
        page = 1
        while page * SIZE <= CAP + SIZE:
            hits = _page(q, page)["hits"]["hits"]
            for h in hits:
                fh.write(json.dumps(h, ensure_ascii=False) + "\n")
                n += 1
            if len(hits) < SIZE or (budget is not None and n >= budget):
                break
            page += 1
    tmp.rename(dest)
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rdir = out_dir / "records"
    rdir.mkdir(exist_ok=True)
    this_year = datetime.date.today().year
    n = 0
    for y in range(this_year, 1989, -1):
        done = False
        for start, end in _ranges("%d-01-01" % y, "%d-12-31" % y):
            n += _harvest_range(rdir, start, end, None if limit is None else max(limit - n, 1))
            if limit is not None and n >= limit:
                done = True
                break
        if done:
            break
    files = [str(p) for p in sorted(rdir.glob("*.jsonl"))]
    pdfs = []
    for f in sorted(rdir.glob("*.jsonl"), reverse=True):
        for line in open(f, encoding="utf-8"):
            h = json.loads(line)
            for fl in h.get("files", []) or []:
                if fl.get("key", "").lower().endswith(".pdf"):
                    pdfs.append((h["id"], fl["key"], fl["links"]["self"], fl.get("size", 0)))
                    break
    want = min(3, limit) if limit is not None else (0 if os.environ.get("OFD_SKIP_FULLTEXT") else len(pdfs))
    got = 0
    for rid, key, url, size in pdfs:
        if got >= want:
            break
        if size and size > 60_000_000:
            continue
        dest = out_dir / "files" / ("%s-%s" % (rid, re.sub(r"[^A-Za-z0-9._-]+", "_", key))[:150])
        if not dest.exists():
            try:
                http.download(url, str(dest))
            except http.FetchError:
                continue
        files.append(str(dest))
        got += 1
    return {"files": files, "records": n, "notes": "%d PDFs downloaded" % got}

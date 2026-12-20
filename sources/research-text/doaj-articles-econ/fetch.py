"""Fetch doaj-articles-econ: DOAJ article-level metadata and abstracts in economics, finance, business and law.

Source: DOAJ search API (https://doaj.org/api/search/articles/<query>), keyless. Selection = Library of Congress subject
terms: Economic theory. Demography; Economic history and conditions; Industries. Land use. Labor; Commerce; Finance;
Public finance; Business; Law. The API refuses paging past 10,000 hits, so each term is split by publication year,
and by created_date ranges (recursive halving) where a term-year still exceeds 10,000 (Law and Business do).
  articles.jsonl    one DOAJ article per line (title, abstract, authors, keywords, DOI, journal, full-text URL, licence)
fetch(out_dir, limit=None)
  limit=N    -> sample: first N articles of the first term, newest year partition
  limit=None -> every term x every year 1960..current (resumable per partition: finished partitions are skipped)
"""

import datetime
import json
import urllib.parse
from pathlib import Path

from ofd import http

API = "https://doaj.org/api/search/articles/"
TERMS = [
    "Economic theory. Demography",
    "Economic history and conditions",
    "Industries. Land use. Labor",
    "Commerce",
    "Finance",
    "Public finance",
    "Business",
    "Law",
]
SIZE = 100


CAP = 10000  # the API refuses paging past 10,000 hits per query


def _query(term, year, lo=None, hi=None):
    q = 'bibjson.subject.term:"%s" AND bibjson.year:%d' % (term, year)
    if lo:
        q += " AND created_date:[%s TO %s]" % (lo, hi)
    return q


def _count(q):
    return http.get_json(API + urllib.parse.quote(q, safe=""), params={"pageSize": 1}, timeout=90).get("total", 0)


def _splits(term, year, lo=None, hi=None):
    """Yield (lo, hi) created_date ranges (or (None, None) for the whole year) that each hold <= 10,000 hits."""
    q = _query(term, year, lo, hi)
    total = _count(q)
    if total == 0:
        return
    if total <= CAP:
        yield lo, hi
        return
    a = datetime.date.fromisoformat(lo) if lo else datetime.date(2000, 1, 1)
    b = datetime.date.fromisoformat(hi) if hi else datetime.date.today() + datetime.timedelta(days=1)
    if a >= b:
        yield lo, hi  # a single day over the cap: take what the API allows
        return
    mid = a + (b - a) // 2
    yield from _splits(term, year, (mid + datetime.timedelta(days=1)).isoformat(), b.isoformat())
    yield from _splits(term, year, a.isoformat(), mid.isoformat())


def _rows(term, year, lo, hi, budget):
    rows = []
    page = 1
    url = API + urllib.parse.quote(_query(term, year, lo, hi), safe="")
    while page <= CAP // SIZE:
        d = http.get_json(url, params={"pageSize": SIZE, "page": page, "sort": "created_date:asc"}, timeout=90)
        res = d.get("results", [])
        rows += res
        if len(res) < SIZE or (budget is not None and len(rows) >= budget):
            break
        page += 1
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = datetime.date.today().year
    n = 0
    files = []
    for term in TERMS:
        for year in range(this_year, 1959, -1):
            base = "%s-%d" % (term.split(".")[0].replace(" ", "_"), year)
            done = out_dir / (base + ".done")  # marks a fully harvested term-year partition
            if limit is None and done.exists():
                files += [str(p) for p in sorted(out_dir.glob(base + "*.jsonl"))]
                continue
            for lo, hi in _splits(term, year):
                part = out_dir / ((base + "_%s_%s.jsonl" % (lo, hi)) if lo else (base + ".jsonl"))
                if part.exists() and limit is None:
                    files.append(str(part))
                    continue
                rows = _rows(term, year, lo, hi, None if limit is None else max(limit - n, 1))
                if rows:
                    tmp = part.with_name(part.name + ".tmp")
                    with open(tmp, "w", encoding="utf-8") as fh:
                        for r in rows:
                            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    tmp.rename(part)
                    files.append(str(part))
                    n += len(rows)
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "sample from first term, newest years"}
            if limit is None:
                done.write_text("ok")
    return {"files": files, "records": n, "notes": "all terms x years"}

"""Fetch sec-edgar-full-text-search: metadata of every EDGAR filing document hit by the full-text search index (2001-present).

The efts.sec.gov search backend (the one behind https://www.sec.gov/edgar/search/) returns Elasticsearch JSON:
  GET https://efts.sec.gov/LATEST/search-index?q=<query>&dateRange=custom&startdt=YYYY-MM-DD&enddt=YYYY-MM-DD
        &forms=10-K,8-K&from=<offset>
Each hit has _id "<accession>:<document file name>" and _source {ciks, display_names, adsh, form, root_forms,
file_type, file_description, file_date, period_ending, sics, biz_locations, inc_states, file_num, film_num}.
A query returns at most 10,000 hits and up to 100 per page (offset `from`), so the full run partitions by day (and splits
a day by form when a day exceeds 10,000). The hit text itself is not returned; the document is fetched from
Archives/edgar/data/<cik>/<accession-nodash>/<file name>. A keyword query is therefore both a search and a way to
enumerate filing documents by phrase. The search UI documents this as an undocumented but stable interface.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N hits for the phrase "going concern" in 10-K filings of the last 30 days
  limit=None -> every hit for QUERY (default: empty query = every document) day by day from 2001-01-01, one jsonl per day
                (resumable). Change QUERY to harvest a phrase corpus.

Needs OFD_CONTACT in .env (efts.sec.gov is sec.gov). Keep well under 10 requests/second.
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://efts.sec.gov/LATEST/search-index"
QUERY = ""  # empty = match everything
FIRST_DAY = dt.date(2001, 1, 1)
PAGE = 100
CAP = 10000


def _search(q, day_from, day_to, forms=None, offset=0):
    params = {"q": q, "dateRange": "custom", "startdt": day_from.isoformat(), "enddt": day_to.isoformat(), "from": offset}
    if forms:
        params["forms"] = forms
    return http.get_json(API, params=params)


def _harvest(q, day_from, day_to, forms, fh, limit=None):
    n, offset = 0, 0
    first = None
    while True:
        data = _search(q, day_from, day_to, forms, offset)
        first = first or data
        hits = (data.get("hits") or {}).get("hits") or []
        total = ((data.get("hits") or {}).get("total") or {}).get("value", 0)
        for h in hits:
            fh.write(json.dumps({"id": h.get("_id"), **(h.get("_source") or {})}, ensure_ascii=False) + "\n")
            n += 1
            if limit is not None and n >= limit:
                return n, total, first
        offset += PAGE
        if not hits or offset >= min(total, CAP):
            return n, total, first


def _form_buckets(first):
    """Form types present in a result set, from the search response's form_filter aggregation (if the API returns it)."""
    try:
        return [b["key"] for b in first["aggregations"]["form_filter"]["buckets"]]
    except (KeyError, TypeError):
        return []


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    if limit is not None:
        dest = out_dir / "going-concern-10k-sample.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            n, total, _ = _harvest('"going concern"', today - dt.timedelta(days=30), today, "10-K", fh, limit)
        return {"files": [str(dest)], "records": n, "notes": "%d total hits in window; sample took %d" % (total, n)}
    files, n_all, day = [], 0, today
    while day >= FIRST_DAY:
        dest = out_dir / str(day.year) / ("%s.jsonl" % day.isoformat())
        if not dest.exists() and day.weekday() < 5:
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".part")
            overflow = []
            with open(tmp, "w", encoding="utf-8") as fh:
                n, total, first = _harvest(QUERY, day, day, None, fh)
                if total >= CAP:  # the API caps a query at 10,000 hits (total reports exactly 10000): split by form
                    forms = _form_buckets(first)
                    # restart the day's file so documents are not written twice
                    fh.seek(0)
                    fh.truncate()
                    n = 0
                    for form in forms:
                        k, ftotal, _ = _harvest(QUERY, day, day, form, fh)
                        n += k
                        if ftotal >= CAP:
                            overflow.append(form)
                    if not forms:
                        overflow.append("*")
            tmp.replace(dest)
            n_all += n
            if overflow:
                with open(dest.with_suffix(".overflow.txt"), "w") as fh:
                    fh.write("hit the 10,000 cap for forms %s; partition further (e.g. by query terms)\n" % ",".join(overflow))
        if dest.exists():
            files.append(str(dest))
        day -= dt.timedelta(days=1)
    return {"files": files[:20], "records": n_all, "notes": "daily partitions; see *.overflow.txt for days over the 10k cap"}

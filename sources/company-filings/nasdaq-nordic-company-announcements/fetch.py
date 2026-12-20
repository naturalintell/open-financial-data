"""Fetch nasdaq-nordic-company-announcements: Nasdaq Nordic and Baltic company news (regulated disclosures).

Backend of https://view.news.eu.nasdaq.com / the Nasdaq Nordic news search (keyless JSON, JSONP optional):
  GET https://api.news.eu.nasdaq.com/news/query.action?globalGroup=exchangeNotice&globalName=NordicAllMarkets
      &displayLanguage=en&timeZone=CET&dateMask=yyyy-MM-dd+HH%3Amm%3Ass&dir=DESC&limit=200&start=N[&company=NAME]
Observed limits: limit is capped at 200 per request; the unfiltered feed is only paged to start of about 10,000
(roughly the last three months); date filter parameters are ignored. Deeper history is reached per company with
the company= filter (about 1,000-4,000 items per issuer). The full run therefore:
  1. pages the global feed to its depth to collect issuer names,
  2. pages each issuer's history with company=NAME until empty,
  3. optionally downloads each notice's HTML (messageUrl) into messages/.
Each item: disclosureId, headline, company, market, cnsCategory, published, attachment[] (PDF urls), messageUrl.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest notices (metadata) and the HTML of the first 5
  limit=None -> every issuer found, metadata in meta/<company>.jsonl (resumable: finished issuers skipped);
                notice HTML in messages/ when FETCH_MESSAGES is True
"""

import json
import re
from pathlib import Path

from ofd import http

API = "https://api.news.eu.nasdaq.com/news/query.action"
BASE = {
    "globalGroup": "exchangeNotice",
    "globalName": "NordicAllMarkets",
    "displayLanguage": "en",
    "timeZone": "CET",
    "dateMask": "yyyy-MM-dd HH:mm:ss",
    "dir": "DESC",
}
PAGE = 200
GLOBAL_DEPTH = 9800  # largest start value the unfiltered feed accepts
FETCH_MESSAGES = True
SAMPLE_MESSAGES = 5


def _query(start, company=None, limit=PAGE):
    params = dict(BASE, limit=limit, start=start)
    if company:
        params["company"] = company
    txt = http.get_text(API, params=params)
    data = json.loads(txt[txt.index("{") : txt.rindex("}") + 1])
    return (data.get("results") or {}).get("item") or []


def _safe(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:80]


def _message(item, out_dir):
    url = item.get("messageUrl")
    if not url:
        return None
    dest = out_dir / "messages" / ("%s.html" % item["disclosureId"])
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            http.download(url, dest, resume=False)
        except http.FetchError as e:
            if e.status not in (403, 404):
                raise
            return None
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        items = _query(0, limit=min(limit, PAGE))
        dest = out_dir / "meta" / "latest.jsonl"
        dest.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
        files.append(str(dest))
        for it in items[:SAMPLE_MESSAGES]:
            m = _message(it, out_dir)
            if m:
                files.append(m)
        return {"files": files, "records": len(items), "notes": "newest %d notices, %d html" % (len(items), len(files) - 1)}

    # 1. issuer names from the global feed
    companies, start = {}, 0
    while start <= GLOBAL_DEPTH:
        items = _query(start)
        if not items:
            break
        for it in items:
            companies.setdefault(it.get("company"), 0)
        start += PAGE
    # 2. per-issuer history
    for name in sorted(c for c in companies if c):
        dest = out_dir / "meta" / (_safe(name) + ".jsonl")
        if dest.exists():
            files.append(str(dest))
            continue
        rows, start = [], 0
        while True:
            try:
                items = _query(start, company=name)
            except http.FetchError as e:
                if e.status == 400:  # past the depth limit for this issuer
                    break
                raise
            if not items:
                break
            rows.extend(items)
            if len(items) < PAGE:
                break
            start += PAGE
        # company= is a substring filter: keep only exact issuer matches to avoid duplicates across files
        rows = [r for r in rows if r.get("company") == name]
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
        if FETCH_MESSAGES:
            for r in rows:
                _message(r, out_dir)
    return {"files": files[:20], "records": n, "notes": "%d issuers" % len(companies)}

"""Fetch uk-companies-house-api: Companies House REST API (api.company-information.service.gov.uk).

Needs a free REST API key (COMPANIES_HOUSE_API_KEY), sent as HTTP Basic auth with the key as username and
an empty password. Limit: 600 requests per 5 minutes per key.

Plan: enumerate companies with /advanced-search/companies by incorporation-date window (newest first), then
for each company number save the profile, officers, charges, insolvency and filing history as JSON lines:
  profile.jsonl, officers.jsonl, filing_history.jsonl, charges.jsonl (one line per company, raw API body)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N companies incorporated in the latest 30 days
  limit=None -> every company found by walking one-day incorporation windows back to 1844 (resumable via done.txt)
"""

import base64
import datetime as dt
import json
import time
from pathlib import Path

from ofd import config, http

API = "https://api.company-information.service.gov.uk"


def _hdr():
    key = config.require(
        "COMPANIES_HOUSE_API_KEY",
        "Free key: register at https://developer.company-information.service.gov.uk/ , create an application, "
        "add a REST key, then put COMPANIES_HOUSE_API_KEY=<key> in .env",
    )
    return {"Authorization": "Basic " + base64.b64encode((key + ":").encode()).decode()}


def _get(path, params=None, hdr=None):
    time.sleep(0.55)  # key limit is 600 requests per 5 minutes (2 per second); the shared 0.2 s throttle is too fast
    try:
        return http.get_json(API + path, params=params, headers=hdr)
    except http.FetchError as e:
        if e.status == 404:
            return None
        raise


def _window_companies(hdr, start, end, cap):
    found, idx = [], 0
    while len(found) < cap:
        d = _get(
            "/advanced-search/companies",
            {"incorporated_from": start.isoformat(), "incorporated_to": end.isoformat(), "size": 5000, "start_index": idx},
            hdr,
        )
        items = (d or {}).get("items") or []
        found += [i["company_number"] for i in items]
        if len(items) < 5000:
            break
        idx += 5000
    return found[:cap]


def fetch(out_dir, limit=None):
    hdr = _hdr()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    done_f = out_dir / "done.txt"
    done = set(done_f.read_text().split()) if done_f.exists() else set()
    outs = {k: open(out_dir / (k + ".jsonl"), "a", encoding="utf-8") for k in ("profile", "officers", "filing_history", "charges")}
    n = 0
    end = dt.date.today()
    floor = dt.date(1844, 1, 1)
    span = 29 if limit else 0  # full run: one incorporation day per search (start == end), well under the search result cap
    try:
        while end > floor and (limit is None or n < limit):
            start = max(end - dt.timedelta(days=span), floor)
            for num in _window_companies(hdr, start, end, limit or 10**9):
                if num in done:
                    continue
                for key, path in (
                    ("profile", "/company/%s"),
                    ("officers", "/company/%s/officers"),
                    ("filing_history", "/company/%s/filing-history"),
                    ("charges", "/company/%s/charges"),
                ):
                    body = _get(path % num, {"items_per_page": 100} if key != "profile" else None, hdr)
                    outs[key].write(json.dumps({"company_number": num, "body": body}, ensure_ascii=False) + "\n")
                done.add(num)
                done_f.open("a").write(num + "\n")
                n += 1
                if limit is not None and n >= limit:
                    break
            end = start - dt.timedelta(days=1)
    finally:
        for f in outs.values():
            f.close()
    return {"files": [str(out_dir / (k + ".jsonl")) for k in outs], "records": n, "notes": "%d companies" % n}

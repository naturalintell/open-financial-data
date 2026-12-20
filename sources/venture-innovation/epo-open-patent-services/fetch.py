"""Fetch epo-open-patent-services: worldwide bibliographic patent data (DOCDB) from the EPO's Open Patent
Services (OPS) 3.2 REST API.

Auth: OAuth2 client credentials. POST https://ops.epo.org/3.2/auth/accesstoken with
  Authorization: Basic base64(consumer_key:consumer_secret), body grant_type=client_credentials
-> {"access_token": ..., "expires_in": 1199}; then send Authorization: Bearer <token>.
Search: GET https://ops.epo.org/3.2/rest-services/published-data/search/biblio?q=<CQL>&Range=1-100
  (max 100 records per call, max 2,000 hits per query, so slice by publication day and authority).
Free tier ("non-paying"): 4 GB per calendar week; this fetcher keeps a byte log and pauses at 3.5 GB.

Needs EPO_OPS_KEY and EPO_OPS_SECRET in .env (free OPS registration, see source.json manual_setup).
OPS terms forbid republishing the raw data as such, so keep the output private.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N bibliographic records of EP publications on one recent weekday
  limit=None -> every publication day from 1978-12-20 forward for each authority in AUTHORITIES, newest
                first, one JSONL per day and authority, resumable; stops when the weekly byte budget is hit
"""

import base64
import datetime as dt
import json
import time
from pathlib import Path

from ofd import config, http

BASE = "https://ops.epo.org/3.2/"
AUTHORITIES = ["EP", "WO", "US", "GB", "DE", "FR", "JP", "CN", "KR"]
BUDGET_BYTES = int(3.5e9)  # stay below the 4 GB/week free threshold
FIRST_DAY = dt.date(1978, 12, 20)
PAGE = 100


class _Auth:
    def __init__(self):
        self.key = config.require("EPO_OPS_KEY", "Free OPS consumer key: https://developers.epo.org/ (register, then My Apps)")
        self.secret = config.require("EPO_OPS_SECRET", "Free OPS consumer secret: https://developers.epo.org/ (My Apps)")
        self.token, self.expires = None, 0

    def header(self):
        if not self.token or time.time() > self.expires - 60:
            basic = base64.b64encode(("%s:%s" % (self.key, self.secret)).encode()).decode()
            r = http.request(
                BASE + "auth/accesstoken", data={"grant_type": "client_credentials"}, headers={"Authorization": "Basic " + basic}
            ).json()
            self.token = r["access_token"]
            self.expires = time.time() + int(r.get("expires_in", 1000))
        return {"Authorization": "Bearer " + self.token, "Accept": "application/json"}


def _search(auth, cql, start, end):
    r = http.get(
        BASE + "rest-services/published-data/search/biblio", params={"q": cql, "Range": "%d-%d" % (start, end)}, headers=auth.header()
    )
    return r.content, r.json()


def _hits(doc):
    ws = doc["ops:world-patent-data"]["ops:biblio-search"]
    return int(ws["@total-result-count"]), ws


def _day_docs(auth, day, authority):
    cql = "pd=%s and pn=%s" % (day.strftime("%Y%m%d"), authority)
    out, size, start = [], 0, 1
    while True:
        try:
            raw, doc = _search(auth, cql, start, start + PAGE - 1)
        except http.FetchError as e:
            if e.status == 404:  # OPS answers 404 when a query has no hits
                return out, size
            raise
        total, ws = _hits(doc)
        size += len(raw)
        out.append(raw.decode("utf-8", errors="replace"))
        start += PAGE
        if start > min(total, 2000):
            return out, size


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    auth = _Auth()
    if limit is not None:
        day = dt.date.today() - dt.timedelta(days=14)
        while day.weekday() != 2:  # EP publishes on Wednesdays
            day -= dt.timedelta(days=1)
        cql = "pd=%s and pn=EP" % day.strftime("%Y%m%d")
        raw, doc = _search(auth, cql, 1, max(1, min(limit, PAGE)))
        dest = out_dir / ("EP_%s_biblio.json" % day.strftime("%Y%m%d"))
        dest.write_bytes(raw)
        total, _ = _hits(doc)
        return {"files": [str(dest)], "records": min(limit, total), "notes": "EP publications of %s, %d hits in total" % (day, total)}
    log_file = out_dir / "_downloads.json"
    log = json.loads(log_file.read_text()) if log_file.exists() else []
    files, n = [], 0
    day = dt.date.today()
    while day >= FIRST_DAY:
        for au in AUTHORITIES:
            dest = out_dir / au / ("%s.jsonl" % day.strftime("%Y%m%d"))
            if dest.exists():
                continue
            week_ago = time.time() - 7 * 86400
            if sum(b for t, b in log if t >= week_ago) > BUDGET_BYTES:
                log_file.write_text(json.dumps(log))
                return {"files": files[:20], "records": n, "notes": "paused at weekly OPS budget on %s; rerun next week" % day}
            pages, size = _day_docs(auth, day, au)
            log.append((time.time(), size))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("\n".join(p.replace("\n", " ") for p in pages) + "\n", encoding="utf-8")
            files.append(str(dest))
            n += len(pages)
        day -= dt.timedelta(days=1)
    log_file.write_text(json.dumps(log))
    return {"files": files[:20], "records": n, "notes": "%d day files" % len(files)}

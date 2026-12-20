"""Fetch uk-contracts-finder-find-a-tender: UK public procurement notices as OCDS release packages.

Two keyless OCDS APIs run by the Cabinet Office:
  Contracts Finder  https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search
                    ?publishedFrom=YYYY-MM-DD&publishedTo=YYYY-MM-DD&limit=100  (follow links.next cursor;
                    publishedTo must be a later day than publishedFrom, the window is [from, to))
                    below-threshold and central-government notices, from 2014-ish
  Find a Tender     https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages
                    ?updatedFrom=YYYY-MM-DDT00:00:00&updatedTo=...&limit=100 (follow links.next)
                    above-threshold notices, from 2021-01 (replaced OJEU/TED for the UK)

  limit=N    -> sample mode: the newest day with data in each service, first N releases of each
  limit=None -> one JSONL.gz-free file per day per service in ocds/<service>/YYYY-MM-DD.json
                (release packages concatenated as JSON lines), going back to the service start;
                resumable by skipping existing day files
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

CF = "https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search"
FTS = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
OFD_START = dt.date(2015, 1, 1)
FTS_START = dt.date(2021, 1, 1)


def _day(service, day, cap=None):
    """All releases for one day. Returns a list of release dicts (full packages' releases)."""
    if service == "cf":
        url, params = CF, {"publishedFrom": day.isoformat(), "publishedTo": (day + dt.timedelta(days=1)).isoformat(), "limit": 100}
    else:
        url, params = FTS, {"updatedFrom": day.isoformat() + "T00:00:00", "updatedTo": day.isoformat() + "T23:59:59", "limit": 100}
    out, pkg_meta = [], None
    while url:
        d = http.get_json(url, params=params, retries=3)
        params = None
        pkg_meta = pkg_meta or {k: d.get(k) for k in ("publisher", "license", "version")}
        out.extend(d.get("releases") or [])
        if cap is not None and len(out) >= cap:
            return out[:cap]
        url = (d.get("links") or {}).get("next")
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, total = [], 0
    for service, start in (("cf", OFD_START), ("fts", FTS_START)):
        d = out_dir / service
        d.mkdir(parents=True, exist_ok=True)
        day = dt.date.today()
        got = 0
        while day >= start:
            dest = d / (day.isoformat() + ".jsonl")
            if limit is None and dest.exists():
                files.append(str(dest))
                day -= dt.timedelta(days=1)
                continue
            rel = _day(service, day, cap=limit)
            if not rel and limit is None:
                dest.write_text("", encoding="utf-8")  # empty marker so weekends and holidays are not re-requested on resume
            if rel:
                dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rel), encoding="utf-8")
                files.append(str(dest))
                got += len(rel)
                total += len(rel)
            if limit is not None and got:
                break
            day -= dt.timedelta(days=1)
    return {"files": files, "records": total, "notes": "%d release records in %d day files" % (total, len(files))}

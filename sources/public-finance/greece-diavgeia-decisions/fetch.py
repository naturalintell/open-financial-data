"""Fetch greece-diavgeia-decisions: Diavgeia (Transparency Programme), every decision of Greek public bodies since 2010-10.

Open API, no key, no registration:
  Search   https://diavgeia.gov.gr/opendata/search?from_issue_date=YYYY-MM-DD&to_issue_date=YYYY-MM-DD&page=N&size=500
           -> {"decisions": [...], "info": {"total": N}} with ADA (unique id), subject, decisionTypeId, organizationId,
           extraFieldValues (amounts, CPV, contract type), documentUrl and documentChecksum
  Document https://diavgeia.gov.gr/doc/<ADA> (the signed PDF of the decision; ADA contains Greek letters and must be
           percent-encoded)

Search is windowed by issue date (one day at a time, up to ~35 pages of 500 on a busy day; the API caps one query at 10,000 results, so a day with
more decisions is split by decisionTypeId).

Output: diavgeia/<YYYY>/<YYYY-MM-DD>/<ADA>.json (the search record) and <ADA>.pdf (the decision document; save_pdf=True).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest decisions of the last published day (record plus PDF)
  limit=None -> every day from today back to 2010-10-01, records only, then PDFs (resumable: existing files skipped). The PDF
                phase is about 35 million requests and is the expensive part; metadata alone is about 75,000 search pages.
"""

import datetime as dt
import json
import urllib.parse
from pathlib import Path

from ofd import http

SEARCH = "https://diavgeia.gov.gr/opendata/search"
START = dt.date(2010, 10, 1)


def _search(day, page, size=500, dtype=None, org=None):
    params = {"from_issue_date": day.isoformat(), "to_issue_date": (day + dt.timedelta(days=1)).isoformat(), "page": page, "size": size}
    if dtype:
        params["type"] = dtype
    if org:
        params["org"] = org
    return http.get_json(SEARCH, params=params, timeout=120)


def _pages(day, dtype=None, cap=None, org=None):
    page = 0
    while True:
        d = _search(day, page, dtype=dtype, org=org)
        recs = d.get("decisions", [])
        for r in recs:
            yield r
        page += 1
        if not recs or page * 500 >= d["info"]["total"] or page * 500 >= 10000:
            return
        if cap and page * 500 >= cap:
            return


def _day_decisions(day, cap=None):
    """Every decision issued on `day`. The API caps one query at 10,000 results, so a busy day is split by decisionTypeId."""
    first = _search(day, 0, size=1)
    if first["info"]["total"] < 9500 or cap:
        yield from _pages(day, cap=cap)
        return
    for t in http.get_json("https://diavgeia.gov.gr/opendata/types.json")["decisionTypes"]:
        if _search(day, 0, size=1, dtype=t["uid"])["info"]["total"] < 9500:
            yield from _pages(day, dtype=t["uid"])
            continue
        # one type on one day still over the 10,000 cap (payment orders on a peak day): split by issuing organisation
        for o in http.get_json("https://diavgeia.gov.gr/opendata/organizations.json")["organizations"]:
            yield from _pages(day, dtype=t["uid"], org=o["uid"])


def fetch(out_dir, limit=None, save_pdf=True):
    out_dir = Path(out_dir)
    files, n, nbytes = [], 0, 0
    day = dt.date.today()
    while day >= START:
        for r in _day_decisions(day, cap=limit):
            if limit is not None and n >= limit:
                break
            ada = r["ada"]
            sub = out_dir / "diavgeia" / str(day.year) / day.isoformat()
            rec = sub / (ada + ".json")
            if not rec.exists():
                sub.mkdir(parents=True, exist_ok=True)
                rec.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            if save_pdf and r.get("documentUrl"):
                pdf = sub / (ada + ".pdf")
                if not pdf.exists():
                    try:
                        http.download(urllib.parse.quote(r["documentUrl"], safe=":/"), pdf)
                    except http.FetchError as e:
                        if e.status not in (403, 404):
                            raise
                if pdf.exists():
                    nbytes += pdf.stat().st_size
            n += 1
            if len(files) < 20:
                files.append(str(rec))
        if limit is not None and n >= limit:
            break
        day -= dt.timedelta(days=1)
    return {"files": files, "records": n, "notes": "%d decisions (JSON record + PDF), %.1f MB of PDFs" % (n, nbytes / 1e6)}

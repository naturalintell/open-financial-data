"""Fetch ireland-lobbying-register: Ireland Register of Lobbying (lobbying.ie), published returns.

The lobbying.ie single-page search app calls a public JSON API at https://api.lobbying.ie/api/ :
  SubmitPeriod/Get   the reporting periods (every four months since 2015)
  Search?...&period=<id>&currentPage=<n>&pageSize=<m>   published returns: lobbyist, client, subject matter,
                     policy area, intended result, designated public officials (DPOs) lobbied, activity type
  SubjectMatter, SubjectMatterArea, PublicBody, JobTitle   lookup lists
All Search parameters must be present (empty is fine) or the gateway answers 404.

Layout: lookups/<name>.json, returns/period-<id>/page-NNNNN.json

fetch(out_dir, limit=None)
  limit=N    -> sample: N returns of the newest period that has returns
  limit=None -> every period, 100 returns per page, resumable per page file
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.lobbying.ie/api/"
PAGE = 100


def _search(period, page, size):
    params = {
        "queryText": "",
        "subjectMatters": "",
        "subjectMatterAreas": "",
        "publicBodys": "",
        "jobTitles": "",
        "returnDateFrom": "",
        "returnDateTo": "",
        "period": period,
        "dpo": "",
        "client": "",
        "responsible": "",
        "lobbyist": "",
        "lobbyistId": "",
        "currentPage": page + 1,
        "pageSize": size,
    }  # the API is 1-based (0 and 1 return the same page)
    return http.get_json(API + "Search", params=params, timeout=120)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "lookups").mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name, ep in (
        ("periods", "SubmitPeriod/Get"),
        ("subject_matter", "SubjectMatter"),
        ("subject_matter_area", "SubjectMatterArea"),
        ("public_body", "PublicBody"),
        ("job_title", "JobTitle"),
    ):
        dest = out_dir / "lookups" / (name + ".json")
        if not dest.exists():
            dest.write_text(json.dumps(http.get_json(API + ep), ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
    periods = sorted(json.loads((out_dir / "lookups" / "periods.json").read_text(encoding="utf-8")), key=lambda p: -p["PeriodId"])
    for p in periods:
        pid = p["PeriodId"]
        d = out_dir / "returns" / ("period-%d" % pid)
        page = 0
        while True:
            dest = d / ("page-%05d.json" % page)
            size = PAGE if limit is None else limit
            if dest.exists():
                data = json.loads(dest.read_text(encoding="utf-8"))
            else:
                data = _search(pid, page, size)
                if not data.get("Data"):
                    break
                d.mkdir(parents=True, exist_ok=True)
                dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            total += len(data["Data"])
            if limit is not None or (page + 1) * size >= data["Total"]:
                break
            page += 1
        if limit is not None and total:
            break
    return {"files": files, "records": total, "notes": "returns (lobbying activity reports) fetched"}

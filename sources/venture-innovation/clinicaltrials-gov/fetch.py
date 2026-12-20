"""Fetch clinicaltrials-gov: every study registered on ClinicalTrials.gov via the keyless API v2.

GET https://clinicaltrials.gov/api/v2/studies?pageSize=1000&pageToken=...  (full study records as JSON).
A single bulk zip also exists (https://clinicaltrials.gov/api/v2/studies/download?format=json.zip)
and is listed in the source notes; the paged API is used so that sample and full runs share code.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first page(s) until about N studies
  limit=None -> all pages (about 620 requests); page files are written as they arrive and the next
                pageToken is stored in _next_token.txt, so an interrupted run resumes where it stopped
"""

import json
from pathlib import Path

from ofd import http

API = "https://clinicaltrials.gov/api/v2/studies"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tok_file = out_dir / "_next_token.txt"
    done_file = out_dir / "_complete"
    if limit is None and done_file.exists():
        return {"files": [str(p) for p in sorted(out_dir.glob("studies_*.jsonl"))][:20], "records": 0, "notes": "already complete"}
    token = tok_file.read_text().strip() if (limit is None and tok_file.exists()) else None
    page = len(list(out_dir.glob("studies_*.jsonl"))) if limit is None else 0
    page_size = 1000 if limit is None else min(1000, max(1, limit))
    files, n = [], 0
    while True:
        params = {"pageSize": page_size, "format": "json"}
        if token:
            params["pageToken"] = token
        data = http.get_json(API, params=params)
        studies = data.get("studies") or []
        page += 1
        dest = out_dir / ("studies_%05d.jsonl" % page)
        dest.write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in studies), encoding="utf-8")
        files.append(str(dest))
        n += len(studies)
        token = data.get("nextPageToken")
        if limit is not None:
            break
        if token:
            tok_file.write_text(token)
        else:
            done_file.write_text("ok")
            break
    return {"files": files[:20], "records": n, "notes": "%d page(s)" % len(files)}

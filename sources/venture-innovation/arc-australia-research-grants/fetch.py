"""Fetch arc-australia-research-grants: Australian Research Council grants (NCGP data portal API, JSON:API).

  GET https://dataportal.arc.gov.au/NCGP/API/grants?page[number]=N&page[size]=250
  -> data[].attributes: code, scheme-name, funding-commencement-year, scheme-information, current-admin-organisation,
     grant-summary, lead-investigator, current-funding-amount, announced-funding-amount, grant-status,
     primary-field-of-research, anticipated-end-date, investigators, national-interest-test-statement ...
About 35,000 grants (Discovery, Linkage incl. industry partners, Future Fellowships, ITRP, Centres of Excellence).
Page sizes above ~250 time out on the server side; 250 is reliable.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N grants (one page request of size N, at most 250)
  limit=None -> every page, one JSONL file per 250 grants, resumable (existing page files skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://dataportal.arc.gov.au/NCGP/API/grants"
PAGE = 250


def _page(n, size):
    return http.get_json(API, params={"page[number]": n, "page[size]": size}, timeout=90)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "grants").mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    if limit is not None:
        d = _page(1, min(limit, PAGE))
        dest = out_dir / "grants" / "page-00001.jsonl"
        dest.write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in d["data"]), encoding="utf-8")
        return {
            "files": [str(dest)],
            "records": len(d["data"]),
            "notes": "sample of %d grants; portal total %s" % (len(d["data"]), d["meta"].get("total-size")),
        }
    total_pages = None
    n = 1
    while total_pages is None or n <= total_pages:
        dest = out_dir / "grants" / ("page-%05d.jsonl" % n)
        if not dest.exists():
            d = _page(n, PAGE)
            total_pages = d["meta"]["total-pages"]
            dest.write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in d["data"]), encoding="utf-8")
            records += len(d["data"])
        elif total_pages is None:
            total_pages = int(json.loads(http.get_text(API, params={"page[number]": 1, "page[size]": PAGE}))["meta"]["total-pages"])
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": records, "notes": "%d page files" % len(files)}

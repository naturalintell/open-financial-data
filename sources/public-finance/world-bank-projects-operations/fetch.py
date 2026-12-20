"""Fetch world-bank-projects-operations: World Bank Projects & Operations (Projects API v2).

~22.7k lending and grant projects since 1947: id (P-number), country code, borrower, sectors, themes,
commitment amounts (IBRD/IDA/grants), board approval and closing dates, status, development objective
text, and links to the project documents. Team-lead names/emails are not requested.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N projects (newest approvals first)
  limit=None -> every project in pages of 500 -> projects/page-<offset>.jsonl (resumable: existing pages skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://search.worldbank.org/api/v2/projects"
FL = ",".join(
    """id,project_name,countrycode,countryname,regionname,status,projectstatusdisplay,lendinginstr,lendinginstrtype,
prodline,borrower,impagency,implementingname,boardapprovaldate,closingdate,approvalfy,totalcommamt,curr_total_commitment,
ibrdcommamt,idacommamt,grant_usd_amt,lendprojectcost,sector,mjsector,theme,mjtheme,pdo,projectfinancialtype,financier1,
cancellations,envassesmentcategorycode,loanid,rel_loan_ids,projectdocs,url,keywords,source,last_stage_reached_name,
overall_currentrating,outcome""".replace("\n", "").split(",")
)
PAGE = 500


def _get(offset, rows):
    return http.get_json(
        API, params={"format": "json", "fl": FL, "rows": rows, "os": offset, "srt": "boardapprovaldate", "order": "desc"}, timeout=120
    )


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir) / "projects"
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, offset, total = [], 0, 0, None
    while total is None or offset < total:
        rows = PAGE if limit is None else min(PAGE, limit - n)
        if rows <= 0:
            break
        dest = out_dir / ("page-%06d.jsonl" % offset)
        if dest.exists() and limit is None:
            got = sum(1 for _ in open(dest, encoding="utf-8"))
            total = total or 10**9
        else:
            d = _get(offset, rows)
            total = int(d["total"])
            recs = list(d.get("projects", {}).values())
            if not recs:
                break
            dest.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            got = len(recs)
        files.append(str(dest))
        n += got
        offset += got
        if got == 0:
            break
    return {"files": files, "records": n, "notes": "total reported by API: %s" % total}

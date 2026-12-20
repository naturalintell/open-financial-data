"""Fetch federal-register: every Federal Register issue, full text plus document metadata.

For each publication day, newest first:
  - issues/FR-YYYY-MM-DD.xml   full text of the issue (govinfo bulk data, 2000-present)
  - meta/YYYY-MM-DD.jsonl      one JSON line per document from the federalregister.gov API
                               (agencies, docket ids, RINs, CFR references, raw_text_url)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent issues
  limit=None -> every issue back to START (resumable: existing files are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

START = dt.date(2000, 1, 3)  # first issue in govinfo bulk XML; the API metadata goes back to 1994
BULK = "https://www.govinfo.gov/bulkdata/FR/%04d/%02d/FR-%s.xml"
API = "https://www.federalregister.gov/api/v1/documents.json"
FIELDS = [
    "document_number",
    "title",
    "type",
    "abstract",
    "publication_date",
    "agencies",
    "docket_ids",
    "regulation_id_numbers",
    "cfr_references",
    "page_length",
    "start_page",
    "end_page",
    "html_url",
    "pdf_url",
    "raw_text_url",
    "action",
    "dates",
    "effective_on",
    "comments_close_on",
    "significant",
    "topics",
]


def _metadata(day):
    docs, page = [], 1
    while True:
        data = http.get_json(
            API,
            params={
                "per_page": 1000,
                "page": page,
                "order": "oldest",
                "conditions[publication_date][is]": day.isoformat(),
                "fields[]": FIELDS,
            },
        )
        docs.extend(data.get("results") or [])
        if page >= int(data.get("total_pages") or 1):
            return docs
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "issues").mkdir(parents=True, exist_ok=True)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    day = dt.date.today()
    issues = docs = 0
    files = []
    while day >= START and (limit is None or issues < limit):
        if day.weekday() < 5:  # the Register is not published on weekends
            iso = day.isoformat()
            xml = out_dir / "issues" / ("FR-%s.xml" % iso)
            meta = out_dir / "meta" / (iso + ".jsonl")
            try:
                if not xml.exists():
                    http.download(BULK % (day.year, day.month, iso), xml, retries=2)
                if not meta.exists():
                    rows = _metadata(day)
                    meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
                    docs += len(rows)
                issues += 1
                files += [str(xml), str(meta)]
            except http.FetchError as e:
                if e.status != 404:  # 404 = federal holiday or issue not yet posted
                    raise
        day -= dt.timedelta(days=1)
    return {"files": files[:20], "records": docs, "notes": "%d issues, %d documents" % (issues, docs)}

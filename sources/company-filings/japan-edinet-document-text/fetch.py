"""Fetch japan-edinet-document-text: narrative annual / periodic reports from the EDINET API v2.

Adapted from sources/company-filings/japan-edinet (same endpoints) but filtered to the long prose document types:
  120 annual securities report (有価証券報告書), 130 its amendments, 140 quarterly report, 150 amendment,
  160 semi-annual report, 170 amendment; override with env EDINET_DOC_TYPES="120,130,030,040".
  GET https://api.edinet-fsa.go.jp/api/v2/documents.json?date=YYYY-MM-DD&type=2&Subscription-Key=KEY
  GET https://api.edinet-fsa.go.jp/api/v2/documents/{docID}?type=5&Subscription-Key=KEY   (CSV zip; text blocks hold the prose)
Falls back to type=2 (PDF) for filings with no CSV. Needs a free key (EDINET_API_KEY).

fetch(out_dir, limit=None)
  limit=N    -> walk back from today day by day until N matching filings are downloaded (list JSON kept per day)
  limit=None -> every day of the last 10 years (the API's retention), every matching filing, resumable
"""

import datetime as dt
import json
import os
from pathlib import Path

from ofd import config, http

BASE = "https://api.edinet-fsa.go.jp/api/v2"
YEARS = 10


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "lists").mkdir(parents=True, exist_ok=True)
    (out_dir / "docs").mkdir(exist_ok=True)
    key = config.require(
        "EDINET_API_KEY", "Free key from https://api.edinet-fsa.go.jp/api/auth/index.aspx?mode=1 (see manual_setup.steps in source.json)."
    )
    types = set((os.environ.get("EDINET_DOC_TYPES") or "120,130,140,150,160,170").split(","))
    day = dt.date.today()
    oldest = day - dt.timedelta(days=365 * YEARS)
    files, listed, got = [], 0, 0
    while day >= oldest and (limit is None or got < limit):
        lst = out_dir / "lists" / (day.isoformat() + ".json")
        if not lst.exists():
            data = http.get_json(BASE + "/documents.json", params={"date": day.isoformat(), "type": 2, "Subscription-Key": key})
            lst.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        results = json.loads(lst.read_text(encoding="utf-8")).get("results") or []
        listed += len(results)
        for r in results:
            if r.get("docTypeCode") not in types or r.get("withdrawalStatus") not in (None, "0"):
                continue
            if limit is not None and got >= limit:
                break
            if r.get("csvFlag") == "1":
                typ, ext = 5, ".zip"
            elif r.get("pdfFlag") == "1":
                typ, ext = 2, ".pdf"
            else:
                continue
            dest = out_dir / "docs" / (r["docID"] + ext)
            if not dest.exists():
                http.download(BASE + "/documents/" + r["docID"], dest, params={"type": typ, "Subscription-Key": key})
            files.append(str(dest))
            got += 1
        day -= dt.timedelta(days=1)
    return {"files": files[:30], "records": got, "notes": "%d list rows scanned, %d narrative filings downloaded" % (listed, got)}

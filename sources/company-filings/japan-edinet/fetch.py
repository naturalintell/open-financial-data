"""Fetch japan-edinet: Japan FSA EDINET (Electronic Disclosure for Investors' NETwork) API v2.

Since 2024 the v2 API needs a free Subscription-Key (see source.json manual_setup). Written against
the FSA's published specification (EDINET API specification v2):
  GET https://api.edinet-fsa.go.jp/api/v2/documents.json?date=YYYY-MM-DD&type=2&Subscription-Key=KEY
      -> {"metadata": {...}, "results": [{"docID","secCode","filerName","docTypeCode","periodEnd",
          "submitDateTime","pdfFlag","xbrlFlag","csvFlag",...}]}
  GET https://api.edinet-fsa.go.jp/api/v2/documents/{docID}?type=5&Subscription-Key=KEY
      type 1 = XBRL zip, 2 = PDF, 3 = attachments, 4 = English, 5 = CSV (XBRL converted to TSV) zip
Keyless: the EDINET code list (all filers with EDINET code, securities code, JCN corporate number).
The API keeps about 10 years of filings.

fetch(out_dir, limit=None)
  limit=N    -> sample: newest filing days until N document-list rows; downloads CSV zips for up to 3 filings
  limit=None -> every day for the last 10 years: document lists + CSV zip for every filing with csvFlag=1
                (set EDINET_DOWNLOAD_PDF=1 for PDFs too); resumable.
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

BASE = "https://api.edinet-fsa.go.jp/api/v2"
CODELIST = "https://disclosure2dl.edinet-fsa.go.jp/searchdocument/codelist/Edinetcode.zip"
YEARS = 10


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "lists").mkdir(parents=True, exist_ok=True)
    files, rows_total, docs = [], 0, 0
    code = out_dir / "Edinetcode.zip"
    if not code.exists():
        http.download(CODELIST, code)
    files.append(str(code))
    key = config.require("EDINET_API_KEY", "Free key from https://api-portal.edinet-fsa.go.jp/ (see manual_setup.steps in source.json).")
    day = dt.date.today()
    oldest = day - dt.timedelta(days=365 * YEARS)
    while day >= oldest and (limit is None or rows_total < limit):
        lst = out_dir / "lists" / (day.isoformat() + ".json")
        if day.weekday() < 5 or lst.exists():
            if not lst.exists():
                data = http.get_json(BASE + "/documents.json", params={"date": day.isoformat(), "type": 2, "Subscription-Key": key})
                lst.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            data = json.loads(lst.read_text(encoding="utf-8"))
            results = data.get("results") or []
            rows_total += len(results)
            if results:
                files.append(str(lst))
            for r in results:
                if limit is not None and docs >= 3:
                    break
                if r.get("csvFlag") != "1":
                    continue
                dest = out_dir / "csv" / (r["docID"] + ".zip")
                if not dest.exists():
                    http.download(BASE + "/documents/" + r["docID"], dest, params={"type": 5, "Subscription-Key": key})
                docs += 1
                files.append(str(dest))
        day -= dt.timedelta(days=1)
    return {"files": files[:30], "records": rows_total, "notes": "%d list rows, %d CSV zips" % (rows_total, docs)}

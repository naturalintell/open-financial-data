"""Fetch hal-open-archive-econ: HAL (hal.science) records in economics, law, management and quantitative finance.

Source: HAL Solr search API (https://api.hal.science/search/), keyless. Selection = HAL domain codes
shs.eco (economics and finance), shs.droit (law), shs.gestion (management), q-fin (quantitative finance).
  records.jsonl     one JSON object per HAL record (title, abstract, authors, domains, doc type, year, DOI, PDF url)
  pdf/<halId>.pdf   main PDF of records deposited with a file (theses, working papers, articles)
fetch(out_dir, limit=None)
  limit=N    -> sample: first N records (cursor paging) and PDFs of the first min(3, N) records that have one
  limit=None -> all records via cursorMark (rows=1000), then every PDF (resumable; set OFD_SKIP_FULLTEXT=1 to skip PDFs)
"""

import json
import os
from pathlib import Path

from ofd import http

API = "https://api.hal.science/search/"
DOMAINS = "(domain_s:*shs.eco* OR domain_s:*shs.droit* OR domain_s:*shs.gestion* OR domain_s:*qfin*)"
FL = (
    "halId_s,uri_s,title_s,abstract_s,keyword_s,authFullName_s,domain_s,docType_s,language_s,producedDateY_i,"
    "doiId_s,journalTitle_s,fileMain_s,submitType_s,openAccess_bool,licence_s"
)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    recs = out_dir / "records.jsonl"
    curfile = out_dir / "cursor.txt"
    # resumable: cursor.txt holds the next cursorMark, records.jsonl is appended to
    if curfile.exists() and recs.exists():
        cursor = curfile.read_text().strip()
        n = sum(1 for _ in open(recs, encoding="utf-8"))
    else:
        cursor, n = "*", 0
        recs.write_text("")
    total = None
    if cursor != "DONE":
        with open(recs, "a", encoding="utf-8") as fh:
            while True:
                rows = 1000 if limit is None else min(1000, max(limit - n, 1))
                d = http.get_json(
                    API,
                    params={"q": "*:*", "fq": DOMAINS, "rows": rows, "wt": "json", "fl": FL, "sort": "docid asc", "cursorMark": cursor},
                    timeout=120,
                )
                resp = d["response"]
                total = resp["numFound"]
                for doc in resp["docs"]:
                    fh.write(json.dumps(doc, ensure_ascii=False) + "\n")
                    n += 1
                fh.flush()
                nxt = d.get("nextCursorMark")
                if not resp["docs"] or nxt == cursor:
                    curfile.write_text("DONE")
                    break
                cursor = nxt
                curfile.write_text(cursor)
                if limit is not None and n >= limit:
                    break
    pdfs = []
    for line in open(recs, encoding="utf-8"):
        doc = json.loads(line)
        if doc.get("fileMain_s"):
            pdfs.append((doc["halId_s"], doc["fileMain_s"]))
    files = [str(recs)]
    want = min(3, limit) if limit is not None else (0 if os.environ.get("OFD_SKIP_FULLTEXT") else len(pdfs))
    got = 0
    (out_dir / "pdf").mkdir(exist_ok=True)
    for hal_id, url in pdfs:
        if got >= want:
            break
        dest = out_dir / "pdf" / (hal_id + ".pdf")
        if not dest.exists():
            try:
                http.download(url, str(dest))
            except http.FetchError:
                continue
        files.append(str(dest))
        got += 1
    return {"files": files, "records": n, "notes": "%s matching HAL records in total; %d PDFs downloaded" % (total, got)}

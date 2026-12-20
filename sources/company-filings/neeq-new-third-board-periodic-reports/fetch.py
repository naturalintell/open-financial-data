"""Fetch neeq-new-third-board-periodic-reports: NEEQ (National Equities Exchange and Quotations, "New Third Board")
periodic reports (annual, annual summary, half-year, quarterly, in Chinese PDF) of every quoted company.

Index: POST https://www.neeq.com.cn/disclosureInfoController/infoResult.do (form: page, isNewThree=1, startTime,
endTime, disclosureType=1 for 定期报告, keyword, sortfield=xxfcbj, sorttype=desc). Fixed 20 rows per page, answer is
JSONP "null([...])". A multi-month window is silently cut short, so windows are single days.
PDFs: https://www.neeq.com.cn + destFilePath. The static host answers 403 unless a Referer from
www.neeq.com.cn is sent (hotlink protection).

fetch(out_dir, limit=None)
  limit=N    -> one busy filing day (SAMPLE_DAY), the index pages for that day, the first N PDFs
  limit=None -> every day from START to today: index/<day>.jsonl, then every PDF into pdf/<year>/<day>/ (resumable)
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http

START = dt.date(2013, 1, 1)
SAMPLE_DAY = dt.date(2024, 4, 25)
SITE = "https://www.neeq.com.cn"
REFERER = {"Referer": SITE + "/disclosure/announcement.html"}
INDEX = SITE + "/disclosureInfoController/infoResult.do"
DISCLOSURE_TYPE = "1"  # 1 = 定期报告 (periodic reports); 0 = 临时公告 (ad hoc notices, ~10x more but tiny)


def _page(day, page):
    r = http.request(
        INDEX,
        method="POST",
        headers=REFERER,
        data={
            "page": page,
            "isNewThree": 1,
            "startTime": day,
            "endTime": day,
            "companyCd": "",
            "disclosureType": DISCLOSURE_TYPE,
            "keyword": "",
            "sortfield": "xxfcbj",
            "sorttype": "desc",
        },
    )
    txt = re.sub(r"^\s*null\(|\)\s*$", "", r.text.strip())
    return json.loads(txt)[0]["listInfo"]


def day_index(day, max_pages=None):
    """All index rows for one day (max_pages caps it for sample mode)."""
    rows, page = [], 0
    while True:
        info = _page(day, page)
        rows += info.get("content") or []
        page += 1
        if info.get("lastPage") or not info.get("content") or (max_pages and page >= max_pages):
            return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "index").mkdir(parents=True, exist_ok=True)
    days = [SAMPLE_DAY] if limit is not None else [START + dt.timedelta(days=i) for i in range((dt.date.today() - START).days + 1)]
    files, n_rows, n_pdf = [], 0, 0
    for d in days:
        if limit is None and d.weekday() >= 5:
            continue  # filings are made on working days; weekend queries return nothing
        day = d.isoformat()
        idx = out_dir / "index" / (day + ".jsonl")
        if limit is None and idx.exists():
            rows = [json.loads(l) for l in idx.read_text(encoding="utf-8").splitlines()]
        else:
            rows = day_index(day, max_pages=1 if limit is not None else None)
            with open(idx, "w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        files.append(str(idx))
        n_rows += len(rows)
        for r in rows:
            if limit is not None and n_pdf >= limit:
                break
            path = r.get("destFilePath") or ""
            if not path.lower().endswith(".pdf"):
                continue
            dest = out_dir / "pdf" / day[:4] / day / Path(path).name
            if not dest.exists():
                http.download(SITE + path, dest, headers=REFERER)
            files.append(str(dest))
            n_pdf += 1
    return {"files": files, "records": n_rows, "notes": "%d index rows, %d PDFs downloaded" % (n_rows, n_pdf)}

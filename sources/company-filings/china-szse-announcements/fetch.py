"""Fetch china-szse-announcements: Shenzhen Stock Exchange listed-company disclosure.

The SZSE disclosure site (www.szse.cn/disclosure/listed/notice) is backed by a keyless JSON API:
  POST https://www.szse.cn/api/disc/announcement/annList  {"seDate":[from,to],"channelCode":["listedNotice_disc"],"pageSize":50,"pageNum":n}
Each record: announcement id, title, publishTime, secCode, secName, attachPath (PDF), attachSize (KB).
PDFs are served from https://disc.static.szse.cn/download + attachPath.
The channel covers Main Board, ChiNext and bonds; announcements go back to 2000 (about 4.8 million).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent announcements (metadata) and the first 3 PDFs
  limit=None -> every day back to START: meta/YYYY-MM-DD.jsonl and, when DOWNLOAD_PDFS, pdf/<date>/<annId>.pdf
                (resumable: finished days and existing PDFs are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://www.szse.cn/api/disc/announcement/annList"
PDF = "https://disc.static.szse.cn/download"
START = dt.date(2000, 1, 1)
PAGE = 50
DOWNLOAD_PDFS = True
SAMPLE_PDFS = 3


def _day(day):
    iso = day.isoformat()
    out, page = [], 1
    while True:
        res = http.request(
            API,
            params={"random": "0.5"},
            json_body={"seDate": [iso, iso], "channelCode": ["listedNotice_disc"], "pageSize": PAGE, "pageNum": page},
        ).json()
        rows = res.get("data") or []
        out.extend(rows)
        if len(rows) < PAGE or len(out) >= int(res.get("announceCount") or 0):
            return out
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    day = dt.date.today()
    files, n, pdfs = [], 0, 0
    while day >= START and (limit is None or n < limit):
        meta = out_dir / "meta" / (day.isoformat() + ".jsonl")
        if meta.exists() and limit is None:
            rows = [json.loads(x) for x in meta.read_text(encoding="utf-8").splitlines()]
        else:
            rows = _day(day)
            if rows:
                meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        if rows:
            files.append(str(meta))
            n += len(rows)
            for r in rows:
                if not r.get("attachPath") or not DOWNLOAD_PDFS:
                    continue
                if limit is not None and pdfs >= SAMPLE_PDFS:
                    break
                dest = out_dir / "pdf" / day.isoformat() / ("%s.%s" % (r["annId"], (r.get("attachFormat") or "pdf").lower()))
                if not dest.exists():
                    try:
                        http.download(PDF + r["attachPath"], dest)
                    except http.FetchError as e:
                        if e.status != 404:
                            raise
                        continue
                pdfs += 1
                files.append(str(dest))
        day -= dt.timedelta(days=1)
    return {"files": files[:20], "records": n, "notes": "%d announcements, %d PDFs" % (n, pdfs)}

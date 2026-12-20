"""Fetch korea-dart: Korea FSS DART (Data Analysis, Retrieval and Transfer) via the OpenDART API.

Needs a free API key (EDINET-style, see source.json manual_setup). Endpoints per the OpenDART guide
(https://opendart.fss.or.kr/guide/main.do):
  GET /api/corpCode.xml?crtfc_key=KEY                -> zip with CORPCODE.xml (every corp_code, name, stock_code)
  GET /api/list.json?crtfc_key=KEY&bgn_de=YYYYMMDD&end_de=YYYYMMDD&page_no=N&page_count=100
        -> {"status","message","page_no","total_page","total_count","list":[{corp_code,corp_name,stock_code,
            corp_cls,report_nm,rcept_no,flr_nm,rcept_dt,rm}]}   (status "000" = ok, "013" = no data, "020" = daily quota)
  GET /api/document.xml?crtfc_key=KEY&rcept_no=NNN   -> zip with the filing's original XML/HTML
Without corp_code a list query may span at most 3 months, so the full run walks month windows.
Quota is 20,000 calls per day per key: the run is resumable; stop on status 020 and rerun tomorrow.

fetch(out_dir, limit=None)
  limit=N    -> sample: newest month, first N list rows (100 per page), documents for 3 filings
  limit=None -> month windows back to 2000-01, all list pages, and document.xml zips (set DART_DOWNLOAD_DOCS=0 to skip)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

BASE = "https://opendart.fss.or.kr/api/"


class Quota(Exception):
    pass


def _list(key, bgn, end, page):
    d = http.get_json(BASE + "list.json", params={"crtfc_key": key, "bgn_de": bgn, "end_de": end, "page_no": page, "page_count": 100})
    st = d.get("status")
    if st == "020":
        raise Quota(d.get("message"))
    if st not in ("000", "013"):
        raise http.FetchError("OpenDART status %s: %s" % (st, d.get("message")))
    return d


def _download_zip(url, dest, params):
    """Download a zip; OpenDART returns errors as HTTP 200 XML/JSON, so verify the zip magic."""
    http.download(url, dest, params=params)
    with open(dest, "rb") as fh:
        magic = fh.read(4)
    if magic[:2] != b"PK":
        body = Path(dest).read_text(encoding="utf-8", errors="replace")
        Path(dest).unlink()
        if "<status>020</status>" in body or '"020"' in body:
            raise Quota("daily quota exceeded")
        return False  # e.g. status 013 (no document) or other per-filing error
    return True


def _months(start):
    cur = dt.date.today().replace(day=1)
    while cur >= start:
        nxt = (cur.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield cur, min(nxt - dt.timedelta(days=1), dt.date.today())
        cur = (cur - dt.timedelta(days=1)).replace(day=1)


def fetch(out_dir, limit=None):
    key = config.require("DART_API_KEY", "Free key from https://opendart.fss.or.kr/ (see manual_setup.steps in source.json).")
    out_dir = Path(out_dir)
    (out_dir / "lists").mkdir(parents=True, exist_ok=True)
    files, rows_total, docs = [], 0, 0
    corp = out_dir / "corpCode.zip"
    if not corp.exists():
        if not _download_zip(BASE + "corpCode.xml", corp, {"crtfc_key": key}):
            raise http.FetchError("corpCode.xml did not return a zip (bad key?)")
    files.append(str(corp))
    get_docs = config.get("DART_DOWNLOAD_DOCS", "1") != "0"
    try:
        for first, last in _months(dt.date(2000, 1, 1)):
            if limit is not None and rows_total >= limit:
                break
            path = out_dir / "lists" / ("%04d-%02d.jsonl" % (first.year, first.month))
            if limit is not None:
                path = path.with_suffix(".sample.jsonl")
            if not path.exists():
                rows, page = [], 1
                while True:
                    d = _list(key, first.strftime("%Y%m%d"), last.strftime("%Y%m%d"), page)
                    rows += d.get("list") or []
                    if page >= int(d.get("total_page") or 0) or (limit is not None and len(rows) >= limit):
                        break
                    page += 1
                if limit is not None:
                    rows = rows[:limit]
                # sample mode keeps truncated lists under a different name so a later full run never mistakes them for complete months
                tmp = path.with_suffix(".part")
                tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
                tmp.replace(path)
            rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
            rows_total += len(rows)
            files.append(str(path))
            for r in rows:
                if limit is not None and docs >= 3:
                    break
                if limit is None and not get_docs:
                    break
                dest = out_dir / "docs" / (r["rcept_no"] + ".zip")
                if not dest.exists():
                    if not _download_zip(BASE + "document.xml", dest, {"crtfc_key": key, "rcept_no": r["rcept_no"]}):
                        continue
                docs += 1
                if len(files) < 30:
                    files.append(str(dest))
    except Quota as e:
        return {"files": files[:30], "records": rows_total, "notes": "stopped on daily quota: %s; rerun to resume" % e}
    return {"files": files[:30], "records": rows_total, "notes": "%d list rows, %d document zips" % (rows_total, docs)}

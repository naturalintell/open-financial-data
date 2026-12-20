"""Fetch australia-asx-announcements: ASX company announcements (market announcements platform).

Index (keyless, historic): ASX's own announcements page by code and year
  https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode=BHP&timeframe=Y&year=2020
  -> HTML table: date/time, price-sensitive flag, headline, idsId, pages, file size.
Recent documents (keyless): the JSON API the asx.com.au company page uses
  https://asx.api.markitdigital.com/asx-research/1.0/companies/{code}/announcements  (latest 5, with documentKey)
  https://cdn-api.markitdigital.com/apiman-gateway/ASX/asx-research/1.0/file/{documentKey}  (PDF)
Older PDFs sit behind displayAnnouncement.do, which shows a terms-acceptance page; this fetcher does NOT
click through it (a human has to accept ASX's terms), so historic documents are not downloaded.
Code list: https://www.asx.com.au/asx/research/ASXListedCompanies.csv (currently listed only).

fetch(out_dir, limit=None)
  limit=N    -> sample: first N tickers (alphabetical), current year, plus up to 3 recent PDFs
  limit=None -> all listed tickers x every year from 1998 to now (index), latest-5 PDFs per ticker; resumable
"""

import csv
import datetime as dt
import html as htmllib
import io
import json
import re
from pathlib import Path

from ofd import http

LIST = "https://www.asx.com.au/asx/research/ASXListedCompanies.csv"
YEAR_URL = "https://www.asx.com.au/asx/v2/statistics/announcements.do"
RECENT = "https://asx.api.markitdigital.com/asx-research/1.0/companies/%s/announcements"
FILE = "https://cdn-api.markitdigital.com/apiman-gateway/ASX/asx-research/1.0/file/%s"
ROW = re.compile(r"<tr>\s*<td>\s*(\d\d/\d\d/\d{4})<br>\s*<span class=\"dates-time\">([^<]*)</span>(.*?)</tr>", re.S)
TAG = re.compile(r"<[^>]+>")


def _codes():
    text = http.get_text(LIST)
    rows = list(csv.reader(io.StringIO(text.split("\n", 2)[2])))
    return [(r[1], r[0], r[2]) for r in rows[1:] if len(r) >= 3 and r[1]]


def _parse(page, code):
    out = []
    for m in ROW.finditer(page):
        date, tm, rest = m.groups()
        ids = re.search(r"idsId=(\d+)", rest)
        title = re.search(r"<a[^>]*idsId[^>]*>\s*([^<]+?)\s*<br", rest)
        pages = re.search(r"(\d+)\s*pages", rest)
        size = re.search(r'class="filesize">\s*([^<\s]+)', rest)
        out.append(
            {
                "code": code,
                "date": date,
                "time": tm.strip(),
                "price_sensitive": "icon-price-sensitive" in rest,
                "headline": htmllib.unescape(title.group(1)).strip() if title else None,
                "ids_id": ids.group(1) if ids else None,
                "pages": int(pages.group(1)) if pages else None,
                "size": size.group(1) if size else None,
            }
        )
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "index").mkdir(parents=True, exist_ok=True)
    codes = _codes()
    if limit is not None:
        codes = codes[:limit]
    this_year = dt.date.today().year
    files, rows_total, docs = [], 0, 0
    for code, name, sector in codes:
        years = [this_year] if limit is not None else range(this_year, 1997, -1)
        for y in years:
            # the current year keeps growing: never cache it under the final name
            path = out_dir / "index" / code / ("%d%s.jsonl" % (y, ".partial" if y == this_year else ""))
            if y == this_year and path.exists():
                path.unlink()
            if not path.exists():
                page = http.get_text(YEAR_URL, params={"by": "asxCode", "asxCode": code, "timeframe": "Y", "year": y})
                rows = _parse(page, code)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            n = sum(1 for _ in open(path, encoding="utf-8"))
            rows_total += n
            if n and len(files) < 25:
                files.append(str(path))
        rec = out_dir / "recent" / (code + ".json")
        if not rec.exists():
            try:
                d = http.get_json(RECENT % code.lower())
            except http.FetchError:
                continue
            rec.parent.mkdir(parents=True, exist_ok=True)
            rec.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        for it in (json.loads(rec.read_text(encoding="utf-8")).get("data") or {}).get("items") or []:
            if limit is not None and docs >= 3:
                break
            dest = out_dir / "pdf" / (it["documentKey"] + ".pdf")
            if not dest.exists():
                try:
                    http.download(FILE % it["documentKey"], dest)
                except http.FetchError:
                    continue
            docs += 1
            if len(files) < 30:
                files.append(str(dest))
    return {
        "files": files[:30],
        "records": rows_total,
        "notes": "%d tickers, %d index rows, %d recent PDFs" % (len(codes), rows_total, docs),
    }

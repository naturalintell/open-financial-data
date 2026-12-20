"""Fetch us-cit-slip-opinions: US Court of International Trade slip opinions, 1999-present (PDF plus index).

The court posts one index page per year (/content/slip-opinions-YYYY) listing slip op number, case caption,
decision date, court number, judge and jurisdiction statute, with a PDF per public opinion at
/sites/cit/files/<yy>-<n>.pdf. Antidumping and countervailing duty appeals (28 USC 1581(c)), classification
and valuation disputes, and Section 232/301/IEEPA tariff litigation all appear here.

fetch(out_dir, limit=None)
  limit=N    -> sample: the current year index plus the N newest opinion PDFs
  limit=None -> every year index 1999..now as jsonl plus every PDF, resumable (existing files skipped)
"""

import datetime as dt
import html
import json
import re
import urllib.parse
from pathlib import Path

from ofd import http

HOST = "https://www.cit.uscourts.gov"
ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _year(y):
    page = http.get_text("%s/content/slip-opinions-%d" % (HOST, y))
    rows = []
    for r in ROW.findall(page):
        cells = CELL.findall(r)
        if len(cells) < 4:  # 1999-2009 tables have only number, caption, date, court no.
            continue
        m = re.search(r'href="([^"]+\.pdf)"', cells[0])
        cells = cells + [""] * (6 - len(cells))
        link = None
        if m:
            link = m.group(1) if m.group(1).startswith("http") else HOST + m.group(1)
        rows.append(
            {
                "slip_op": _text(cells[0]),
                "case": _text(cells[1]),
                "date": _text(cells[2]),
                "court_no": _text(cells[3]),
                "judge": _text(cells[4]),
                "jurisdiction": _text(cells[5]),
                "pdf": link,
                "year": y,
            }
        )
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    years = [this] if limit else list(range(this, 1998, -1))
    files, pdfs, total = [], 0, 0
    for y in years:
        try:
            rows = _year(y)
        except http.FetchError as e:
            if e.status == 404 and y == this:
                continue
            raise
        idx = out_dir / ("index_%d.jsonl" % y)
        idx.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(idx))
        total += len(rows)
        for r in rows:
            if not r["pdf"]:
                continue
            if limit and pdfs >= limit:
                break
            dest = out_dir / "pdf" / ("%d_%s" % (y, urllib.parse.unquote(r["pdf"].rsplit("/", 1)[1]).replace(" ", "_")))
            if not dest.exists():
                http.download(r["pdf"], dest, resume=False)
            pdfs += 1
            files.append(str(dest))
    if not total:
        raise http.FetchError("no slip opinion rows parsed", None, HOST)
    return {"files": files[:20], "records": total, "notes": "%d index rows, %d pdfs fetched" % (total, pdfs)}

"""Fetch uk-ia-public-register-votes: The Investment Association Public Register of significant AGM dissent.

The IA Public Register lists every FTSE All-Share (and other UK-listed) company resolution that received
20% or more votes against (or a withdrawn resolution), with the meeting date, resolution text, % for,
% against, % withheld, % of issued share capital voted, whether the company issued a statement and
whether it has updated it. Server-rendered tables grouped by resolution type (remuneration policy,
remuneration report, share schemes, director re-election, allotment, pre-emption, own-share purchase,
political donations, climate resolutions, requisitioned and withdrawn resolutions).

  https://www.theia.org/public-register?year=YYYY&table=all

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent years
  limit=None -> every year from 2017 to the current year (raw HTML per year plus a parsed JSONL)
Each year is saved as register_YYYY.html and register_YYYY.jsonl (resumable; the current year is refetched).
"""

import datetime as dt
import html
import json
import re
from pathlib import Path

from ofd import http

URL = "https://www.theia.org/public-register"
FIRST_YEAR = 2017
TABLE = re.compile(r"<table.*?</table>", re.S)
CAPTION = re.compile(r"<caption>(.*?)</caption>", re.S)
ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S)


def _txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse(page):
    out = []
    for t in TABLE.findall(page):
        cap = CAPTION.search(t)
        cap = _txt(cap.group(1)) if cap else ""
        head = None
        for r in ROW.findall(t):
            cells = [_txt(c) for c in CELL.findall(r)]
            if not cells:
                continue
            if "<th" in r and head is None:
                head = cells
                continue
            if head and len(cells) == len(head):
                rec = dict(zip(head, cells))
                rec["resolution_type"] = cap
                out.append(rec)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    years = list(range(this, FIRST_YEAR - 1, -1))[: (limit if limit else None)]
    files, n = [], 0
    for y in years:
        h = out_dir / ("register_%d.html" % y)
        j = out_dir / ("register_%d.jsonl" % y)
        if y == this or not h.exists():
            page = http.get_text(URL, params={"year": y, "table": "all"})
            h.write_text(page, encoding="utf-8")
        else:
            page = h.read_text(encoding="utf-8")
        rows = parse(page)
        with open(j, "w", encoding="utf-8") as fh:
            for rec in rows:
                rec["year"] = y
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        files += [str(h), str(j)]
        n += len(rows)
    return {"files": files, "records": n, "notes": "years %s..%s" % (years[-1], years[0])}

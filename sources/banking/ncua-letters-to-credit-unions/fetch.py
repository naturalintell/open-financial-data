"""Fetch ncua-letters-to-credit-unions: NCUA Letters to Credit Unions and Letters to Federal Credit Unions
(supervisory guidance, risk alerts, priorities, fee schedules, interest-rate ceilings) with full letter text.

The listing (3 pages of 60, sorted newest first) gives docket number, title, subject, type and year; each letter is its
own HTML page containing the letter text.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N letters (listing page 0 plus N detail pages)
  limit=None -> every listing page and every letter page, plus the index as JSONL (resumable: existing pages skipped)
"""

import html as htmllib
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://ncua.gov"
LIST = BASE + "/regulation-supervision/letters-credit-unions-other-guidance"
ROW = re.compile(r"(?s)<tr>\s*(.*?)</tr>")
CELL = re.compile(r"(?s)<td[^>]*>(.*?)</td>")
TAG = re.compile(r"<[^>]+>")


def _clean(s):
    return htmllib.unescape(re.sub(r"\s+", " ", TAG.sub(" ", s))).strip()


def _page(n):
    h = http.get_text(LIST, params={"page": n, "sort": "date", "dir": "desc", "sq": ""})
    out = []
    for row in ROW.findall(h):
        cells = CELL.findall(row)
        if len(cells) < 5:
            continue
        link = re.search(r'href="([^"]+)"', cells[1])
        if not link:
            continue
        out.append(
            {
                "docket": _clean(cells[0]),
                "title": _clean(cells[1]),
                "subject": _clean(cells[2]),
                "type": _clean(cells[3]),
                "year": _clean(cells[4]),
                "url": BASE + link.group(1),
            }
        )
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "letters").mkdir(parents=True, exist_ok=True)
    index, n = [], 0
    while True:
        rows = _page(n)
        if not rows:
            break
        index += rows
        n += 1
        if limit is not None and len(index) >= limit:
            break
    if limit is not None:
        index = index[:limit]
    idx = out_dir / "index.jsonl"
    idx.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in index), encoding="utf-8")
    files = [str(idx)]
    for r in index:
        dest = out_dir / "letters" / (r["url"].rsplit("/", 1)[-1] + ".html")
        if not dest.exists():
            dest.write_text(http.get_text(r["url"]), encoding="utf-8")
        files.append(str(dest))
    return {"files": files[:25], "records": len(index), "notes": "%d letters from %d listing pages" % (len(index), n)}

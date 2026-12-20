"""Fetch delaware-chancery-opinions: Delaware Court of Chancery and Supreme Court of Delaware opinions and orders.

The Delaware Judiciary lists opinions at https://courts.delaware.gov/opinions/List.aspx. A plain GET with
?ag=<court>&period=year&year=<YYYY>&results=100&page=<N> returns an HTML table (title, date, case number, judicial officer,
description) whose first column links to /opinions/download.aspx?id=<n>, the PDF of the opinion. The Court of Chancery is the
main US forum for corporate law (mergers, appraisal, fiduciary duty, stockholder and SPAC suits).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest Chancery opinions of the current/previous year (table rows + PDFs)
  limit=None -> every year 2000..now for 'court of chancery' and 'supreme court' (listing JSON + every PDF, resumable)
"""

import datetime
import html
import json
import re
from pathlib import Path

from ofd import http

LIST = "https://courts.delaware.gov/opinions/List.aspx"
COURTS = ["court of chancery", "supreme court"]
FIRST_YEAR = 2000
ROW = re.compile(r'<tr>\s*<td[^>]*>\s*<a href="(/opinions/download\.aspx\?id=\d+)"[^>]*>(.*?)</a>\s*</td>(.*?)</tr>', re.S)


def _t(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def _year(court, year):
    out, page = [], 1
    while True:
        h = http.get_text(LIST, params={"ag": court, "period": "year", "year": year, "results": 100, "page": page})
        rows = ROW.findall(h)
        for href, title, rest in rows:
            cells = [_t(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", rest, re.S)]
            out.append(
                {
                    "court": court,
                    "year": year,
                    "url": "https://courts.delaware.gov" + href,
                    "title": _t(title),
                    "date": cells[0] if cells else None,
                    "case_no": cells[1] if len(cells) > 1 else None,
                    "judge": cells[2] if len(cells) > 2 else None,
                    "description": " ".join(cells[3:]) or None,
                }
            )
        m = re.search(r"Page \d+ of (\d+)", h)
        if not rows or not m or page >= int(m.group(1)):
            return out
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    this = datetime.date.today().year
    rows = []
    if limit is not None:
        for y in (this, this - 1):
            rows.extend(_year("court of chancery", y))
            if len(rows) >= limit:
                break
        rows = rows[:limit]
    else:
        for court in COURTS:
            for y in range(this, FIRST_YEAR - 1, -1):
                rows.extend(_year(court, y))
    idx = out_dir / "opinions.jsonl"
    files, got = [str(idx)], 0
    with open(idx, "w", encoding="utf-8") as fh:
        for r in rows:
            dest = out_dir / "pdf" / ("%s_%s.pdf" % (r["court"].split()[-1], r["url"].rsplit("=", 1)[1]))
            if not dest.exists():
                try:
                    http.download(r["url"], dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        r["error"] = e.status
                        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                        continue
                    raise
            r["file"] = dest.name
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            files.append(str(dest))
            got += 1
    return {"files": files, "records": len(rows), "notes": "%d PDFs downloaded" % got}

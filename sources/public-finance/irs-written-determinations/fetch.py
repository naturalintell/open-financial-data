"""Fetch irs-written-determinations: IRS private letter rulings, technical advice memoranda and other
written determinations released under IRC 6110, 1999-present.

The index is a paginated table at https://www.irs.gov/written-determinations (columns: document
number, UILC code, subject, release date; 200 rows per page via items_per_page=200, newest first,
page numbers from 0, about 394 pages). Each document is a PDF at https://www.irs.gov/pub/irs-wd/<number>.pdf.

Also fetches the weekly Internal Revenue Bulletin PDFs (https://www.irs.gov/pub/irs-irbs/irbYY-NN.pdf,
2003-present: revenue rulings, revenue procedures, notices, announcements, proposed regulations).

  limit=N    -> sample mode: the first N rows of the newest page with their PDFs, plus the newest
                2 Internal Revenue Bulletins
  limit=None -> every index page (written to index/page-NNN.jsonl), every distinct PDF, and every
                bulletin 2003-present (resumable: existing files are skipped)
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http

LIST = "https://www.irs.gov/written-determinations"
ROW = re.compile(
    r'<td[^>]*written-determinations-picklist-number[^>]*>\s*<a href="(/pub/irs-wd/[^"]+\.pdf)"[^>]*>([^<]*)</a>.*?'
    r'picklist-uilc">\s*([^<]*?)\s*</td>.*?picklist-subject">\s*([^<]*?)\s*</td>.*?'
    r'picklist-release-date">\s*([^<]*?)\s*</td>',
    re.S,
)


def _page(p):
    html = http.get_text(LIST, params={"find": "", "items_per_page": 200, "order": "release_date", "sort": "desc", "page": p})
    return [
        {
            "number": m[1].strip(),
            "pdf": "https://www.irs.gov" + m[0],
            "uilc": m[2],
            "subject": re.sub(r"\s+", " ", m[3]),
            "release_date": m[4],
        }
        for m in ROW.findall(html)
    ]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "index").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(exist_ok=True)
    files, n_rows, nbytes, seen = [], 0, 0, set()
    page = 0
    while True:
        idx = out_dir / "index" / ("page-%03d.jsonl" % page)
        if idx.exists() and limit is None:
            rows = [json.loads(line) for line in idx.read_text().splitlines()]
        else:
            rows = _page(page)
            if limit is not None:
                rows = rows[:limit]
            if not rows:
                break
            idx.write_text("".join(json.dumps(r) + "\n" for r in rows))
        files.append(str(idx))
        for r in rows:
            n_rows += 1
            if r["pdf"] in seen:
                continue
            seen.add(r["pdf"])
            dest = out_dir / "pdf" / r["pdf"].rsplit("/", 1)[1]
            if not dest.exists():
                try:
                    nbytes += http.download(r["pdf"], dest, retries=2, resume=False)["bytes"]
                except http.FetchError as e:
                    if e.status != 404:
                        raise
                    continue
            files.append(str(dest))
        page += 1
        if limit is not None:
            break
    nirb = 0
    (out_dir / "irb").mkdir(exist_ok=True)
    today = dt.date.today()
    for year in range(today.year, 2002, -1):
        misses = 0
        for week in range(60, 0, -1):  # bulletins are numbered 1..52 (53 in some years)
            dest = out_dir / "irb" / ("irb%02d-%02d.pdf" % (year % 100, week))
            if not dest.exists():
                try:
                    nbytes += http.download("https://www.irs.gov/pub/irs-irbs/" + dest.name, dest, retries=2, resume=False)["bytes"]
                except http.FetchError as e:
                    if e.status != 404:
                        raise
                    misses += 1
                    if misses > 12:  # weeks above the year's last bulletin (or a not-yet-published future year)
                        break
                    continue
            files.append(str(dest))
            nirb += 1
            if limit is not None and nirb >= 2:
                break
        if limit is not None and nirb >= 2:
            break
    return {
        "files": files,
        "records": n_rows + nirb,
        "notes": "%d index rows, %d distinct determination PDFs, %d bulletins, %d new bytes" % (n_rows, len(seen), nirb, nbytes),
    }

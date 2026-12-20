"""Fetch us-code-classification-tables: OLRC Classification Tables (Public Law -> U.S. Code sections).

For each Congress and session, OLRC publishes two tables as HTML pages carrying a JSON array
(var ctRecords; the current Congress is a preformatted <pre> text table instead) with one record per classification: usctitle, uscsection, publiclaw,
publiclawsection, statutesatlargevolume/page, dateofenactment.
  tbl{N}pl_{1st,2nd}.html  sorted by Public Law   (105th Congress, 1997, to the current one)
  tbl{N}cd_{1st,2nd}.html  sorted by Code section
Both hold the same records; the "pl" sort is fetched first, "cd" is added for the full run.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N most recent "pl" tables
  limit=None -> every pl table from the 105th Congress onward (resumable; cd re-sorts skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://uscode.house.gov/classification/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = http.get_text(BASE + "tables.html") + http.get_text(BASE + "priortables.html")
    names = sorted(set(re.findall(r"(tbl\d+(?:pl|cd)_[0-9a-z]+\.html)", index)), key=lambda n: (-int(re.match(r"tbl(\d+)", n).group(1)), n))
    pl = [n for n in names if "pl_" in n]
    todo = pl[:limit] if limit else pl  # cd tables are re-sorts of the same records
    files, records = [], 0
    for n in todo:
        dest = out_dir / n
        if not dest.exists():
            http.download(BASE + n, dest, timeout=300)
        b = dest.read_bytes()
        n = b.count(b'"usctitle"') or b.count(b"openPLaw(")  # JSON-array layout, or one linked Public Law cell per row (HTML layout)
        if not n:  # preformatted text layout: one line per classification
            i, j = b.find(b"<pre"), b.find(b"</pre>")
            n = max(b[i:j].count(b"\n") - 2, 0) if i >= 0 else 0
        records += n
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d tables, %d classification records" % (len(files), records)}

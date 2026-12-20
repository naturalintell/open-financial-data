"""Fetch pbgc-sfa-applications: PBGC Special Financial Assistance (ARPA) redacted application PDFs, plus the status list.

  https://www.pbgc.gov/arp-sfa/applications?page=N     paged HTML table (about 656 plans); each row may link a
        /documents/<slug> redacted application, which 301-redirects to /sites/default/files/documents/<file>.pdf
  https://www.pbgc.gov/sites/default/files/documents/sfa-application-status-current.xlsx   full status list

Each application PDF has the plan's actuarial assumptions, census data summary, projected cash flows and
financial statements. PDFs are saved raw (text extraction is a later stage); a table.jsonl keeps the listing row.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N linked applications under 8 MB (plus the status xlsx)
  limit=None -> every linked application PDF (resumable: existing files skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.pbgc.gov"
LIST = BASE + "/arp-sfa/applications"
STATUS = BASE + "/sites/default/files/documents/sfa-application-status-current.xlsx"
ROW = re.compile(r"<tr>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
DOC = re.compile(r'href="(/documents/[^"]+)"')


def _txt(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


def _rows():
    page = 0
    while True:
        html = http.get_text(LIST, params={"page": page})
        found = 0
        for tr in ROW.findall(html):
            cells = CELL.findall(tr)
            if len(cells) < 5:
                continue
            m = DOC.search(tr)
            found += 1
            yield {
                "plan": _txt(cells[0]),
                "application_date": _txt(cells[1]),
                "supplemented": _txt(cells[2]),
                "status": _txt(cells[3]),
                "doc": m.group(1) if m else None,
            }
        if not found:
            return
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    files, n, listed = [], 0, []
    for row in _rows():
        listed.append(row)
        if not row["doc"] or (limit is not None and n >= limit):
            continue
        dest = out_dir / "pdf" / (row["doc"].rsplit("/", 1)[1] + ".pdf")
        if not dest.exists():
            if limit is not None and (http.content_length(BASE + row["doc"]) or 0) > 8 << 20:
                continue
            http.download(BASE + row["doc"], dest, timeout=600)
        files.append(str(dest))
        n += 1
    (out_dir / "table.jsonl").write_text("".join(json.dumps(r) + "\n" for r in listed), encoding="utf-8")
    sx = out_dir / "sfa-application-status-current.xlsx"
    if not sx.exists():
        http.download(STATUS, sx)
    files += [str(out_dir / "table.jsonl"), str(sx)]
    return {"files": files[:20], "records": n, "notes": "%d listing rows, %d PDFs" % (len(listed), n)}

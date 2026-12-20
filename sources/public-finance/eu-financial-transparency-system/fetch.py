"""Fetch eu-financial-transparency-system: EU Financial Transparency System (FTS), beneficiaries of the EU budget.

The European Commission publishes one Excel workbook per budget year with every commitment to a beneficiary
(grants, procurement, prizes, financial instruments, administrative expenditure) under direct management:
  https://ec.europa.eu/budget/financial-transparency-system/download/<yyyy>_FTS_dataset_en.xlsx   (2007 .. latest closed year)
Columns include beneficiary name, registration and VAT number, country, NUTS2, budget line, programme, expense type,
call and project id, contracted and consumed amount. Also listed on data.europa.eu (dataset "fts").

  limit=N    -> sample mode: newest published year only; its sharedStrings and the first N data rows are read through
                HTTP Range out of the remote xlsx (a zip) and written as TSV
  limit=None -> every yearly workbook downloaded whole (about 270 MB), resumable. The raw xlsx are kept; converting
                them to TSV needs only zipfile + XML parsing (see _rows below, which the sample path already uses).
"""

import re
from pathlib import Path
from xml.sax.saxutils import unescape

from ofd import http

URL = "https://ec.europa.eu/budget/financial-transparency-system/download/%d_FTS_dataset_en.xlsx"
FIRST_YEAR = 2007
CELL = re.compile(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', re.S)
ROW = re.compile(r"<row [^>]*>(.*?)</row>", re.S)
SI = re.compile(r"<si>(.*?)</si>", re.S)
T = re.compile(r"<t[^>]*>(.*?)</t>", re.S)


def _col(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _latest_year():
    import datetime

    for y in range(datetime.date.today().year, FIRST_YEAR - 1, -1):
        try:
            if http.content_length(URL % y):
                return y
        except http.FetchError:
            continue
    raise http.FetchError("no FTS workbook found", None, URL % FIRST_YEAR)


def _rows(z, limit):
    with z.open("xl/sharedStrings.xml") as fh:
        sst = [unescape("".join(T.findall(m))) for m in SI.findall(fh.read().decode("utf-8"))]
    rows, buf = [], ""
    with z.open("xl/worksheets/sheet1.xml") as fh:
        while len(rows) < limit + 1:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            buf += chunk.decode("utf-8", "ignore")
            parts = ROW.findall(buf)
            if not parts:
                continue
            buf = buf[buf.rfind("</row>") + 6 :]
            for r in parts:
                vals = {}
                for col, attrs, inner in CELL.findall(r):
                    v = re.search(r"<v>(.*?)</v>", inner or "", re.S)
                    if v is None:
                        t = T.search(inner or "")
                        val = unescape(t.group(1)) if t else ""
                    else:
                        val = sst[int(v.group(1))] if 't="s"' in attrs else v.group(1)
                    vals[_col(col)] = val
                rows.append([vals.get(i, "") for i in range(max(vals) + 1)] if vals else [])
    return rows[: limit + 1]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    last = _latest_year()
    if limit is not None:
        z = http.open_remote_zip(URL % last)
        rows = _rows(z, limit)
        dest = out_dir / ("fts_%d_sample.tsv" % last)
        with open(dest, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write("\t".join(c.replace("\t", " ").replace("\n", " ") for c in r) + "\n")
        return {"files": [str(dest)], "records": len(rows) - 1, "notes": "first %d rows of the %d workbook" % (len(rows) - 1, last)}
    files = []
    for y in range(last, FIRST_YEAR - 1, -1):
        dest = out_dir / ("%d_FTS_dataset_en.xlsx" % y)
        if not dest.exists():
            http.download(URL % y, dest)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d yearly workbooks" % len(files)}

"""Fetch census-btos: Census Business Trends and Outlook Survey (BTOS) estimates (national, state, sector, subsector, AI and WFH supplements).

https://www.census.gov/hfp/btos/downloads/{National,State,Sector,Subsector,URR,...}.xlsx : biweekly estimates of business conditions,
AI use, credit access, hiring and prices for about 1.2 million sampled employer firms. Each workbook is saved raw and converted to TSV (first sheet) with the standard library.

fetch(out_dir, limit=None)
  limit=N    -> sample: the National workbook, first N TSV rows, plus the raw xlsx
  limit=None -> all workbooks listed in WORKBOOKS (about 17 MB), raw xlsx plus full TSV, resumable
"""

import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from ofd import http

BASE = "https://www.census.gov/hfp/btos/downloads/"
WORKBOOKS = [
    "National",
    "State",
    "Sector",
    "Subsector",
    "URR",
    "AI_Supplement_Table",
    "AI_Supplement_Table_2026",
    "WFH_Supplement_Table",
    "AI26_URR",
]
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_first_sheet_rows(raw):
    """Yield rows (lists of str) of the first worksheet using zipfile and ElementTree only."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
    for _, row in ET.iterparse(z.open(sheet), events=("end",)):
        if row.tag != "{%s}row" % NS["m"]:
            continue
        cells = {}
        for c in row.findall("m:c", NS):
            v = c.find("m:v", NS)
            if v is None:
                t = c.find("m:is", NS)
                val = "".join(x.text or "" for x in t.iter("{%s}t" % NS["m"])) if t is not None else ""
            elif c.get("t") == "s":
                val = shared[int(v.text)]
            else:
                val = v.text or ""
            cells[_col(c.get("r"))] = val.replace("\t", " ").replace("\n", " ")
        row.clear()
        yield [cells.get(i, "") for i in range(max(cells) + 1)] if cells else []


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    names = WORKBOOKS[:1] if limit is not None else WORKBOOKS
    for name in names:
        xl = out_dir / (name + ".xlsx")
        if not xl.exists():
            http.download(BASE + name + ".xlsx", xl)
        tsv = out_dir / (name + ".tsv")
        n = 0
        with tsv.open("w", encoding="utf-8") as fh:
            for row in xlsx_first_sheet_rows(xl.read_bytes()):
                fh.write("\t".join(row) + "\n")
                n += 1
                if limit is not None and n >= limit:
                    break
        rows += n
        files += [str(xl), str(tsv)]
    return {"files": files, "records": rows, "notes": "%d workbooks converted to TSV (first sheet)" % len(names)}

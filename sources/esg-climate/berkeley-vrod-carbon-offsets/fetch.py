"""Fetch berkeley-vrod-carbon-offsets: Berkeley Carbon Trading Project's Voluntary Registry Offsets Database (VROD):
every project listed by the five voluntary carbon registries (Verra VCS, Gold Standard, American Carbon Registry, Climate
Action Reserve, ART) with developer, country, type, issued / retired credits by vintage and status.

The newest release is an Excel workbook linked from the project page; it is downloaded as published and its
sheets (PROJECTS, Credits by Vintage, Column Descriptions, README) are converted to CSV with the standard library.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: same download, first N data rows written per sheet
  limit=None -> all rows of the sheets
"""

import csv
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from ofd import http

PAGE = "https://gspp.berkeley.edu/research-and-impact/centers/cepp/projects/berkeley-carbon-trading-project/offsets-database"
ROOT = "https://gspp.berkeley.edu"
KEEP = ("READ FIRST", "PROJECTS", "Credits by Vintage", "Column Descriptions", "FAQ")
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def sheets(path):
    """Yield (sheet name, row iterator) for the sheets of an xlsx, in workbook order."""
    z = zipfile.ZipFile(path)
    strings = []
    for _, si in ET.iterparse(z.open("xl/sharedStrings.xml")):
        if si.tag == M + "si":
            strings.append("".join(t.text or "" for t in si.iter(M + "t")))
            si.clear()
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    for s in wb.find(M + "sheets"):
        target = rels[s.get(R + "id")].lstrip("/")
        yield s.get("name"), _rows(z, target if target.startswith("xl/") else "xl/" + target, strings)


def _rows(z, member, strings):
    with z.open(member) as fh:
        for _, row in ET.iterparse(fh):
            if row.tag != M + "row":
                continue
            vals = {}
            for c in row.findall(M + "c"):
                v = c.find(M + "v")
                if c.get("t") == "s" and v is not None:
                    text = strings[int(v.text)]
                elif c.get("t") == "inlineStr":
                    text = "".join(t.text or "" for t in c.iter(M + "t"))
                else:
                    text = v.text if v is not None else ""
                vals[_col(c.get("r"))] = text
            yield [vals.get(i, "") for i in range(max(vals) + 1)] if vals else []
            row.clear()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(PAGE)
    links = re.findall(r'href="(/assets/uploads/page/Voluntary-Registry-Offsets-Database--v(\d{4}-\d{2})[^"]*\.xlsx)"', page)
    if not links:
        raise http.FetchError("no VROD workbook link found on " + PAGE)
    href, version = max(links, key=lambda x: x[1])
    raw = out_dir / ("VROD-v%s.xlsx" % version)
    if not raw.exists():
        http.download(ROOT + href, raw, timeout=300)
    files, records = [str(raw)], 0
    for name, rows in sheets(raw):
        if name not in KEEP:
            continue
        dest = out_dir / (re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") + ".csv")
        with open(dest, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            for i, row in enumerate(rows):
                if limit is not None and i > limit:
                    break
                w.writerow(row)
                records += 1 if i else 0
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "VROD v%s; sheets converted to CSV" % version}

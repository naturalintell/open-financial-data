"""Fetch sbti-targets: Science Based Targets initiative company and target data (companies-excel, targets-excel).

Downloads the official Excel exports (about 2-4 MB each) and converts the first worksheet of each to CSV
with the standard library (xlsx is a zip of XML). The raw .xlsx is kept next to the CSV.

fetch(out_dir, limit=None)
  limit=N    -> same requests, but only the first N data rows are written to each CSV
  limit=None -> all rows
"""

import csv
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from ofd import http

BASE = "https://files.sciencebasedtargets.org/production/files/"
FILES = ["companies-excel.xlsx", "targets-excel.xlsx", "Alpha-Dashboard-Data-Dictionary.xlsx"]
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_rows(path):
    """Yield rows (lists of str) of the first worksheet."""
    with zipfile.ZipFile(path) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                strings.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
        with z.open(sheet) as fh:
            for _, row in ET.iterparse(fh):
                if not row.tag.endswith("}row"):
                    continue
                vals = {}
                for c in row.findall("m:c", NS):
                    v = c.find("m:v", NS)
                    inline = c.find("m:is", NS)
                    if c.get("t") == "s" and v is not None:
                        text = strings[int(v.text)]
                    elif inline is not None:
                        text = "".join(t.text or "" for t in inline.iter("{%s}t" % NS["m"]))
                    else:
                        text = v.text if v is not None else ""
                    vals[_col(c.get("r"))] = text
                yield [vals.get(i, "") for i in range(max(vals) + 1)] if vals else []
                row.clear()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name in FILES:
        raw = out_dir / name
        http.download(BASE + name, raw, resume=False)
        csv_path = raw.with_suffix(".csv")
        n = 0
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            for i, row in enumerate(xlsx_rows(raw)):
                if limit is not None and i > limit:
                    break
                w.writerow(row)
                n += 1 if i else 0
        files += [str(raw), str(csv_path)]
        total += n
    return {"files": files, "records": total, "notes": "3 workbooks converted to CSV"}

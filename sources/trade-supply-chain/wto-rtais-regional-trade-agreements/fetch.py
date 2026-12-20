"""Fetch wto-rtais-regional-trade-agreements: WTO Regional Trade Agreements Information System (RTA-IS) master list.

The RTA-IS public site exports the list of every regional trade agreement notified to the WTO (about 380 in
force, 800+ notifications including accessions) as an xlsx: RTA id, name, coverage (goods / services /
goods and services), type (FTA, customs union, economic integration agreement, partial scope), notification
under GATT XXIV / Enabling Clause / GATS V, signature and entry-into-force dates, parties, current status.
The raw xlsx is saved together with a CSV flattening of its sheets (xlsx is plain zip + XML, parsed with the
standard library).

fetch(out_dir, limit=None): limit is ignored (the file is about 200 KB).
"""

import csv
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ofd import http

BASE = "https://rtais.wto.org/UI/"
EXPORTS = {"AllRTAs.xlsx": "ExportAllRTAList.aspx"}
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_to_csv(path, out_prefix):
    outs = []
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        sheets = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))
        for i, name in enumerate(sheets, 1):
            root = ET.fromstring(z.read(name))
            rows = []
            for r in root.iter("{%s}row" % NS["m"]):
                vals = {}
                for c in r.findall("m:c", NS):
                    v = c.find("m:v", NS)
                    t = c.get("t")
                    if t == "inlineStr":
                        txt = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
                    elif v is None:
                        continue
                    elif t == "s":
                        txt = shared[int(v.text)]
                    else:
                        txt = v.text
                    vals[_col(c.get("r"))] = txt
                if vals:
                    rows.append([vals.get(k, "") for k in range(max(vals) + 1)])
            dest = Path("%s_sheet%d.csv" % (out_prefix, i))
            with open(dest, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerows(rows)
            outs.append((dest, len(rows)))
    return outs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for fname, page in EXPORTS.items():
        dest = out_dir / fname
        http.download(BASE + page, dest, resume=False)
        if dest.read_bytes()[:2] != b"PK":
            raise http.FetchError("%s did not return an xlsx" % page, None, BASE + page)
        files.append(str(dest))
        for p, rows in xlsx_to_csv(dest, str(out_dir / fname.rsplit(".", 1)[0])):
            files.append(str(p))
            n += max(0, rows - 1)
    return {"files": files, "records": n, "notes": "RTA master list exported by rtais.wto.org, flattened to csv"}

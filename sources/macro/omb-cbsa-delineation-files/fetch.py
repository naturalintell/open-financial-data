"""Fetch omb-cbsa-delineation-files: OMB metropolitan/micropolitan (CBSA) delineations 1950-2023.

The Census Bureau hosts every OMB delineation file under
https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/<year>/
(<year>/delineation-files/ for 2013 onward, <year>/historical-delineation-files/ for older vintages,
2003/99-msa-to-03-cbsa/ for the 1999 MSA to 2003 CBSA bridge). List 1 = CBSA/MD/CSA to county, list 2 = principal
cities, list 3 = CBSA to county subdivision (NECTA), list 4 = CSA components.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest delineation vintage only (2023 lists 1 and 2), saved raw and as CSV,
                each CSV cut to N rows
  limit=None -> every spreadsheet/text/csv file in every year folder, saved raw; .xlsx files are also written
                as CSV via the standard library (legacy .xls are saved as-is: they need xlrd/pandas)
"""

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/"
KEEP = re.compile(r".*\.(xlsx?|csv|txt)$", re.I)
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _links(url):
    html = http.get_text(url)
    return [h for h in re.findall(r'href="([^"?][^"]*)"', html) if not h.startswith(("/", "http", "#", "?"))]


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_to_csv(raw, max_rows=None):
    import csv

    zf = zipfile.ZipFile(io.BytesIO(raw))
    shared = []
    if "xl/sharedStrings.xml" in zf.namelist():
        for si in ET.fromstring(zf.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    sheet = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet"))[0]
    out = io.StringIO()
    w = csv.writer(out)
    count = 0
    for row in ET.fromstring(zf.read(sheet)).iter("{%s}row" % NS["m"]):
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
            cells[_col(c.get("r"))] = val
        if cells:
            w.writerow([cells.get(i, "") for i in range(max(cells) + 1)])
            count += 1
            if max_rows and count > max_rows:
                break
    return out.getvalue(), count


def _find_files(year_url, depth=0):
    found = []
    for h in _links(year_url):
        if h.endswith("/"):
            if depth < 2:
                found += _find_files(year_url + h, depth + 1)
        elif KEEP.match(h):
            found.append(year_url + h)
    return found


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = sorted((h.rstrip("/") for h in _links(BASE) if re.fullmatch(r"\d{4}/", h)), reverse=True)
    if limit is not None:
        urls = _find_files(BASE + years[0] + "/")
    else:
        urls = []
        for y in years:
            urls += _find_files(BASE + y + "/")
    files, rows = [], 0
    for url in urls:
        rel = url[len(BASE) :].replace("/delineation-files/", "_").replace("/historical-delineation-files/", "_").replace("/", "_")
        raw_path = out_dir / rel
        if limit is None and raw_path.exists():
            files.append(str(raw_path))
            continue
        raw = http.get(url).content
        if limit is None:
            raw_path.write_bytes(raw)
            files.append(str(raw_path))
        if url.lower().endswith(".xlsx"):
            text, n = xlsx_to_csv(raw, limit)
            csv_path = out_dir / (rel + ".csv")
            csv_path.write_text(text, encoding="utf-8")
            files.append(str(csv_path))
            rows += n
        elif limit is not None and url.lower().endswith((".csv", ".txt")):
            (out_dir / rel).write_bytes(raw[: limit * 200])
            files.append(str(out_dir / rel))
    return {"files": files, "records": rows, "notes": "%d source files across %d year folders" % (len(urls), len(years))}

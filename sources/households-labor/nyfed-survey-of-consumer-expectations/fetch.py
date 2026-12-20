"""Fetch nyfed-survey-of-consumer-expectations: NY Fed Survey of Consumer Expectations (SCE) microdata and module files.

The NY Fed publishes the SCE as Excel workbooks under
https://www.newyorkfed.org/medialibrary/interactives/sce/sce/downloads/data/ :
  frbny-sce-public-microdata-*.xlsx      monthly core survey microdata (inflation, earnings, job-loss, spending, credit
                                         expectations per respondent), split by period (13-16, 17-19, 20-24, latest)
  frbny-sce-data.xlsx                    published aggregate series
  frbny-sce-credit-access-*.xlsx, sce_public_hh-finance_quarterly_microdata.xlsx, frbny-sce-housing-survey-*.xlsx,
  sce-job-search-*.xlsx, frbbos-siwp-*.xlsx   topical modules
Workbook links are scraped from the SCE page and the data bank page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: downloads the newest core microdata workbook, writes its first N rows as CSV
                (parsed with the standard library: zipfile + XML) and removes the workbook
  limit=None -> every SCE workbook linked from the two pages, saved as-is (resumable)
"""

import csv
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ofd import http

SITE = "https://www.newyorkfed.org"
PAGES = [SITE + "/microeconomics/sce", SITE + "/microeconomics/databank.html"]
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _links():
    seen = {}
    for p in PAGES:
        for href in re.findall(r'["\'(]([^"\' ()]*interactives/sce/[^"\' ()]*\.xlsx)', http.get_text(p)):
            seen[href.split("/")[-1]] = href
    return seen


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _xlsx_rows(path, limit):
    """First `limit` rows of the first worksheet, as lists of strings (no third-party parser)."""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for _, el in ET.iterparse(z.open("xl/sharedStrings.xml")):
            if el.tag == M + "si":
                shared.append("".join(t.text or "" for t in el.iter(M + "t")))
                el.clear()
    sheet = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))[0]
    out = 0
    for _, el in ET.iterparse(z.open(sheet)):
        if el.tag == M + "row":
            row = []
            for c in el.findall(M + "c"):
                i = _col(c.get("r"))
                row += [""] * (i - len(row))
                v = c.find(M + "v")
                if v is None:
                    isel = c.find(M + "is")
                    row.append("".join(t.text or "" for t in isel.iter(M + "t")) if isel is not None else "")
                else:
                    row.append(shared[int(v.text)] if c.get("t") == "s" else (v.text or ""))
            yield row
            el.clear()
            out += 1
            if out >= limit:
                return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    files, rows = [], 0
    if limit is not None:
        name = "frbny-sce-public-microdata-latest.xlsx"
        tmp = out_dir / name
        http.download(SITE + links[name], tmp)
        dest = out_dir / "frbny-sce-public-microdata-latest_head.csv"
        with open(dest, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            for r in _xlsx_rows(tmp, limit):
                w.writerow(r)
                rows += 1
        tmp.unlink()
        return {"files": [str(dest)], "records": rows, "notes": "%d SCE workbooks linked in total" % len(links)}
    for name, href in sorted(links.items()):
        dest = out_dir / name
        if not dest.exists():
            http.download(SITE + href, dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d workbooks" % len(files)}

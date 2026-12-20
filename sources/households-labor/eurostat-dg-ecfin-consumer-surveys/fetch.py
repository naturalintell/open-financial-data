"""Fetch eurostat-dg-ecfin-consumer-surveys: European Commission (DG ECFIN) harmonised Business and Consumer Surveys, monthly time series.

Zip files under https://ec.europa.eu/economy_finance/db_indicators/surveys/documents/series/nace2_ecfin_{yymm}/ each hold one xlsx: consumer confidence and its
sub-questions (financial situation, unemployment expectations, major purchases, inflation expectations), industry, services, retail, construction confidence,
economic sentiment indicator, uncertainty, labour hoarding, for EU, euro area and each member state. The fetcher parses the download page for the current
folder, saves each zip and converts every worksheet to TSV with the standard library.

fetch(out_dir, limit=None)
  limit=N    -> sample: consumer_total_sa_nace2 only, first N rows of each worksheet
  limit=None -> every zip linked on the page (about 25 zips, 30 MB), raw plus TSV, resumable
"""

import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from ofd import http

PAGE = "https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/business-and-consumer-surveys/download-business-and-consumer-survey-data/time-series_en"
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS = {"m": M[1:-1]}


def _links():
    html = http.get_text(PAGE)
    urls = re.findall(r'href="(https://ec\.europa\.eu/economy_finance/db_indicators/surveys/documents/series/[^"]+\.zip)"', html)
    return list(dict.fromkeys(u for u in urls if "/series/archive/" not in u and "potentially_redundant" not in u))


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_sheets(raw):
    """Yield (sheet name, row iterator) for every worksheet, standard library only."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(M + "t")))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    names = [s.get("name") for s in wb.find("m:sheets", NS)]
    paths = sorted(
        (n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0])
    )

    def rows(path):
        for _, row in ET.iterparse(z.open(path), events=("end",)):
            if row.tag != M + "row":
                continue
            cells = {}
            for c in row.findall("m:c", NS):
                v = c.find("m:v", NS)
                if v is None:
                    continue
                val = shared[int(v.text)] if c.get("t") == "s" else (v.text or "")
                cells[_col(c.get("r"))] = val.replace("\t", " ").replace("\n", " ")
            row.clear()
            yield [cells.get(i, "") for i in range(max(cells) + 1)] if cells else []

    for name, path in zip(names, paths):
        yield name, rows(path)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = _links()
    if limit is not None:
        urls = [u for u in urls if u.endswith("/consumer_total_sa_nace2.zip")] or urls[:1]
    files, rows = [], 0
    for url in urls:
        stem = url.rsplit("/", 1)[1][:-4]
        zdest = out_dir / (stem + ".zip")
        if not zdest.exists():
            http.download(url, zdest)
        tsv = out_dir / (stem + ".tsv")
        if limit is None and tsv.exists():
            files += [str(zdest), str(tsv)]
            continue
        z = zipfile.ZipFile(zdest)
        raw = z.read([n for n in z.namelist() if n.endswith(".xlsx")][0])
        with tsv.open("w", encoding="utf-8") as fh:
            for name, it in xlsx_sheets(raw):
                for i, row in enumerate(it):
                    if limit is not None and i >= limit:
                        break
                    fh.write(name + "\t" + "\t".join(row) + "\n")
                    rows += 1
        files += [str(zdest), str(tsv)]
    return {
        "files": files,
        "records": rows,
        "notes": "%d zips; each worksheet converted to TSV with the sheet name as first column" % len(urls),
    }

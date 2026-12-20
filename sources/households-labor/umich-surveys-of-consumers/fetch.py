"""Fetch umich-surveys-of-consumers: University of Michigan Surveys of Consumers (consumer sentiment).

https://data.sca.isr.umich.edu/ publishes without login:
  tables.php           index of ~200 time-series / cross-section tables as .xls (legacy Excel, link carries a per-file key
                       that is read from the page, so it must be scraped fresh each run) and PDF
  reports.php?year=Y   monthly survey reports and commentary as PDF (fetchdoc.php?docid=N), 1978-present, ~40 documents a year
Respondent-level microdata sits behind the data-archive (login / sponsor access) and is NOT fetched here.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ceil(N/2) .xls tables from the tables page and the N newest report PDFs
  limit=None -> every .xls table linked on tables.php and every report PDF for every year (resumable)
"""

import html
import re
from pathlib import Path

from ofd import http

B = "https://data.sca.isr.umich.edu/"


def _tables():
    page = http.get_text(B + "tables.php")
    return sorted({html.unescape(x) for x in re.findall(r'get-table\.php\?[^"\']+', page) if "f=xls" in x})


def _report_docs(year):
    page = http.get_text(B + "reports.php?year=%d" % year, retries=2)
    return sorted(set(re.findall(r"fetchdoc\.php\?docid=(\d+)", page)), key=int, reverse=True)


def _report_years():
    page = http.get_text(B + "reports.php")
    return sorted({int(y) for y in re.findall(r"reports\.php\?year=(\d{4})", page)}, reverse=True)


def _name_for(href):
    m = re.search(r"c=(\w+)&y=(\d+)&m=(\d+)&n=(\w+)", href)
    return "table_%s_%s_%02d_%s.xls" % (m.group(1), m.group(2), int(m.group(3)), m.group(4)) if m else href[-40:] + ".xls"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    tables = _tables()
    docs_wanted = []
    for year in _report_years():
        for d in _report_docs(year):
            docs_wanted.append((year, d))
        if limit is not None and len(docs_wanted) >= limit:
            break
    if limit is not None:
        tables = tables[: (limit + 1) // 2]
        docs_wanted = docs_wanted[:limit]
    for href in tables:
        dest = out_dir / "tables" / _name_for(href)
        if not dest.exists():
            http.download(B + href, dest)
        files.append(str(dest))
    for year, d in docs_wanted:
        dest = out_dir / "reports" / str(year) / ("doc_%s.pdf" % d)
        if not dest.exists():
            http.download(B + "fetchdoc.php?docid=%s" % d, dest)
        files.append(str(dest))
    return {
        "files": files[:20],
        "records": len(files),
        "notes": "%d tables and %d report PDFs (sample); tables page lists %d xls" % (len(tables), len(docs_wanted), len(_tables())),
    }

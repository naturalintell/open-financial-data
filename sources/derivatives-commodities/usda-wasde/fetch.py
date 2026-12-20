"""Fetch usda-wasde: every World Agricultural Supply and Demand Estimates (WASDE) report, 1973-present.

The monthly WASDE is USDA's official forecast of supply, use and prices for US and world grains,
oilseeds, cotton, sugar, meat and dairy; it is the single most market-moving agricultural report.
The USDA ESMIS publication page lists every release with its files (txt, xml, xls, pdf):
  https://esmis.nal.usda.gov/publication/world-agricultural-supply-and-demand-estimates?date=YYYY-MM
The month dropdown on that page enumerates all months with a release. For each release this fetcher
saves one edition: the plain-text file (.txt, 1995-2011 and 2017-present), else the XML edition
(2012-2016, which have no txt), else the PDF (1973-1994 scans, 1993-1994 included). The xml/xls/pdf
editions of recent releases repeat the same tables as the txt and are not fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent months that have a release
  limit=None -> every month back to 1973-09 (about 650 index requests, 700 releases, resumable)
The keyed ESMIS API (usda.library.cornell.edu / esmis.nal.usda.gov/api) is not used.
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://esmis.nal.usda.gov"
PAGE = BASE + "/publication/world-agricultural-supply-and-demand-estimates"
ROW = re.compile(r'<time datetime="(\d{4}-\d{2}-\d{2})[^"]*">.*?</td>(.*?)</tr>', re.S)
HREF = re.compile(r'href="(/sites/default/release-files/[^"]+\.(txt|xml|pdf|xls))"')


def months():
    html = http.get_text(PAGE)
    opts = re.findall(r'<option value="(\d{4}-\d{2})"', html)
    return sorted(set(opts), reverse=True)


def releases(month):
    html = http.get_text(PAGE, params={"date": month})
    body = html.split("<tbody>", 1)[-1].split("</tbody>", 1)[0]  # table only; the sidebar repeats the latest release
    out = []
    for day, cell in ROW.findall(body):
        links = {ext: path for path, ext in HREF.findall(cell)}
        out.append((day, links))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nrel, nbytes = [], 0, 0
    ms = months()
    if not ms:
        raise RuntimeError("no month options on %s (page layout changed?)" % PAGE)
    done_months = 0
    for month in ms:
        if limit is not None and done_months >= limit:
            break
        rels = releases(month)
        if not rels:
            continue
        done_months += 1
        for day, links in rels:
            exts = [next((e for e in ("txt", "xml", "pdf") if e in links), None)]  # best single edition per release
            exts = [e for e in exts if e]
            for ext in exts:
                dest = out_dir / ("wasde_%s.%s" % (day, ext))
                if not dest.exists():
                    http.download(BASE + links[ext], dest, retries=2)
                files.append(str(dest))
                nbytes += dest.stat().st_size
            nrel += 1
    return {
        "files": files[:40],
        "records": nrel,
        "notes": "%d releases from %d months (of %d listed), %d bytes" % (nrel, done_months, len(ms), nbytes),
    }

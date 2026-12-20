"""Fetch boe-millennium-macro-data: Bank of England "A millennium of macroeconomic data for the UK" (Thomas and Dimsdale).

One 27 MB workbook (xlsx = zip) with annual and quarterly/monthly UK series from 1209: GDP, prices, wages, interest rates,
Bank Rate, money, public finances, banking and trade. The xlsx URL is discovered from the research-datasets page.

fetch(out_dir, limit=None)
  limit=N    -> sample: read workbook.xml, sharedStrings.xml and the first N-1 worksheets straight out of the remote zip
                with HTTP Range requests (no full download), saved as xml
  limit=None -> download the whole xlsx (27 MB, resumable)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.bankofengland.co.uk/statistics/research-datasets"
FALLBACK = (
    "https://www.bankofengland.co.uk/-/media/boe/files/statistics/research-datasets/a-millennium-of-macroeconomic-data-for-the-uk.xlsx"
)


def _url():
    html = http.get_text(PAGE)
    for m in re.findall(r'href="([^"]*millennium[^"]*\.xlsx)"', html, re.I):
        return m if m.startswith("http") else "https://www.bankofengland.co.uk" + m
    return FALLBACK


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    url = _url()
    if limit is None:
        dest = out_dir / "millennium-of-macroeconomic-data.xlsx"
        if not dest.exists():
            http.download(url, dest, timeout=600)
        return {"files": [str(dest)], "records": 1, "notes": "full workbook %d bytes" % dest.stat().st_size}
    z = http.open_remote_zip(url)
    names = z.namelist()
    want = [n for n in names if n in ("xl/workbook.xml", "xl/sharedStrings.xml")]
    # skip the cover and note sheets (a few KB) so the sample holds real data series
    sheets = [i for i in z.infolist() if re.match(r"xl/worksheets/sheet\d+\.xml$", i.filename) and i.file_size > 100_000]
    want += [i.filename for i in sheets][: max(0, limit - 1)]
    files, rows = [], 0
    for n in want:
        dest = out_dir / n.replace("/", "__")
        with z.open(n) as fh:
            data = fh.read(3_000_000)
        dest.write_bytes(data)
        rows += data.count(b"<row")
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d members of %d read by range from %s" % (len(want), len(names), url)}

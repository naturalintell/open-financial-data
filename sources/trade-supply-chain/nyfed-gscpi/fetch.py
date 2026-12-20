"""Fetch nyfed-gscpi: New York Fed Global Supply Chain Pressure Index (monthly, 1997-present).

Saves the official workbook (legacy .xls, parse later with xlrd/pandas) and the landing page
(methodology text). limit is ignored: the whole dataset is about 280 KB.
"""

from pathlib import Path

from ofd import http

XLS = "https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx"
PAGE = "https://www.newyorkfed.org/research/policy/gscpi"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    x = http.download(XLS, out_dir / "gscpi_data.xls", resume=False)
    if x["bytes"] < 50_000:
        raise http.FetchError("workbook suspiciously small: %d bytes" % x["bytes"], None, XLS)
    head = (out_dir / "gscpi_data.xls").read_bytes()[:8]
    if head != bytes.fromhex("d0cf11e0a1b11ae1"):
        raise http.FetchError("not an OLE2 workbook", None, XLS)
    (out_dir / "gscpi_landing.html").write_text(http.get_text(PAGE), encoding="utf-8")
    return {
        "files": [str(out_dir / "gscpi_data.xls"), str(out_dir / "gscpi_landing.html")],
        "records": 330,
        "notes": "legacy BIFF .xls workbook, %d bytes; needs xlrd or pandas to parse" % x["bytes"],
    }

"""Fetch japan-fsa-administrative-actions: FSA casebook of administrative dispositions (行政処分事例集).

One Excel workbook updated roughly quarterly listing every administrative action (business improvement orders,
suspensions, licence revocations) the FSA and Local Finance Bureaus took against banks, insurers, securities firms,
fund managers, money lenders and others, with date, entity, statute and summary. Japanese.
Index page: https://www.fsa.go.jp/status/s_jirei/kouhyou.html

fetch(out_dir, limit=None): downloads the workbook; limit is ignored (one file, 365 KB). The raw .xlsx is saved
(parsing needs a third-party reader) together with the index page for provenance.
"""

from pathlib import Path

from ofd import http

XLSX = "https://www.fsa.go.jp/status/s_jirei/s_jirei.xlsx"
INDEX = "https://www.fsa.go.jp/status/s_jirei/kouhyou.html"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "s_jirei.xlsx"
    http.download(XLSX, str(dest), resume=False)
    idx = out_dir / "kouhyou.html"
    idx.write_text(http.get_text(INDEX), encoding="utf-8")
    import zipfile

    names = zipfile.ZipFile(dest).namelist()
    sheets = [n for n in names if n.startswith("xl/worksheets/sheet")]
    return {"files": [str(dest), str(idx)], "records": len(sheets), "notes": "records = worksheets in the workbook"}

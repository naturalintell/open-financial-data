"""Fetch ssbci-transactions-dataset: Treasury's transaction-level SSBCI data (2011-2016).

One CSV (about 22k transactions: loans, guarantees, venture capital investments) plus four PDFs
(definitions, documentation, publication narrative, release protocol). All on home.treasury.gov.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~N rows of the CSV (cut at a line boundary) and the four PDFs
  limit=None -> the whole CSV and PDFs
"""

from pathlib import Path

from ofd import http

BASE = "https://home.treasury.gov/system/files/256/"
CSV = "SSBCI-Transactions-Dataset.csv"
DOCS = [
    "SSBCI-Data-Definitions.pdf",
    "SSBCI-Data-Documentation.pdf",
    "SSBCI-Data-Publication-Narrative.pdf",
    "SSBCI-Data-Release-Protocol.pdf",
]
BYTES_PER_ROW = 300


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / CSV
    if limit:
        http.download(BASE + CSV, dest, max_bytes=limit * BYTES_PER_ROW, resume=False)
        data = dest.read_bytes()
        dest.write_bytes(data[: data.rfind(b"\n") + 1])
    elif not dest.exists():
        http.download(BASE + CSV, dest)
    files = [str(dest)]
    for name in DOCS:
        p = out_dir / name
        if not p.exists():
            http.download(BASE + name, p)
        files.append(str(p))
    rows = max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "transaction rows in CSV; 4 documentation PDFs"}

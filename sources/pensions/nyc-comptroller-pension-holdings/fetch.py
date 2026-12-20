"""Fetch nyc-comptroller-pension-holdings: NYC Comptroller's pension fund holdings and proxy votes (NYC Open Data / Socrata).

Datasets on data.cityofnewyork.us (keyless SODA API, paged with $limit/$offset ordered by :id):
  p3e6-t4zv NYCERS holdings     5u2d-n46s Teachers (TRS) holdings    dy3p-ay2d Police (POLICE) holdings
  95aa-k2ka Fire (FIRE) holdings   fypi-ruxh BERS holdings
  fpxc-zjtm Proxy Voting Records (every proposal voted by the five systems, with ISIN/ticker)
  rh3d-kgz3 Five-System Asset Allocation Chart     95bz-ea2t NYC Pension Expenses
One CSV per dataset, written in numbered page files so a long run can resume.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of every dataset (one request each)
  limit=None -> every row of every dataset, 50,000 rows per request (resumable by page file)
"""

from pathlib import Path

from ofd import http

BASE = "https://data.cityofnewyork.us/resource/%s.csv"
DATASETS = {
    "nycers-holdings": "p3e6-t4zv",
    "trs-holdings": "5u2d-n46s",
    "police-holdings": "dy3p-ay2d",
    "fire-holdings": "95aa-k2ka",
    "bers-holdings": "fypi-ruxh",
    "proxy-voting-records": "fpxc-zjtm",
    "five-system-asset-allocation": "rh3d-kgz3",
    "pension-expenses": "95bz-ea2t",
}
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name, ds in DATASETS.items():
        (out_dir / name).mkdir(exist_ok=True)
        offset, page = 0, 0
        while limit is None or offset < limit:
            size = PAGE if limit is None else min(PAGE, limit - offset)
            dest = out_dir / name / ("%s_%05d.csv" % (ds, page))
            if dest.exists() and limit is None:
                n = dest.read_bytes().count(b"\n") - 1
            else:
                text = http.get_text(BASE % ds, params={"$limit": size, "$offset": offset, "$order": ":id"}, timeout=180)
                if not text.startswith('"'):
                    raise http.FetchError("unexpected Socrata response for %s: %r" % (ds, text[:120]), None, BASE % ds)
                dest.write_text(text, encoding="utf-8")
                n = text.count("\n") - 1
            files.append(str(dest))
            rows += n
            if n < size:
                break
            offset += size
            page += 1
    return {"files": files[:20], "records": rows, "notes": "%d datasets" % len(DATASETS)}

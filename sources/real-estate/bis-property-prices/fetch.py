"""Fetch bis-property-prices: BIS residential (WS_SPP) and commercial (WS_CPP) property price statistics.

BIS bulk download endpoints (data.bis.org/static/bulk/) serve each dataflow as a zip of one CSV in column layout:
  WS_SPP_csv_col.zip   selected residential property prices (nominal, real, by country, ~60 economies)
  WS_CPP_csv_col.zip   commercial property prices
  limit=N    -> sample mode: first N files (zips are small, full download is one request each)
  limit=None -> both files
"""

from pathlib import Path

from ofd import http

BASE = "https://data.bis.org/static/bulk/"
FILES = ["WS_SPP_csv_col.zip", "WS_CPP_csv_col.zip"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name in FILES[: limit if limit else None]:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest)
        files.append(str(dest))
    import zipfile

    records = 0
    for f in files:
        with zipfile.ZipFile(f) as z:
            for m in z.namelist():
                with z.open(m) as fh:
                    records += sum(1 for _ in fh) - 1
    # also unpack the CSV next to the zip so the harness can measure tokens on text
    for f in list(files):
        with zipfile.ZipFile(f) as z:
            for m in z.namelist():
                d = Path(f).with_name(Path(f).stem + "__" + Path(m).name)
                if not d.exists():
                    d.write_bytes(z.read(m))
                files.append(str(d))
    return {"files": files, "records": records, "notes": "zip plus extracted CSV"}

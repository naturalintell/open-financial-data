"""Fetch bis-central-bank-speeches: BIS archive of central bankers' speeches (about 1996-present, ~120 banks).

BIS publishes the whole archive as one zip holding speeches.csv (url,title,description,date,text,author),
plus a zip per calendar year. Sample mode reads the first rows of speeches.csv out of the big zip with
HTTP Range requests (no full download); full mode downloads the complete zip (about 130 MB) and also
extracts speeches.csv.

fetch(out_dir, limit=None)
  limit=N    -> the first N speeches in the CSV
  limit=None -> speeches.zip (all years), resumable by skipping an existing file
"""

import csv
import io
import zipfile
from pathlib import Path

from ofd import http

ZIP = "https://www.bis.org/pages/download-central-bankers-speeches/speeches.zip"
FIELDS = ["url", "title", "description", "date", "text", "author"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv.field_size_limit(10**9)
    csv_path = out_dir / "speeches.csv"
    if limit is None:
        zpath = out_dir / "speeches.zip"
        if not zpath.exists():
            http.download(ZIP, zpath)
        with zipfile.ZipFile(zpath) as z:
            if not csv_path.exists():
                with z.open("speeches.csv") as src, open(csv_path, "wb") as dst:
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        dst.write(chunk)
        with open(csv_path, newline="", encoding="utf-8", errors="replace") as fh:
            n = sum(1 for _ in csv.DictReader(fh))
        return {"files": [str(zpath), str(csv_path)], "records": n, "notes": "full archive"}
    z = http.open_remote_zip(ZIP)
    want = max(300_000, limit * 25_000)
    with z.open("speeches.csv") as src:
        raw = src.read(want)
    text = raw.decode("utf-8", errors="replace")
    rows = []
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader)
    try:
        for row in reader:
            if len(row) == len(header):
                rows.append(row)
    except csv.Error:
        pass  # cut-off final quoted field
    rows = rows[:-1] if len(rows) > limit else rows  # last parsed row may be cut mid-field
    rows = rows[:limit]
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return {"files": [str(csv_path)], "records": len(rows), "notes": "first rows of speeches.csv read via Range from the remote zip"}

"""Fetch uk-fca-net-short-positions: FCA UK short selling register (aggregated net short positions and Reportable Shares List).

Static files under https://www.fca.org.uk/publication/:
  documents/aggregated-current-net-short-positions.csv   open aggregate positions >= 0.2% per issuer (ISIN)
  documents/aggregated-historic-net-short-positions.csv  every aggregate position that has closed, with the date it became historical
  documents/uk-reportable-shares-list.csv                shares in scope of the UK short selling regime
  data/short-positions-daily-update.xlsx                 the same register in workbook form (current and historic)
Refreshed each working day from 12:00 UK time.

fetch(out_dir, limit=None)
  limit is ignored: the whole dataset is four small files (4 MB), always fetched; existing files are skipped
"""

from pathlib import Path

from ofd import http

BASE = "https://www.fca.org.uk/publication/"
CSVS = [
    "documents/aggregated-current-net-short-positions.csv",
    "documents/aggregated-historic-net-short-positions.csv",
    "documents/uk-reportable-shares-list.csv",
]
XLSX = ["data/short-positions-daily-update.xlsx"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in CSVS + XLSX:
        dest = out_dir / name.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(BASE + name, dest)
        files.append(str(dest))
        if dest.suffix == ".csv":
            rows += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "%d files; refreshed every working day, so the historic file grows" % len(files)}

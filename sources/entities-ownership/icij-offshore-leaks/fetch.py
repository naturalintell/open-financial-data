"""Fetch icij-offshore-leaks: ICIJ Offshore Leaks Database (Panama, Paradise, Pandora, Offshore, Bahamas papers).

One zip (full-oldb.LATEST.zip, ~73 MB) of CSV graph tables: nodes-entities, nodes-officers,
nodes-intermediaries, nodes-addresses, nodes-others and relationships.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of every CSV in the zip, streamed with HTTP Range
  limit=None -> the complete zip (resumable), unzip later
"""

import io
from pathlib import Path

from ofd import http

URL = "https://offshoreleaks-data.icij.org/offshoreleaks/csv/full-oldb.LATEST.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "full-oldb.LATEST.zip"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": None, "notes": "full zip"}
    z = http.open_remote_zip(URL)
    files, rows = [], 0
    for info in z.infolist():
        if not info.filename.endswith(".csv"):
            continue
        dest = out_dir / info.filename
        n = 0
        with z.open(info) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                fh.write(line)
                if i >= limit:
                    break
                n = i
        files.append(str(dest))
        rows += n
    return {"files": files, "records": rows, "notes": "first %d rows of each of %d tables" % (limit, len(files))}

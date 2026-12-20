"""Fetch crs-reports: Congressional Research Service reports (EveryCRSReport.com archive).

CRS's own site (crsreports.congress.gov) is a search UI; EveryCRSReport.com republishes every report with
a bulk listing and per-report metadata, as described at https://www.everycrsreport.com/download.html:

  reports.csv                   number,url,sha1,latestPubDate,title,latestPDF,latestHTML (one row per report)
  reports/{number}.json         metadata with every version and its file names
  files/{date}_{number}_{sha1}.html   HTML fragment of one version (the PDF twin is not fetched here)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recently updated reports, every HTML version of each
  limit=None -> all reports, all versions (resumable: existing files are skipped)
"""

import csv
import io
import json
from pathlib import Path

from ofd import http

BASE = "https://www.everycrsreport.com/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "reports").mkdir(parents=True, exist_ok=True)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    listing = http.get(BASE + "reports.csv").content
    (out_dir / "reports.csv").write_bytes(listing)
    rows = list(csv.DictReader(io.StringIO(listing.decode("utf-8-sig"))))
    rows.sort(key=lambda r: r["latestPubDate"], reverse=True)
    if limit is not None:
        rows = rows[:limit]
    files, versions, nbytes = [], 0, 0
    for row in rows:
        meta_path = out_dir / "reports" / ("%s.json" % row["number"])
        if not meta_path.exists():
            meta_path.write_bytes(http.get(BASE + row["url"]).content)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        for v in meta.get("versions", []):
            for f in v.get("formats", []):
                if f.get("format") != "HTML":
                    continue
                dest = out_dir / f["filename"]
                if not dest.exists():
                    try:
                        http.download(BASE + f["filename"], dest)
                    except http.FetchError as e:
                        if e.status == 404:
                            continue
                        raise
                versions += 1
                nbytes += dest.stat().st_size
        files.append(str(meta_path))
    return {
        "files": files[:20],
        "records": versions,
        "notes": "%d reports, %d HTML versions, %.1f MB of HTML" % (len(rows), versions, nbytes / 1e6),
    }

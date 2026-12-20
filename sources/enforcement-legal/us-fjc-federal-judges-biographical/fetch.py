"""Fetch us-fjc-federal-judges-biographical: the Federal Judicial Center's Biographical Directory of Article III Federal Judges.

Static CSV files (keyless, updated whenever the FJC adds judges): one wide row per judge plus long-format tables for
federal service, education, professional career and other judicial service. Every judge carries `nid`/`jid` ids that
CourtListener's people tables also keep (fjc_id), which links judges to opinions, dockets and financial disclosures.

fetch(out_dir, limit=None)
  limit=N    -> the same files, but each cut to its header plus the first N data rows
  limit=None -> the complete files (about 12 MB in total; re-run to refresh)
"""

import csv
import io
from pathlib import Path

from ofd import http

BASE = "https://www.fjc.gov/sites/default/files/history/"
FILES = [
    "judges.csv",
    "federal-judicial-service.csv",
    "demographics.csv",
    "education.csv",
    "professional-career.csv",
    "other-federal-judicial-service.csv",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in FILES:
        dest = out_dir / name
        resp = http.get(BASE + name, timeout=120)
        text = resp.content.decode("utf-8-sig", errors="replace")
        n = max(0, len(list(csv.reader(io.StringIO(text)))) - 1)
        if limit is not None:
            reader = csv.reader(io.StringIO(text))
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            for i, row in enumerate(reader):
                if i > limit:
                    break
                w.writerow(row)
            text = buf.getvalue()
            n = min(n, limit)
        dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
        rows += n
    return {"files": files, "records": rows, "notes": "%d CSV tables, %d data rows in total" % (len(FILES), rows)}

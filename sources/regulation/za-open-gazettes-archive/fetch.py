"""Fetch za-open-gazettes-archive: Open Gazettes South Africa, 42,254 national and provincial government gazette issues, 1958-2021.

Index: https://archive.opengazettes.org.za/index/gazette-index-latest.jsonlines (JSON lines, about 30 MB: archive_url,
jurisdiction_code, publication_title, publication_date, pagecount, issue_number, ...). Each issue is a PDF at archive_url.
No keys. PDFs are saved raw; the later parsing step runs pdftotext (text PDFs; early scans carry an OCR layer).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N issues spread evenly over the date-sorted index and capped at 60 pages (index itself is downloaded in full, 30 MB)
  limit=None -> every issue PDF (resumable: existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

INDEX = "https://archive.opengazettes.org.za/index/gazette-index-latest.jsonlines"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = out_dir / "gazette-index-latest.jsonlines"
    if not idx.exists():
        http.download(INDEX, idx)
    rows = [json.loads(l) for l in idx.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows.sort(key=lambda r: r.get("publication_date") or "")
    pick = rows
    if limit is not None:
        cand = [r for r in rows if (r.get("pagecount") or 0) <= 60]
        step = max(1, len(cand) // max(1, limit))
        pick = cand[::step][:limit]
    files, n, nbytes = [str(idx)], 0, 0
    for r in pick:
        dest = out_dir / "pdf" / r["archive_path"]
        if not dest.exists():
            try:
                http.download(r["archive_url"], dest)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        n += 1
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d of %d indexed issues, %d bytes of PDF" % (n, len(rows), nbytes)}

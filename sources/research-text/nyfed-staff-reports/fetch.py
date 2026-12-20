"""Fetch nyfed-staff-reports: Federal Reserve Bank of New York Staff Reports (No. 1 to present) as PDFs.

PDFs live at /medialibrary/media/research/staff_reports/sr<N>.pdf. Numbers are continuous; unknown numbers
return the site's HTML page (status 200), so each candidate is checked for an application/pdf content type.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N reports
  limit=None -> every report from 1 to the newest, resumable (existing files are skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr%d.pdf"


def is_pdf(n):
    try:
        return "pdf" in http.head(BASE % n).get("content-type", "").lower()
    except http.FetchError:
        return False


def newest(start=1100, misses_allowed=12):
    top, misses, n = None, 0, start
    while misses < misses_allowed:
        if is_pdf(n):
            top, misses = n, 0
        else:
            misses += 1
        n += 1
    return top


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    top = newest()
    numbers = range(top, 0, -1)
    files, total, skipped = [], 0, 0
    for n in numbers:
        if limit is not None and len(files) >= limit:
            break
        dest = out_dir / ("sr%04d.pdf" % n)
        if not dest.exists():
            if not is_pdf(n):
                skipped += 1
                continue
            http.download(BASE % n, dest)
        files.append(str(dest))
        total += dest.stat().st_size
    return {
        "files": files[:60],
        "records": len(files),
        "notes": "newest report is sr%d; %d numbers without a PDF skipped; %.1f MB fetched" % (top, skipped, total / 1e6),
    }

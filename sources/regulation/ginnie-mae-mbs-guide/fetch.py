"""Fetch ginnie-mae-mbs-guide: Ginnie Mae MBS Guide (Handbook 5500.3 Rev. 1), chapter PDFs.

The guide sets the rules for issuers who pool FHA/VA/USDA/PIH mortgages into Ginnie Mae securities:
pooling eligibility, loan delivery, monthly pool and loan-level reporting, servicing transfers, defaults.
Chapters are served as PDFs under a stable legacy path; gaps in numbering return an HTML page and are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N chapter PDFs found
  limit=None -> every chapter PDF from 1 to MAX_CHAPTER (resumable)
Text extraction needs a PDF library; this fetcher saves the raw PDFs.
"""

from pathlib import Path

from ofd import http

URL = "https://www.ginniemae.gov/issuers/program_guidelines/MBSGuideLib/Chapter_%02d.pdf"
MAX_CHAPTER = 40


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for n in range(1, MAX_CHAPTER + 1):
        if limit and len(files) >= limit:
            break
        dest = out_dir / ("Chapter_%02d.pdf" % n)
        if dest.exists() and dest.stat().st_size > 1000:
            files.append(str(dest))
            total += dest.stat().st_size
            continue
        try:
            r = http.get(URL % n, timeout=120)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        if not r.content.startswith(b"%PDF"):
            continue  # numbering gap: server returns an HTML page
        dest.write_bytes(r.content)
        files.append(str(dest))
        total += len(r.content)
    if not files:
        raise http.FetchError("no MBS Guide chapter PDFs found")
    return {"files": files, "records": len(files), "notes": "%d chapter PDFs, %.1f MB" % (len(files), total / 1e6)}

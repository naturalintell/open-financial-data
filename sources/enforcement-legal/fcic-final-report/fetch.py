"""Fetch fcic-final-report: The Financial Crisis Inquiry Report (January 2011): final report, conclusions and the two dissents.

Fixed list of PDF URLs (all verified live with HTTP 200). Files are saved with their original names.

fetch(out_dir, limit=None)
  limit=N    -> the first N PDFs of the list, each capped at 6 MB
  limit=None -> every PDF in full (resumable: existing files are skipped)
"""

from pathlib import Path

from ofd import http

URLS = [
    "https://www.govinfo.gov/content/pkg/GPO-FCIC/pdf/GPO-FCIC.pdf",
    "https://fcic-static.law.stanford.edu/cdn_media/fcic-reports/fcic_final_report_conclusions.pdf",
    "https://fcic-static.law.stanford.edu/cdn_media/fcic-reports/fcic_final_report_hennessey_holtz-eakin_thomas_dissent.pdf",
    "https://fcic-static.law.stanford.edu/cdn_media/fcic-reports/fcic_final_report_wallison_dissent.pdf",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = URLS[:limit] if limit is not None else URLS
    files, nbytes = [], 0
    for url in todo:
        dest = out_dir / url.rsplit("/", 1)[1].replace("%20", "_")
        if not dest.exists():
            http.download(url, dest, max_bytes=6_000_000 if limit is not None else None)
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": len(todo), "notes": "%d PDFs, %d bytes" % (len(todo), nbytes)}

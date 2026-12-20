"""Fetch lehman-examiner-report: Report of Anton R. Valukas, Examiner, in re Lehman Brothers Holdings Inc. Chapter 11 (9 volumes, 2010), mirrored by Stanford.

Fixed list of PDF URLs (all verified live with HTTP 200). Files are saved with their original names.

fetch(out_dir, limit=None)
  limit=N    -> the first N PDFs of the list, each capped at 6 MB
  limit=None -> every PDF in full (resumable: existing files are skipped)
"""

from pathlib import Path

from ofd import http

URLS = [
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%201.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%202.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%203.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%204.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%205.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%206%20-%20APPENDIX%201.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%207%20-%20APPENDICES%202-7.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%208%20-%20APPENDICES%208-22.pdf",
    "https://web.stanford.edu/~jbulow/Lehmandocs/VOLUME%209%20-%20APPENDICES%2023-34.pdf",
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

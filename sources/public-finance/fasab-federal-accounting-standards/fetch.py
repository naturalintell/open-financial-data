"""Fetch fasab-federal-accounting-standards: FASAB Handbook of Federal Accounting Standards and related PDFs.

FASAB (Federal Accounting Standards Advisory Board) sets US federal government accounting standards (SFFAS, SFFAC,
interpretations, technical bulletins and releases). The site fasab.gov lists the PDFs, which live on files.fasab.gov:
  /accounting-standards/   annual Handbook PDFs (whole codified set) and individual SFFAS handbooks
  /interpretations/ /technical-bulletins/   the smaller documents
The fetcher reads each page, collects every files.fasab.gov/pdffiles/*.pdf link and downloads it raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N PDFs (smallest-first listing order is not guaranteed; each is cut at 5 MB)
  limit=None -> every linked PDF (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGES = ["https://fasab.gov/accounting-standards/", "https://fasab.gov/interpretations/", "https://fasab.gov/technical-bulletins/"]
PDF = re.compile(r'href="((?:https?:)?//files\.fasab\.gov/pdffiles/[^"]+\.pdf)"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = []
    for page in PAGES:
        for u in PDF.findall(http.get_text(page)):
            u = "https:" + u if u.startswith("//") else u
            if u not in urls:
                urls.append(u)
    files, nbytes = [], 0
    cap = 5 * 1024 * 1024 if limit else None
    for u in urls[: limit if limit else None]:
        dest = out_dir / u.rsplit("/", 1)[1]
        if not dest.exists():
            nbytes += http.download(u, dest, max_bytes=cap)["bytes"]
        files.append(str(dest))
    return {
        "files": files[:20],
        "records": len(files),
        "notes": "%d PDFs, %d bytes downloaded this run; %d PDFs linked" % (len(files), nbytes, len(urls)),
    }

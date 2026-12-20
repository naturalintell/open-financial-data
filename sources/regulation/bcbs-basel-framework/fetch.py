"""Fetch bcbs-basel-framework: the Basel Framework (consolidated Basel Committee standards), chapter by chapter.

The BIS landing page https://www.bis.org/committees/bcbs/basel-framework lists every chapter with its in-force and published
dates; each chapter is a server-rendered HTML page:
  https://www.bis.org/committees/bcbs/basel-framework/standard/{std}/{nn}/inforce/{yyyy-mm-dd}/published/{yyyy-mm-dd}
and every standard also has an official PDF:
  https://www.bis.org/committees/bcbs/basel-framework/{STD}/standard.pdf   and   .../basel-framework.pdf (whole framework)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N chapter pages (plus the CRE standard PDF)
  limit=None -> all chapters, all standard PDFs and the full-framework PDF (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BIS = "https://www.bis.org"
LANDING = BIS + "/committees/bcbs/basel-framework"
CHAPTER = re.compile(r"/committees/bcbs/basel-framework/standard/([a-z]+)/(\d+)/inforce/([\d-]+)/published/([\d-]+)")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    landing = http.get_text(LANDING)
    chapters = sorted(set(CHAPTER.findall(landing)))
    if not chapters:
        raise RuntimeError("no chapter links on the landing page: layout changed")
    stds = sorted({c[0] for c in chapters})
    if limit is not None:
        chapters = [c for c in chapters if c[0] == "cre"][:limit] or chapters[:limit]
        stds = ["cre"]
    files, n, nbytes = [], 0, 0
    for std, num, inforce, published in chapters:
        dest = out_dir / "chapters" / ("%s%s_inforce-%s_published-%s.html" % (std.upper(), num, inforce, published))
        if not dest.exists():
            http.download(
                "%s/committees/bcbs/basel-framework/standard/%s/%s/inforce/%s/published/%s" % (BIS, std, num, inforce, published), dest
            )
        files.append(str(dest))
        n += 1
        nbytes += dest.stat().st_size
    pdfs = ["%s/%s/standard.pdf" % (LANDING, s.upper()) for s in stds]
    if limit is None:
        pdfs.append(LANDING + "/basel-framework.pdf")
    for url in pdfs:
        dest = out_dir / "pdf" / url.replace(LANDING + "/", "").replace("/", "_")
        try:
            if not dest.exists():
                http.download(url, dest)
            nbytes += dest.stat().st_size
            files.append(str(dest))
        except http.FetchError as e:
            if e.status != 404:
                raise
    return {"files": files[:20], "records": n, "notes": "%d chapters, %.1f MB incl. PDFs" % (n, nbytes / 1e6)}

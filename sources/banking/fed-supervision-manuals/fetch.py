"""Fetch fed-supervision-manuals: Federal Reserve Board supervision manuals (PDF).

federalreserve.gov/publications/supmanual.htm links the examiner manuals that turn statute into
exam procedure: Bank Holding Company Supervision Manual, Commercial Bank Examination Manual (CBEM),
Trading and Capital-Markets Activities Manual, Consumer Compliance Handbook, Examination Manual for
U.S. Branches and Agencies of Foreign Banks, BHC Performance Report user guide, and the LISCC program manual.
Each cites the Federal Reserve Act, BHC Act, FDI Act, Regulation Y/H/W etc. section by section.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N manuals, each cut at 3 MB
  limit=None -> every whole-manual PDF plus the CBEM supplements/foreword (resumable). Raw PDFs only;
                text extraction (pdftotext) is a later stage.
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
PAGES = ["/publications/supmanual.htm", "/publications/supervision_cbem.htm"]
SKIP = re.compile(r"cbem-\d000|orderform|contact\.pdf|cbem-toc")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = []
    for p in PAGES:
        html = http.get_text(BASE + p, timeout=120)
        (out_dir / p.rsplit("/", 1)[-1]).write_text(html, encoding="utf-8")
        for href in re.findall(r'href="([^"]*\.pdf)"', html):
            u = href if href.startswith("http") else BASE + href
            if not SKIP.search(u) and u not in urls:
                urls.append(u)
    if not urls:
        raise RuntimeError("no manual PDF links found")
    todo = urls[:limit] if limit else urls
    files = []
    with (out_dir / "manifest.jsonl").open("w", encoding="utf-8") as man:
        for u in todo:
            dest = out_dir / u.rsplit("/", 1)[-1]
            if not dest.exists():
                http.download(u, dest, max_bytes=3_000_000 if limit else None, timeout=600)
            man.write(json.dumps({"url": u, "file": dest.name, "bytes": dest.stat().st_size}) + "\n")
            files.append(str(dest))
    return {"files": files, "records": len(todo), "notes": "%d of %d manual PDFs" % (len(todo), len(urls))}

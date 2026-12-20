"""Fetch occ-comptrollers-handbook: OCC Comptroller's Handbook booklets (PDF).

occ.gov lists ~70 booklets (Safety and Soundness, Asset Quality, Consumer Compliance, Capital Markets,
BSA/AML-adjacent, Community Bank Supervision...) that are the OCC's examiner instructions under the
National Bank Act, FDI Act, BSA, TILA, ECOA, CRA etc. Each booklet page links the current PDF and
older versions; only the current PDF (pub-ch-*.pdf, not '-previous') is fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N booklets (page HTML + current PDF)
  limit=None -> all booklets (resumable)
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.occ.gov"
INDEX = BASE + "/publications-and-resources/publications/comptrollers-handbook/index-comptrollers-handbook.html"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    idx = http.get_text(INDEX, timeout=120)
    (out_dir / "index.html").write_text(idx, encoding="utf-8")
    pages = list(
        dict.fromkeys(re.findall(r'href="(/publications-and-resources/publications/comptrollers-handbook/files/[^"]+\.html)"', idx))
    )
    if not pages:
        raise RuntimeError("no booklet pages found on the OCC index")
    if limit:
        pages = pages[:limit]
    files, n = [], 0
    with (out_dir / "manifest.jsonl").open("w", encoding="utf-8") as man:
        for p in pages:
            slug = p.rsplit("/", 2)[-2]
            html = http.get_text(BASE + p, timeout=120)
            (out_dir / "pages" / (slug + ".html")).write_text(html, encoding="utf-8")
            pdfs = [h for h in dict.fromkeys(re.findall(r'href="([^"]+\.pdf)"', html)) if "previous" not in h]
            for h in pdfs:
                dest = out_dir / "pdf" / h.rsplit("/", 1)[-1]
                if not dest.exists():
                    http.download(h if h.startswith("http") else BASE + h, dest, timeout=300)
                man.write(json.dumps({"booklet": slug, "file": dest.name, "bytes": dest.stat().st_size}) + "\n")
                files.append(str(dest))
                n += 1
    return {"files": files[:20], "records": n, "notes": "%d booklets, %d PDFs" % (len(pages), n)}

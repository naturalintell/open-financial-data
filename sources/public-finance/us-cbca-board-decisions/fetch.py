"""Fetch us-cbca-board-decisions: US Civilian Board of Contract Appeals decisions (PDF).

Eight static list pages on www.cbca.gov each carry every decision of one case family (one big HTML table with
date, docket, party, judge, outcome and a link to files/decisions/<year>/<name>.pdf):
  cda-cases (Contract Disputes Act, 2007-present), relocation, travel, fema (FEMA arbitrations), isda
  (Indian Self-Determination Act), rate, Debt, fcic (Federal Crop Insurance Corp).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest decisions of the CDA list, PDF downloaded
  limit=None -> every decision of every list (resumable: existing files are skipped)
"""

import json
import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.cbca.gov/"
LISTS = ["cda-cases", "relocation", "travel", "fema", "isda", "rate", "Debt", "fcic"]
PDF_RE = re.compile(r'href="\.\./(files/[^"]+\.pdf)"', re.I)


def _links(page):
    seen, out = set(), []
    for m in PDF_RE.finditer(page):
        if m.group(1) not in seen:
            seen.add(m.group(1))
            out.append(m.group(1))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for name in LISTS[:1] if limit is not None else LISTS:
        page = http.get_text(BASE + "decisions/%s.html" % name)
        links = _links(page)
        (out_dir / (name + ".links.json")).write_text(json.dumps(links), encoding="utf-8")
        for rel in links[:limit] if limit is not None else links:
            dest = out_dir / "pdf" / rel.replace("files/decisions/", "").replace("/", "__")
            if not dest.exists():
                try:
                    http.download(BASE + urllib.parse.quote(rel), dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(dest))
            n += 1
    return {"files": files[:30], "records": n, "notes": "%d decision PDFs (text via pdftotext in a later stage)" % n}

"""Fetch fhfa-enterprise-pudb: FHFA Public Use Databases of Fannie Mae and Freddie Mac mortgage acquisitions.

Annual loan-level (anonymised) acquisition files 2008-present: single-family national files A/B/C/D,
census-tract files, multifamily property and unit files, plus data dictionaries. Links are scraped
from https://www.fhfa.gov/data/pudb because file names vary by year.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of Fannie's single-family tract-level file inside the newest
                enterprise zip (HTTP Range, no full download) plus the MSA lookup table
  limit=None -> every zip/csv/xlsx/pdf under /document/d/pud/ (resumable, ~5.5 GB)
"""

import io
import re
from pathlib import Path

from ofd import http

BASE = "https://www.fhfa.gov"
PAGE = BASE + "/data/pudb"


def _links():
    html = http.get_text(PAGE)
    return sorted(set(re.findall(r'href="(/document/d/pud/[^"]+)"', html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if not links:
        raise http.FetchError("no PUDB links found on " + PAGE)
    files = []
    if limit is None:
        for href in links:
            dest = out_dir / href.rsplit("/", 1)[-1]
            if not dest.exists():
                http.download(BASE + href, dest, timeout=900)
            files.append(str(dest))
        return {"files": files[:20], "records": 0, "notes": "%d files" % len(files)}
    zips = sorted([h for h in links if re.search(r"/\d{4}_enterprise_pudb.*\.zip$", h)], reverse=True)
    z = http.open_remote_zip(BASE + zips[0])
    rows = 0
    for member in z.infolist():
        low = member.filename.lower()
        if "fnma_sf" in low and "c_loans.txt" in low:
            dest = out_dir / Path(member.filename).name
            with z.open(member) as src, open(dest, "w", encoding="utf-8", newline="") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace", newline="")):
                    if i >= limit:
                        break
                    fh.write(line)
                    rows += 1
            files.append(str(dest))
        elif low.rsplit("/", 1)[-1].startswith("msa_") and low.endswith(".txt"):
            dest = out_dir / Path(member.filename).name
            dest.write_bytes(z.read(member))
            files.append(str(dest))
    return {"files": files, "records": rows, "notes": "from %s" % zips[0]}

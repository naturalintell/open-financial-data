"""Fetch usda-rma-crop-insurance: USDA Risk Management Agency Summary of Business and Cause of Loss.

Three zipped pipe-delimited families published per crop year on pubfs-rma.fpac.usda.gov:
  state_county_crop/sobcov_YYYY.zip   policies, premium, liability, indemnity by state/county/crop/coverage level, 1989-
  state_county_crop/sobtpu_YYYY.zip   the same by type/practice/unit structure (1999-)
  cause_of_loss/colsom_YYYY.zip       indemnity, acres and claims by cause of loss and month (1989-)
The directory indexes are parsed, so new years are picked up automatically. Layout PDFs are fetched too.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent years of each family (3N zips)
  limit=None -> every year of every family (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://pubfs-rma.fpac.usda.gov/pub/Web_Data_Files/Summary_of_Business/"
DIRS = {"state_county_crop": r"(sobcov|sobtpu)_(\d{4})\.zip", "cause_of_loss": r"(colsom)_(\d{4})\.zip"}
DOCS = re.compile(r"([A-Za-z0-9_.-]+\.pdf)")


def _index(folder, pattern):
    html = http.get_text(ROOT + folder + "/")
    zips = sorted({m.group(0) for m in re.finditer(pattern, html)})
    pdfs = sorted(set(DOCS.findall(html)))
    return zips, pdfs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for folder, pattern in DIRS.items():
        zips, pdfs = _index(folder, pattern)
        by_family = {}
        for z in zips:
            m = re.match(pattern, z)
            by_family.setdefault(m.group(1), []).append((int(m.group(2)), z))
        chosen = []
        for fam, items in by_family.items():
            items.sort(reverse=True)  # newest first
            chosen += [z for _, z in (items if limit is None else items[:limit])]
        for name in chosen + (pdfs if limit is None else []):
            dest = out_dir / folder / name
            if not dest.exists():
                http.download(ROOT + folder + "/" + name, dest)
            files.append(str(dest))
            nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files, %d bytes; records counts files (zips hold pipe-delimited text)" % (len(files), nbytes),
    }

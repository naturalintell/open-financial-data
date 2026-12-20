"""Fetch fhfa-uad-puf: FHFA Uniform Appraisal Dataset Public Use File (GSE and FHA appraisal records).

Loan-level appraisal data for mortgages acquired by Fannie Mae and Freddie Mac (and an FHA file):
property characteristics, appraised value, contract price, condition/quality, census tract.
Download links are scraped from https://www.fhfa.gov/data/uad/puf because file versions change.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the Enterprise combined CSV, read from the remote zip
                with HTTP Range requests (no full download)
  limit=None -> Enterprise and FHA combined CSV zips plus documentation PDFs (resumable; the annual
                splits hold the same rows and are skipped)
"""

import io
import re
from pathlib import Path

from ofd import http

BASE = "https://www.fhfa.gov"
PAGE = BASE + "/data/uad/puf"


def _links():
    html = http.get_text(PAGE)
    return sorted(set(re.findall(r'href="(/document/d/uad-al/[^"]+)"', html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if not links:
        raise http.FetchError("no UAD PUF links found on " + PAGE)
    files = []
    if limit is None:
        wanted = [h for h in links if h.endswith(".pdf") or re.search(r"_puf_combined(_v[\d_]+)?_csv(_v[\d_]+)?\.zip$", h)]
        for href in wanted:
            dest = out_dir / href.rsplit("/", 1)[-1]
            if not dest.exists():
                http.download(BASE + href, dest, timeout=900)
            files.append(str(dest))
        return {
            "files": files,
            "records": 0,
            "notes": "%d files (CSV zips + PDFs); other formats (dta, sas, rds) are duplicates and skipped" % len(files),
        }
    combined = [h for h in links if re.search(r"ent_uad_puf_combined_csv", h)]
    if not combined:
        raise http.FetchError("Enterprise combined CSV zip not found")
    z = http.open_remote_zip(BASE + combined[0])
    rows = 0
    for member in z.infolist():
        if not member.filename.lower().endswith(".csv"):
            continue
        dest = out_dir / Path(member.filename).name
        with z.open(member) as src, open(dest, "w", encoding="utf-8", newline="") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace", newline="")):
                if i > limit:  # header + limit rows
                    break
                fh.write(line)
                rows += 1 if i else 0
        files.append(str(dest))
    pdf = [h for h in links if "data-dictionary" in h]
    if pdf:
        dest = out_dir / pdf[0].rsplit("/", 1)[-1]
        http.download(BASE + pdf[0], dest)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "from " + combined[0]}

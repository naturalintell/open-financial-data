"""Fetch ussc-individual-offender-datafiles: US Sentencing Commission Individual Offender Datafiles (OPAFY..NID).

One zip per fiscal year (FY2002-FY2025 in SAS/SPSS/DTA flavours; FY2012-FY2025 also as CSV), one row per sentenced federal
offender (~60-80k per year, ~250 coded columns: offence guideline, loss amount, sentence, departures, statute, district).
Page: https://www.ussc.gov/research/datafiles/commission-datafiles ; zips at /sites/default/files/zip/opafyYYnid_csv.zip.
Codebooks (PDF) are linked from the same page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows of the newest CSV zip, read through HTTP Range (no full download) + one codebook PDF
  limit=None -> every opafy*nid_csv.zip on the page (resumable; existing zips skipped) and every codebook PDF
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.ussc.gov"
PAGE = BASE + "/research/datafiles/commission-datafiles"


def _links(page):
    zips = sorted(set(re.findall(r'href="(/sites/default/files/zip/opafy\d\dnid_csv\.zip)"', page)), reverse=True)
    pdfs = sorted(set(re.findall(r'href="(/sites/default/files/pdf/research-and-publications/datafiles/[^"]*Codebook[^"]*\.pdf)"', page)))
    return zips, pdfs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips, pdfs = _links(http.get_text(PAGE))
    if not zips:
        raise RuntimeError("no opafy*nid_csv.zip links found on %s" % PAGE)
    files = []
    if limit is not None:
        z = http.open_remote_zip(BASE + zips[0])
        name = z.namelist()[0]
        dest = out_dir / name
        n = 0
        with z.open(name) as src, open(dest, "wb") as out:
            for line in src:
                out.write(line)
                n += 1
                if n > limit:
                    break
        files.append(str(dest))
        if pdfs:
            cb = out_dir / pdfs[0].rsplit("/", 1)[1]
            http.download(BASE + pdfs[0], cb, max_bytes=3_000_000)
            files.append(str(cb))
        return {"files": files, "records": max(0, n - 1), "notes": "first rows of %s (via HTTP Range) + 1 codebook" % zips[0]}
    for rel in zips + pdfs:
        dest = out_dir / rel.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(BASE + rel, dest)
        files.append(str(dest))
    return {"files": files, "records": None, "notes": "%d zips + %d codebooks" % (len(zips), len(pdfs))}

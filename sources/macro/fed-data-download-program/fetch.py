"""Fetch fed-data-download-program: Federal Reserve Board Data Download Program (DDP) release packages.

Each statistical release (H.8, H.15, G.19, G.17, H.6, H.10, H.4.1, CP, SLOOS, SCOOS, E.2, G.20, DSR, CHGDEL;
Z.1 is its own source, fed-z1-financial-accounts)
is available as one preformatted zip of SDMX-style XML (<REL>_data.xml, <REL>_struct.xml, schemas):
  https://www.federalreserve.gov/datadownload/Output.aspx?rel=<REL>&filetype=zip

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest releases in RELEASES order (G19, DSR, ...)
  limit=None -> every release package, resumable (existing zips are skipped)

NOTE: the Fed announced the preformatted packages retire on 2027-03-31 and the DDP pages on 2027-07-01.
"""

import re
from pathlib import Path

from ofd import http

PKG = "https://www.federalreserve.gov/datadownload/Output.aspx"
INDEX = "https://www.federalreserve.gov/data.htm"
# Fallback list if the index page changes; the live list is scraped from data.htm first.
RELEASES = ["G19", "DSR", "CHGDEL", "SLOOS", "scoos", "G20", "E2", "H6", "H10", "H15", "CP", "G17", "H8", "H41"]


def discover():
    try:
        found = re.findall(r"datadownload/Choose\.aspx\?rel=([A-Za-z0-9_]+)", http.get_text(INDEX, retries=1))
        seen = []
        for r in found:
            if r not in seen:
                seen.append(r)
        # keep small ones first so the sample stays small
        return ([r for r in RELEASES if r in seen] + [r for r in seen if r not in RELEASES and r != "Z1"]) or RELEASES
    except http.FetchError:
        return RELEASES


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    rels = discover()
    if limit is not None:
        rels = rels[:limit]
    for rel in rels:
        dest = out_dir / ("%s.zip" % rel)
        if not dest.exists():
            http.download(PKG, dest, params={"rel": rel, "filetype": "zip"})
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d release packages, %.1f MB compressed" % (len(files), total / 1e6)}

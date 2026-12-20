"""Fetch esma-mica-register: ESMA's interim MiCA register of crypto-asset service providers and white papers.

Under MiCA (Regulation (EU) 2023/1114) national authorities notify ESMA of authorised crypto-asset service
providers (CASPs), non-compliant entities, e-money token (EMT) issuers with white papers, asset-referenced token
(ART) issuers and other crypto-asset white papers. ESMA publishes them as CSV files, refreshed continuously, linked
from the MiCA page. This fetcher reads the page, finds every CSV in /sites/default/files whose name is one of the
register files, and downloads them. If the page layout changes it falls back to the 2024-12 paths.

Files: CASPS.csv (authorised CASPs), NCASP.csv (non-compliant entities), EMTWP.csv, ARTZZ.csv, OTHER.csv
(white papers for other crypto-assets) and Description_of_the_fields_in_the_interim_MiCA_register.csv.

fetch(out_dir, limit=None)
  limit / no limit -> the same: all six small CSV files (about 0.5 MB in total); limit trims nothing.
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.esma.europa.eu/esmas-activities/digital-finance-and-innovation/markets-crypto-assets-regulation-mica"
BASE = "https://www.esma.europa.eu"
NAMES = ["CASPS", "NCASP", "EMTWP", "ARTZZ", "OTHER", "Description_of_the_fields_in_the_interim_MiCA_register"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    links = {}
    for href in re.findall(r'href="([^"]+\.csv)"', html):
        stem = href.rsplit("/", 1)[-1][:-4]
        if stem in NAMES:
            links[stem] = href if href.startswith("http") else BASE + href
    for stem in NAMES:
        links.setdefault(stem, "%s/sites/default/files/2024-12/%s.csv" % (BASE, stem))
    files, rows = [], 0
    for stem in NAMES:
        dest = out_dir / (stem + ".csv")
        http.download(links[stem], dest, resume=False)
        files.append(str(dest))
        if stem != NAMES[-1]:
            rows += max(0, sum(1 for _ in open(dest, "rb")) - 1)
    return {"files": files, "records": rows, "notes": "register CSVs from " + ", ".join(links[s] for s in NAMES[:2])}

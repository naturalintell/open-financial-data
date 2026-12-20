"""Fetch fed-shed-household-survey: Fed Survey of Household Economics and Decisionmaking (SHED) public-use data.

https://www.federalreserve.gov/consumerscommunities/shed_data.htm links, per survey year 2013-latest:
  SHED_public_use_data_{Y}_(CSV).zip   respondent-level CSV (about 11,000-13,000 adults per year)
  SHED_{Y}codebook.pdf                 questionnaire and codebook
(plus Stata copies and the 2019 supplemental surveys, which are skipped or included as listed with CSV)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the CSV inside the newest year's zip (Range read from the remote zip)
  limit=None -> every CSV zip and codebook PDF linked on the page (resumable)
"""

import io
import re
import urllib.parse
from pathlib import Path

from ofd import http

SITE = "https://www.federalreserve.gov"
PAGE = SITE + "/consumerscommunities/shed_data.htm"


def _links():
    html = http.get_text(PAGE)
    hrefs = re.findall(r'href="(/consumerscommunities/files/[^"]+)"', html)
    csv_zips = [h for h in hrefs if h.lower().endswith(").zip") and "(csv)" in h.lower()]
    codebooks = [h for h in hrefs if h.lower().endswith(".pdf") and "codebook" in h.lower()]
    return csv_zips, codebooks


def _url(href):
    return SITE + urllib.parse.quote(href, safe="/()%_-.")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_zips, codebooks = _links()
    files, rows = [], 0
    if limit is not None:
        href = csv_zips[0]  # newest first on the page
        z = http.open_remote_zip(_url(href))
        member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
        dest = out_dir / Path(member).name
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8-sig", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%s; %d CSV zips on the page" % (href.split("/")[-1], len(csv_zips))}
    for href in csv_zips + codebooks:
        dest = out_dir / href.split("/")[-1]
        if not dest.exists():
            http.download(_url(href), dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files" % len(files)}

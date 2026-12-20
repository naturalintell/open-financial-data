"""Fetch eib-open-data-projects: the European Investment Bank's project lists as Excel exports.

The EIB project portal (eib.org/en/projects) exports its full result set as an xlsx through
/provider-eib-plr/app/{loans,pipelines}/excel. The export ignores the page size, so one request returns
every financed operation (about 30,000 rows: name, region, country, sector, signature date, signed amount,
description) and one returns the projects pipeline ("to be financed").

fetch(out_dir, limit=None)
  limit is ignored: the exports are single files of 2-3 MB, so the sample is the real full run.
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.eib.org/provider-eib-plr/app/"
YEAR = dt.date.today().year


def _urls():
    return {
        "eib_financed_projects.xlsx": BASE + "loans/excel?search=&sortColumn=loanParts.loanPartStatus.statusDate"
        "&sortDir=desc&pageNumber=0&itemPerPage=25&pageable=true&language=EN&defaultLanguage=EN"
        "&loanPartYearFrom=1959&loanPartYearTo=%d" % YEAR,
        "eib_projects_to_be_financed.xlsx": BASE + "pipelines/excel?search=&sortColumn=releaseDate&sortDir=desc"
        "&pageNumber=0&itemPerPage=100&pageable=true&language=EN&defaultLanguage=EN&yearFrom=2000&yearTo=%d" % YEAR,
    }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name, url in _urls().items():
        dest = out_dir / name
        http.download(url, dest, resume=False)
        if dest.read_bytes()[:2] != b"PK":
            raise http.FetchError("not an xlsx file: " + name, None, url)
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "2 xlsx exports, %d bytes (full lists, not a sample)" % total}

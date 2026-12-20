"""Fetch legislative-effectiveness-scores: Center for Effective Lawmaking (UVA / Vanderbilt) Legislative Effectiveness Scores.

Files linked from https://thelawmakers.org/data-download :
  CELHouse93to118*.xlsx / .dta   LES for each member of the US House, 93rd-118th Congresses (bills introduced, advanced, passed, laws, by substance)
  CELSenate93to118*.xls / .dta   same for the Senate
  AllIssuesILESClassic93to118{House,Senate}ShortClean.dta   issue-specific effectiveness scores (incl. Finance and Commerce)
  sles_all_50_states_*.csv/.dta  State Legislative Effectiveness Scores for all 50 states
The page is read at run time so file names that change with each release are followed.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N files (CSV first), each cut at 1 MiB
  limit=None -> every data file on the page (xlsx, xls, dta, csv)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://thelawmakers.org/data-download"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    urls = sorted(
        set(re.findall(r'href="(https://thelawmakers\.org/wp-content/uploads/[^"]+\.(?:csv|xlsx|xls|dta))"', html)),
        key=lambda u: (not u.endswith(".csv"), u),
    )
    if not urls:
        raise RuntimeError("no data links found on " + PAGE)
    if limit is not None:
        urls = urls[:limit]
    files = []
    for u in urls:
        dest = out_dir / u.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(u, dest, max_bytes=(1 << 20) if limit is not None else None)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "binary/CSV data files saved raw; .dta/.xls need a parser at the parsing stage"}

"""Fetch treasury-quarterly-refunding-and-tbac-documents: US Treasury quarterly refunding archive (PDF).

Treasury publishes, every February/May/August/November, the refunding policy statement, financing estimates,
TBAC (Treasury Borrowing Advisory Committee) minutes, report to the Secretary, discussion charts, recommended
financing tables, primary dealer agendas and auction-size surveys. Nine archive index pages list every PDF back to
the 1980s; the "most recent" page carries the current quarter (PDF plus tentative auction/buyback schedule XML).

Index pages: https://home.treasury.gov/policy-issues/financing-the-government/quarterly-refunding/quarterly-refunding-archives/<category>
Files:       https://home.treasury.gov/system/files/221/<name>.pdf

fetch(out_dir, limit=None)
  limit=N    -> sample: N documents, taken round-robin across the nine categories (newest first in each)
  limit=None -> every linked PDF/XML (about 600 files), one folder per category, existing files skipped
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://home.treasury.gov"
BASE = HOST + "/policy-issues/financing-the-government/quarterly-refunding/"
CATEGORIES = [
    "quarterly-refunding-archives/treasury-borrowing-advisory-committee-meeting-minutes-by-calendar-year",
    "quarterly-refunding-archives/treasury-borrowing-advisory-committee-report-to-the-secretary-by-calendar-year",
    "quarterly-refunding-archives/treasury-borrowing-advisory-committee-discussion-charts-by-calendar-year",
    "quarterly-refunding-archives/official-remarks-on-quarterly-refunding-by-calendar-year",
    "quarterly-refunding-archives/quarterly-refunding-financing-estimates-by-calendar-year",
    "quarterly-refunding-archives/office-of-economic-policy-statements-to-tbac",
    "quarterly-refunding-archives/tbac-recommended-financing-tables-by-calendar-year",
    "quarterly-refunding-archives/primary-dealer-meeting-agendas-by-calendar-year",
    "quarterly-refunding-archives/primary-dealer-auction-size-survey",
    "most-recent-quarterly-refunding-documents",
]
LINK = re.compile(r'href="?(/system/files/[^" >]+\.(?:pdf|xml|xlsx))"?', re.I)


def _links(category):
    html = http.get_text(BASE + category, timeout=60)
    seen, out = set(), []
    for m in LINK.findall(html):
        if m not in seen and "Fact-Sheet" not in m and "Debt-Management-Overview" not in m:
            seen.add(m)
            out.append(m)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    per_cat = [(c.split("/")[-1], _links(c)) for c in CATEGORIES]
    jobs = []
    depth = 0
    while any(depth < len(links) for _, links in per_cat):
        for name, links in per_cat:
            if depth < len(links):
                jobs.append((name, links[depth]))
        depth += 1
    if limit is not None:
        jobs = jobs[:limit]
    files = []
    for name, path in jobs:
        dest = out_dir / name / Path(path).name
        if not dest.exists():
            http.download(HOST + path, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d documents from %d index pages" % (len(files), len(per_cat))}

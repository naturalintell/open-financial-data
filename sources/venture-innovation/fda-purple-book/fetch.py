"""Fetch fda-purple-book: FDA Purple Book (licensed biological products, biosimilars and interchangeables) monthly CSV data downloads.

https://purplebooksearch.fda.gov/downloads lists one CSV per month since 2020 at
https://www.accessdata.fda.gov/drugsatfda_docs/PurpleBook/<year>/purplebook-search-<month>-data-download.csv.
Each file starts with a change report for the month (new, added and updated products: applicant, BLA number, proprietary and proper
name, licence type 351(a)/351(k), dosage form, route, approval dates, reference product, exclusivity expiry dates, orphan
exclusivity, whether a patent list was provided) followed by the full product list as of that month.

fetch(out_dir, limit=None)
  limit=N    -> sample: the newest N monthly files
  limit=None -> every monthly file listed (about 80, 0.5 MB each; resumable, existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://purplebooksearch.fda.gov/downloads"
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]


def _links():
    html = http.get_text(PAGE)
    urls = sorted(
        set(
            re.findall(
                r"https://www\.accessdata\.fda\.gov/drugsatfda_docs/PurpleBook/\d{4}/purplebook-search-[a-zA-Z]+-data-download\.csv", html
            )
        )
    )

    def key(u):
        m = re.search(r"/(\d{4})/purplebook-search-([a-zA-Z]+)-", u)
        return (int(m.group(1)), MONTHS.index(m.group(2).lower()))

    return sorted(urls, key=key)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = _links()
    if limit is not None:
        urls = urls[-limit:]
    files, rows = [], 0
    for u in urls:
        year = u.split("/PurpleBook/")[1].split("/")[0]
        dest = out_dir / ("%s-%s" % (year, u.rsplit("/", 1)[1]))
        if not dest.exists():
            http.download(u, dest)
        rows += max(0, dest.read_bytes().count(b"\n") - 4)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d monthly files" % len(files)}

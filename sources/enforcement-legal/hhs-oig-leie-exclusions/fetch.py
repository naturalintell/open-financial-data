"""Fetch hhs-oig-leie-exclusions: HHS-OIG List of Excluded Individuals/Entities (LEIE).

The OIG publishes the whole database as one keyless CSV (UPDATED.csv, ~15 MB, ~80k rows, refreshed monthly) and per-month
supplements (YYMMexcl.csv = new exclusions, YYMMrein.csv = reinstatements) linked from
https://oig.hhs.gov/exclusions/exclusions_list.asp.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N rows of UPDATED.csv (the file is cut at roughly N*250 bytes via a Range request)
  limit=None -> UPDATED.csv in full plus every monthly exclusion/reinstatement supplement listed on the page (resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://oig.hhs.gov/exclusions/downloadables/"
PAGE = "https://oig.hhs.gov/exclusions/exclusions_list.asp"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    dest = out_dir / "UPDATED.csv"
    if limit is not None:
        r = http.get(BASE + "UPDATED.csv", max_bytes=max(20000, limit * 260))
        data = r.content
        cut = data.rfind(b"\n")
        data = data[: cut + 1] if cut > 0 and r.truncated else data
        dest.write_bytes(data)
        n = max(0, data.count(b"\n") - 1)
        return {"files": [str(dest)], "records": n, "notes": "sample: first %d bytes of UPDATED.csv" % len(data)}
    if not dest.exists():
        http.download(BASE + "UPDATED.csv", dest)
    files.append(str(dest))
    n = max(0, sum(1 for _ in open(dest, "rb")) - 1)
    page = http.get_text(PAGE)
    for u in sorted(set(re.findall(r'href="(https://oig\.hhs\.gov/exclusions/downloadables/\d{4}/\d{4}(?:excl|rein)\.csv)"', page))):
        d = out_dir / "monthly" / u.rsplit("/", 1)[1]
        if not d.exists():
            try:
                http.download(u, d, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(d))
    return {"files": files, "records": n, "notes": "UPDATED.csv plus %d monthly supplements" % (len(files) - 1)}

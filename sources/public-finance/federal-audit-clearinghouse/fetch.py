"""Fetch federal-audit-clearinghouse: Federal Audit Clearinghouse (FAC) single audit data.

Two keyless bulk families, both linked from fac.gov:
  current (2016-present, new FAC on app.fac.gov): https://www.fac.gov/data/download/current/
      https://app.fac.gov/dissemination/public-data/gsa/full/<table>.csv   (302 to a short-lived S3 link)
      tables: general, federal_awards, findings, findings_text, corrective_action_plans, passthrough,
              notes_to_sefa, secondary_auditors, additional_eins, additional_ueis
  historic (1998-2015 Census-era FAC): https://www.fac.gov/data/download/historic/
      https://app.fac.gov/dissemination/public-data/census/csv/census-<yyyy>.zip
The fac.gov download pages are parsed for the exact links, so renamed files are picked up.
The OData-style REST API (api.fac.gov) needs an api.data.gov key and is not used here.

  limit=N    -> sample mode: the first N current-table CSVs, first 1 MB of each (HTTP Range)
  limit=None -> every current CSV and every historic zip in full (resumable: existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGES = ["https://www.fac.gov/data/download/current/", "https://www.fac.gov/data/download/historic/"]
LINK = re.compile(r'href="(https://app\.fac\.gov/dissemination/public-data/[^"]+\.(?:csv|zip))"')


def _links():
    out = []
    for p in PAGES:
        for u in LINK.findall(http.get_text(p)):
            if u not in out and "census-1998-2015" not in u:  # aggregate zip duplicates the yearly zips
                out.append(u)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if not links:
        raise http.FetchError("no download links found on the FAC pages (layout changed?)", None, PAGES[0])
    if limit is not None:
        links = [u for u in links if u.endswith(".csv")][:limit]
    files, nbytes = [], 0
    for u in links:
        dest = out_dir / u.split("public-data/")[1]
        if limit is not None or not dest.exists():
            info = http.download(u, dest, max_bytes=1 << 20 if limit is not None else None, resume=False)
            nbytes += info["bytes"]
            if info["truncated"]:  # cut sample CSVs at a line boundary
                b = dest.read_bytes()
                dest.write_bytes(b[: b.rfind(b"\n") + 1])
        files.append(str(dest))
    rows = sum(Path(f).read_bytes().count(b"\n") for f in files if f.endswith(".csv")) if limit is not None else 0
    return {"files": files, "records": rows, "notes": "%d files, %d bytes downloaded this run" % (len(files), nbytes)}

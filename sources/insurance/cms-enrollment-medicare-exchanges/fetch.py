"""Fetch cms-enrollment-medicare-exchanges: CMS enrolment and plan statistics that size the insurer markets.

Datasets (from the data.cms.gov catalogue https://data.cms.gov/data.json, newest version of each title):
  Medicare Monthly Enrollment                                (Original Medicare vs Medicare Advantage by geography, monthly)
  Medicare Advantage Geographic Variation - National & State (MA spending/utilisation per beneficiary)
  Health Insurance Exchanges Monthly / Annual Effectuated Enrollment (ACA marketplace enrolment, premiums, APTC)
Each dataset is downloaded as the CSV the catalogue links to.

fetch(out_dir, limit=None)
  limit=N    -> sample: first ~N rows of each CSV by byte range, cut at a whole line
  limit=None -> the complete CSVs (resumable)
"""

import re
from pathlib import Path

from ofd import http

CATALOG = "https://data.cms.gov/data.json"
TITLES = [
    "Medicare Monthly Enrollment",
    "Medicare Advantage Geographic Variation - National & State",
    "Health Insurance Exchanges Monthly Effectuated Enrollment",
    "Health Insurance Exchanges Annual Effectuated Enrollment",
]
BYTES_PER_ROW = 250


def discover():
    cat = http.get_json(CATALOG, timeout=120)
    best = {}
    for ds in cat.get("dataset", []):
        title = ds.get("title", "")
        base = title.split(" : ")[0]
        if base not in TITLES:
            continue
        csvs = [d.get("downloadURL") or d.get("accessURL") for d in ds.get("distribution", []) if (d.get("format") or "").upper() == "CSV"]
        if not csvs:
            continue
        key = ds.get("temporal") or title
        if base not in best or str(key) > best[base][0]:
            best[base] = (str(key), csvs[0])
    return {k: v[1] for k, v in best.items()}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, notes = [], 0, []
    for title, url in discover().items():
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
        dest = out_dir / (slug + ".csv")
        if limit is None:
            if not dest.exists():
                http.download(url, dest, timeout=300)
        else:
            http.download(url, dest, max_bytes=limit * BYTES_PER_ROW + 8192, resume=False)
            data = dest.read_bytes()
            dest.write_bytes(data[: data.rfind(b"\n") + 1])
        n = max(dest.read_bytes().count(b"\n") - 1, 0) if limit is not None else 0
        rows += n
        files.append(str(dest))
        notes.append("%s <- %s" % (dest.name, url.rsplit("/", 1)[-1]))
    return {"files": files, "records": rows, "notes": "; ".join(notes)}

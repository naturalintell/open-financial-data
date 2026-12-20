"""Fetch acnc-charity-register: ACNC Register of Australian charities plus every Annual Information Statement (AIS) dataset.

Australian Charities and Not-for-profits Commission datasets on data.gov.au (CKAN, keyless):
  acnc-register                      the register: ABN, name, address, size, subtypes, beneficiaries, operating states
  acnc-<yyyy>-annual-information-statement-*, acnc<yyyy>ais   per-year financial and programme returns
  (the AIS files include revenue by source incl. government grants, expenses, assets, liabilities, staff, volunteers)
The CKAN package list is read live, so new years are picked up automatically.

  limit=N    -> sample mode: the first N CSV resources (register first, then newest AIS year), first 1 MB each
  limit=None -> every CSV resource of every ACNC register / AIS package, resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

API = "https://data.gov.au/data/api/3/action/package_search"
NAME = re.compile(r"^(acnc-register|acnc-?\d{4}-?(annual-information-statement.*|ais.*)|acnc\d{4}ais)$")


def _csvs():
    pkgs, start = [], 0
    while True:
        r = http.get_json(API, params={"q": "acnc", "rows": 100, "start": start})["result"]
        pkgs += [p for p in r["results"] if (p.get("organization") or {}).get("name") == "acnc"]
        start += 100
        if start >= r["count"]:
            break
    out = []
    for p in pkgs:
        if not NAME.match(p["name"]):
            continue
        for x in p["resources"]:
            if (x.get("format") or "").upper() == "CSV" and x.get("url"):
                out.append((p["name"], x["url"]))
    # register first, then newest year first
    out.sort(key=lambda t: (t[0] != "acnc-register", [-ord(c) for c in t[0]], t[1]))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _csvs()
    if not items:
        raise http.FetchError("no ACNC CSV resources found on data.gov.au", None, API)
    if limit is not None:
        items = items[:limit]
    files, nbytes = [], 0
    for pkg, url in items:
        dest = out_dir / pkg / url.rsplit("/", 1)[1]
        if limit is not None or not dest.exists():
            info = http.download(url, dest, max_bytes=1 << 20 if limit is not None else None, resume=False)
            nbytes += info["bytes"]
            if info["truncated"]:
                b = dest.read_bytes()
                dest.write_bytes(b[: b.rfind(b"\n") + 1])
        files.append(str(dest))
    rows = sum(Path(f).read_bytes().count(b"\n") for f in files) if limit is not None else 0
    return {"files": files, "records": rows, "notes": "%d files, %d bytes downloaded this run" % (len(files), nbytes)}

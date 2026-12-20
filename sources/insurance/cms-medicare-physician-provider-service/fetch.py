"""Fetch cms-medicare-physician-provider-service: Medicare Physician & Other Practitioners by Provider and Service (every clinician x HCPCS code x place of service, with payments).

CMS publishes one dataset per data year on data.cms.gov; each has a CSV bulk file and a paged JSON API. The CMS catalogue
(https://data.cms.gov/data.json, ~18 MB, cached for a day under .cache/) lists every year's CSV download URL, so the
fetcher discovers the URLs from it instead of hard-coding rotating file paths.
Titles matched: "Medicare Physician & Other Practitioners - by Provider and Service" (one per data year).

  limit=N    -> sample mode: the first N MB of the newest year's CSV (http.download with max_bytes, same request path as the full run)
  limit=None -> every year's CSV in full, resumable (existing complete files are skipped; http.download resumes .part files)
"""

import json
import time
from pathlib import Path

from ofd import config, http

CATALOG = "https://data.cms.gov/data.json"
PREFIX = "Medicare Physician & Other Practitioners - by Provider and Service"


def _catalog():
    cache = config.CACHE / "cms-data.json"
    cache.parent.mkdir(parents=True, exist_ok=True)
    if not cache.exists() or time.time() - cache.stat().st_mtime > 86400:
        http.download(CATALOG, cache, timeout=300)
    return json.loads(cache.read_text(encoding="utf-8"))


def _years():
    out = []
    for ds in _catalog().get("dataset", []):
        title = ds.get("title", "")
        name, _, date = title.partition(" : ")
        if name.strip() != PREFIX:
            continue
        csv = [
            d.get("downloadURL") or d.get("accessURL")
            for d in ds.get("distribution", [])
            if d.get("format") == "CSV" or (d.get("mediaType") == "text/csv")
        ]
        if csv:
            out.append((date.strip(), csv[0]))
    out.sort()
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = _years()
    if not years:
        raise RuntimeError("no datasets titled %r found in the CMS catalogue" % PREFIX)
    files, records = [], 0
    todo = years[-1:] if limit is not None else years
    for date, url in todo:
        name = Path(url).name
        dest = out_dir / ("%s__%s" % (date, name))
        if limit is not None:
            dest = out_dir / ("%s__%s.sample.csv" % (date, name))
            http.download(url, dest, max_bytes=max(1, limit) * 1_000_000, timeout=300)
        elif not dest.exists():
            http.download(url, dest, timeout=600, retries=6)
        files.append(str(dest))
        with open(dest, "rb") as fh:
            records += sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 24), b"")) - 1
    return {
        "files": files,
        "records": records,
        "notes": "%d data years in the catalogue (%s to %s); CSV with header row" % (len(years), years[0][0], years[-1][0]),
    }

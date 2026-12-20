"""Fetch govinfo-cfr-annual-editions: the official annual Code of Federal Regulations, 1996-present, as XML.

One zip per (edition year, CFR title) from the GovInfo bulk data repository:
  https://www.govinfo.gov/bulkdata/CFR/{year}/title-{n}/CFR-{year}-title-{n}.zip   (volumes as XML inside)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N first (year, title) zips of the newest complete edition,
                financial titles first (17 SEC, 12 Banking, 31 Treasury ...)
  limit=None -> every title of every edition, newest year first (resumable: existing zips are skipped)
"""

from pathlib import Path

from ofd import http

LIST = "https://www.govinfo.gov/bulkdata/json/CFR"
ZIP = "https://www.govinfo.gov/bulkdata/CFR/%s/title-%d/CFR-%s-title-%d.zip"
PRIORITY = [17, 12, 31, 26, 13, 15, 16, 11, 24, 29, 45, 49, 40]
HDR = {"Accept": "application/json"}


def _years():
    files = http.get_json(LIST, headers=HDR)["files"]
    return sorted((f["name"] for f in files if f.get("folder") and f["name"].isdigit()), reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    titles = PRIORITY + [n for n in range(1, 51) if n not in PRIORITY]
    years = _years()
    if limit is not None:
        # newest edition that already has its full set of titles (the current year is partial until October)
        for y in years:
            names = [f["name"] for f in http.get_json("%s/%s" % (LIST, y), headers=HDR)["files"]]
            if "title-50" in names and "title-1" in names and "CFR-%s.zip" % y in names:
                years = [y]
                break
    files, done, nbytes = [], 0, 0
    for y in years:
        for n in titles:
            if limit is not None and done >= limit:
                break
            dest = out_dir / y / ("CFR-%s-title-%d.zip" % (y, n))
            if not dest.exists():
                try:
                    http.download(ZIP % (y, n, y, n), dest)
                except http.FetchError as e:
                    if e.status == 404:  # reserved or not yet published title
                        continue
                    raise
            files.append(str(dest))
            nbytes += dest.stat().st_size
            done += 1
    return {"files": files[:20], "records": done, "notes": "%d title zips, %.1f MB compressed" % (done, nbytes / 1e6)}

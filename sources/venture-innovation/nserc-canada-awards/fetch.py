"""Fetch nserc-canada-awards: NSERC (Natural Sciences and Engineering Research Council of Canada) awards open data.

Open Government Portal package c1b0f627-8c29-427c-ab73-33968ad9176e lists, per fiscal year since 1991, three CSVs hosted on
nserc-crsng.gc.ca/opendata/: NSERC_FY<year>_Expenditures.csv (awards: applicant, institution, programme, amount, project title and
summaries), _CO-APP.csv (co-applicants) and _PARTNER.csv (industry/government partner organisations with org type), plus table
definitions. The partners file names the companies co-funding university research.

fetch(out_dir, limit=None)
  limit=N    -> sample: the newest fiscal year's three CSVs, truncated to the first N*1500 bytes each (HTTP Range)
  limit=None -> every CSV listed in the package, saved as is (resumable: existing files skipped, ~1 GB)
"""

from pathlib import Path

from ofd import http

PACKAGE = "https://open.canada.ca/data/api/3/action/package_show"
PKG_ID = "c1b0f627-8c29-427c-ab73-33968ad9176e"


def _resources():
    pkg = http.get_json(PACKAGE, params={"id": PKG_ID})["result"]
    return [r for r in pkg["resources"] if r["url"].lower().endswith(".csv")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = _resources()
    files = []
    if limit is not None:
        latest = max((r["name"].split()[0] for r in res if r["name"][:4].isdigit()))
        res = [r for r in res if r["name"].startswith(latest)] + [r for r in res if r["name"].startswith("Table definition")][:1]
    for r in res:
        dest = out_dir / r["url"].rsplit("/", 1)[1]
        if limit is not None:
            http.download(r["url"], dest, max_bytes=limit * 1500, resume=False)
        elif not dest.exists():
            http.download(r["url"], dest)
        files.append(str(dest))
    rows = sum(max(0, Path(f).read_bytes().count(b"\n") - 1) for f in files) if limit is not None else 0
    return {"files": files, "records": rows, "notes": "%d CSV files" % len(files)}

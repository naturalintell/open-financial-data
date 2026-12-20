"""Fetch cbo-data: CBO's official open data repositories on GitHub (cbo.gov itself is behind DataDome).

  https://github.com/US-CBO/cbo-data                  standardized CSVs of the Budget and Economic Outlook,
                                                      historical budget, long-term budget, revenue/spending detail,
                                                      demographic projections, with schema.json per dataset
  https://github.com/US-CBO/cbo-data-baseline-detail  per-programme baseline projections (Medicare, Medicaid,
                                                      Social Security, SNAP, ...), parse plans and catalog.json

Files are listed with the git trees API (one request per repo) and fetched from raw.githubusercontent.com.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N data files from the first repo (CSV files preferred, small ones first), plus catalog.json
  limit=None -> every file in both repos, resumable (existing files are skipped)
"""

from pathlib import Path

from ofd import http

REPOS = ["US-CBO/cbo-data", "US-CBO/cbo-data-baseline-detail"]
TREE = "https://api.github.com/repos/%s/git/trees/HEAD"
RAW = "https://raw.githubusercontent.com/%s/HEAD/%s"
EXT = (".csv", ".json", ".md", ".yml")


def listing(repo):
    tree = http.get_json(TREE % repo, params={"recursive": 1})
    return [(t["path"], t.get("size", 0)) for t in tree["tree"] if t["type"] == "blob" and t["path"].endswith(EXT)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, total = [], 0, 0
    for repo in REPOS:
        entries = listing(repo)
        if limit is not None:
            entries = sorted([e for e in entries if e[0].endswith((".csv", "catalog.json"))], key=lambda e: e[1])[:limit]
        for path, size in entries:
            dest = out_dir / repo.split("/")[1] / path
            if not dest.exists():
                http.download(RAW % (repo, path), dest)
            files.append(str(dest))
            n += 1
            total += size
        if limit is not None:
            break
    return {"files": files[:30], "records": n, "notes": "%d files, %.1f MB" % (n, total / 1e6)}

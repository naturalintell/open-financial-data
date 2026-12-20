"""Fetch canada-gc-infobase-public-accounts: GC InfoBase open datasets (Treasury Board of Canada Secretariat).

One CKAN package on open.canada.ca (keyless) holds ~35 CSVs: Public Accounts of Canada (authorities and expenditures
by vote, transfer payments, expenditures by standard object), Main/Supplementary Estimates (budgetary authorities,
statutory forecasts), Departmental Plans and Results Reports (spending, FTEs, results indicators and targets by
programme), organisation and programme reference tables, crown-corporation holdings.
  https://open.canada.ca/data/en/dataset/a35cf382-690c-4221-a971-cf0fd189a46f
Every table exists in English and French; the *_fr files are the same rows in French and are skipped.

  limit=N    -> sample mode: the first N English CSVs (smallest first), first 1 MB each
  limit=None -> every English CSV resource in full (about 200 MB), resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

API = "https://open.canada.ca/data/api/3/action/package_show"
PACKAGE = "a35cf382-690c-4221-a971-cf0fd189a46f"
FRENCH = re.compile(r"(_fr(\.|_)|_fra|fr__)", re.I)


def _csvs():
    pkg = http.get_json(API, params={"id": PACKAGE})["result"]
    out = []
    for x in pkg["resources"]:
        if "/" not in (x.get("url") or ""):
            continue
        name = x["url"].rsplit("/", 1)[1]
        if (x.get("format") or "").upper() == "CSV" and not FRENCH.search(name):
            out.append((name, x["url"]))
    # two years of the Budget Implementation vote files share a file name (biv-ced_en.csv, bivap-avebp_en.csv):
    # prefix the resource id so the second one does not overwrite or get skipped as "already present"
    seen = {}
    for n, _ in out:
        seen[n] = seen.get(n, 0) + 1
    fixed = []
    for n, u in out:
        if seen[n] > 1:
            parts = u.split("/")
            rid = parts[parts.index("resource") + 1][:8] if "resource" in parts else str(len(fixed))
            n = "%s_%s" % (rid, n)
        fixed.append((n, u))
    return fixed


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _csvs()
    if not items:
        raise http.FetchError("no English CSV resources in package %s" % PACKAGE, None, API)
    if limit is not None:
        items = sorted(items, key=lambda t: t[0])[:limit]
    files, nbytes = [], 0
    for name, url in items:
        dest = out_dir / name
        if limit is not None or not dest.exists():
            info = http.download(url, dest, max_bytes=1 << 20 if limit is not None else None, resume=False)
            nbytes += info["bytes"]
            if info["truncated"]:
                b = dest.read_bytes()
                dest.write_bytes(b[: b.rfind(b"\n") + 1])
        files.append(str(dest))
    rows = sum(Path(f).read_bytes().count(b"\n") for f in files) if limit is not None else 0
    return {"files": files, "records": rows, "notes": "%d files, %d bytes downloaded this run" % (len(files), nbytes)}

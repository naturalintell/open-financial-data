"""Fetch cfpb-small-business-lending-1071: CFPB Section 1071 small business lending data (filing specifications only so far).

The CFPB has not published any 1071 loan-level data: on 2026-05-01 it extended the compliance date of the rule to 2028-01-01
and the public database "will be available to download" only after collection and reporting begin. What exists is the
filing specification: the data-point definitions (every field lenders must report) and the validation rules for the
2024 and 2025 file specs, kept in the public CC0 GitHub repository cfpb/sbl-content (the CFPB sites themselves return
HTTP 403 to scripted clients). This fetcher downloads that repository's fig-files tree through the GitHub API, plus the
repository README and terms. When real data is published, extend it with the new download links.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files of the tree (CSV specs first)
  limit=None -> every fig-files file plus README.md and TERMS.md (about 0.5 MB)
"""

from pathlib import Path

from ofd import http

REPO = "cfpb/sbl-content"
TREE = "https://api.github.com/repos/%s/git/trees/main?recursive=1" % REPO
RAW = "https://raw.githubusercontent.com/%s/main/" % REPO


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = http.get_json(TREE)
    paths = [
        t["path"]
        for t in tree.get("tree", [])
        if t.get("type") == "blob" and (t["path"].startswith("fig-files/") or t["path"] in ("README.md", "TERMS.md"))
    ]
    if not paths:
        raise http.FetchError("no files found under fig-files/ in %s" % REPO, 200, TREE)
    # CSV specs first, then JSON, then the rest
    paths.sort(key=lambda p: (not p.endswith(".csv"), not p.endswith(".json"), p))
    if limit:
        paths = paths[:limit]
    files, rows = [], 0
    for p in paths:
        dest = out_dir / p
        if not (dest.exists() and dest.stat().st_size):
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(RAW + p, dest)
        if p.endswith(".csv"):
            rows += max(dest.read_text(encoding="utf-8-sig").count("\n") - 1, 0)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d specification files from %s (no loan-level data exists yet)" % (len(files), REPO)}

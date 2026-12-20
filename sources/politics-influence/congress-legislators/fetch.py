"""Fetch congress-legislators: the unitedstates/congress-legislators project (every member of Congress since 1789).

Static files published from the repo via GitHub Pages: legislators (bio, terms, party, state/district, and
ids: bioguide, govtrack, opensecrets, fec, lis, thomas, wikidata, ballotpedia, cspan, house_history...),
committees and their membership, executive branch terms, social media accounts, district offices.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: only the first N files of the list (small: the whole dataset is about 25 MB)
  limit=None -> all files (resumable, existing files are re-downloaded because the repo changes daily)
"""

from pathlib import Path

from ofd import http

BASE = "https://unitedstates.github.io/congress-legislators/"
FILES = [
    "legislators-current.yaml",
    "legislators-historical.yaml",
    "legislators-social-media.yaml",
    "committees-current.yaml",
    "committees-historical.yaml",
    "committee-membership-current.yaml",
    "executive.yaml",
    "legislators-district-offices.yaml",
    "legislators-current.csv",
    "legislators-historical.csv",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name in FILES[: (limit if limit else len(FILES))]:
        r = http.download(BASE + name, out_dir / name)
        files.append(r["path"])
    return {"files": files, "records": len(files), "notes": "%d files; each YAML is one list of members/committees" % len(files)}

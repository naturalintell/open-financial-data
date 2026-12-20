"""Fetch ember-electricity-data: Ember global electricity generation, capacity and emissions (yearly and monthly).

Keyless bulk CSVs on files.ember-energy.org (the REST API at api.ember-energy.org needs a key, so it is not used).
Four files: yearly and monthly, each at "global" (countries plus regions) and "lower" (sub-national) level.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N*1000 bytes of every file (cut on a line boundary)
  limit=None -> the four complete files
"""

from pathlib import Path

from ofd import http

BASE = "https://files.ember-energy.org/public-downloads/generation/outputs/"
FILES = [
    "release_generation_yearly_global.csv",
    "release_generation_yearly_lower.csv",
    "release_generation_monthly_global.csv",
    "release_generation_monthly_lower.csv",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in FILES:
        dest = out_dir / name
        if limit is None:
            if not dest.exists():
                http.download(BASE + name, dest)
        else:
            r = http.get(BASE + name, max_bytes=limit * 1000)
            data = r.content
            if r.truncated and b"\n" in data:
                data = data[: data.rfind(b"\n") + 1]
            dest.write_bytes(data)
        rows += max(0, dest.read_bytes().count(b"\n") - 1)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "yearly/monthly x global/lower CSVs; sample cuts each file at limit*1000 bytes"}

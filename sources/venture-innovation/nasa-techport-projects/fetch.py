"""Fetch nasa-techport-projects: NASA TechPort technology projects (SBIR/STTR, Space Tech, partnerships).

  GET https://techport.nasa.gov/api/projects          -> {"projects":[{"projectId","lastUpdated"},...]} (every public project id)
  GET https://techport.nasa.gov/api/projects/{id}      -> {"project": {...full record...}}
Keyless. Output: projects/chunk-NNNNN.jsonl (500 project records each, one JSON object per line), written
chunk by chunk and skipped if it already exists, so a full run is resumable.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N most recently updated projects
  limit=None -> all projects (about 21k detail requests)
"""

import json
from pathlib import Path

from ofd import http

API = "https://techport.nasa.gov/api/projects"
CHUNK = 500


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "projects").mkdir(parents=True, exist_ok=True)
    idx = http.get_json(API)["projects"]
    idx.sort(key=lambda p: str(p.get("projectId")))
    if limit is not None:
        idx = sorted(idx, key=lambda p: [int(x) for x in p["lastUpdated"].split("-")], reverse=True)[:limit]
    (out_dir / "index.json").write_text(json.dumps(idx), encoding="utf-8")
    files, n = [], 0
    for c in range(0, len(idx), CHUNK):
        dest = out_dir / "projects" / ("chunk-%05d.jsonl" % (c // CHUNK))
        part = idx[c : c + CHUNK]
        if dest.exists() and limit is None:
            files.append(str(dest))
            n += len(part)
            continue
        tmp = dest.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for p in part:
                try:
                    d = http.get_json("%s/%s" % (API, p["projectId"]))
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue  # withdrawn / restricted project
                    raise
                fh.write(json.dumps(d.get("project") or d, ensure_ascii=False) + "\n")
                n += 1
        tmp.replace(dest)
        files.append(str(dest))
    return {"files": files[:20], "records": n, "notes": "%d projects in %d chunk files" % (n, len(files))}

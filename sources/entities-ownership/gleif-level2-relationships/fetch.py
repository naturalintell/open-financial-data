"""Fetch gleif-level2-relationships: GLEIF Level 2 "who owns whom" data.

Two Golden Copy files, both from the latest-publication manifest:
  rr     Relationship Records: child LEI -> parent LEI (direct / ultimate accounting consolidation)
  repex  Reporting Exceptions: why an entity does not report a parent (natural persons, no known
         person, non-consolidating, ...)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: header + first N rows of each CSV, streamed from the remote zips
                with HTTP Range requests
  limit=None -> both complete CSV zips (resumable)
"""

import io
import json
from pathlib import Path

from ofd import http

LATEST = "https://goldencopy.gleif.org/api/v2/golden-copies/publishes/latest"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = http.get_json(LATEST)["data"]
    (out_dir / "publish_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    files, records, notes = [str(out_dir / "publish_manifest.json")], 0, []
    for kind in ("rr", "repex"):
        entry = manifest[kind]["full_file"]["csv"]
        url = entry["url"]
        if limit is None:
            dest = out_dir / Path(url).name
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            records += entry["record_count"]
            notes.append("%s: %d records" % (kind, entry["record_count"]))
            continue
        z = http.open_remote_zip(url)
        name = z.namelist()[0]
        dest = out_dir / ("%s.sample.csv" % kind)
        n = 0
        with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                fh.write(line)
                n = i
                if i >= limit:
                    break
        files.append(str(dest))
        records += n
        notes.append("%s: first %d of %d rows" % (kind, n, entry["record_count"]))
    return {"files": files, "records": records, "notes": "; ".join(notes) + " (publish %s)" % manifest["publish_date"]}

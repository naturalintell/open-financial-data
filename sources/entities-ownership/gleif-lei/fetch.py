"""Fetch gleif-lei: the GLEIF LEI Golden Copy, Level 1 ("who is who") entity records.

The Golden Copy API (goldencopy.gleif.org) lists the latest full-file publication in
CSV, JSON and XML. We take the CSV zip (about 490 MB, 3.5M legal entities, ~200 columns).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: header + first N records, streamed out of the remote zip
                with HTTP Range requests (the zip is not downloaded)
  limit=None -> the complete latest CSV zip, saved as-is (resumable), plus the publish manifest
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
    entry = manifest["lei2"]["full_file"]["csv"]
    url = entry["url"]
    files = [str(out_dir / "publish_manifest.json")]
    if limit is None:
        dest = out_dir / Path(url).name
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        return {"files": files, "records": entry["record_count"], "notes": "full CSV golden copy %s" % manifest["publish_date"]}
    z = http.open_remote_zip(url)
    name = z.namelist()[0]
    dest = out_dir / "lei2-golden-copy.sample.csv"
    n = 0
    with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
        for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
            fh.write(line)
            if i >= limit:
                break
            n = i
    files.append(str(dest))
    return {
        "files": files,
        "records": n,
        "notes": "first %d rows of %s (publish %s, %d total records)" % (n, name, manifest["publish_date"], entry["record_count"]),
    }

"""Fetch ukri-gateway-to-research: UKRI Gateway to Research (GtR), the UK public research-funding record.

UKRI retired the legacy /gtr/api/ service and now publishes the complete dataset as one bulk download
(https://gtr.ukri.org/find-research-and-innovation/bulk-download), rebuilt from the live data:
  https://gtr.ukri.org/downloads/gtr-bulk.zip     JSON Lines: gtr_awards, gtr_organisations, gtr_persons,
                                                  gtr_outcomes (+ mapping files, manifest.json, README.md)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N records of each .jsonl member, read through HTTP Range (the zip is
                not downloaded), plus the small mapping / manifest / README members
  limit=None -> the whole zip (about 900 MB, resumable), saved as-is
"""

from pathlib import Path

from ofd import http

URL = "https://gtr.ukri.org/downloads/gtr-bulk.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "gtr-bulk.zip"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "bulk zip, %.0f MB (records live inside it)" % (dest.stat().st_size / 1e6)}
    z = http.open_remote_zip(URL)
    files, n = [], 0
    for info in z.infolist():
        dest = out_dir / info.filename
        if info.filename.endswith(".jsonl"):
            dest = dest.with_name(dest.stem + ".sample.jsonl")
            rows = []
            with z.open(info) as fh:
                for line in fh:
                    rows.append(line if line.endswith(b"\n") else line + b"\n")
                    if len(rows) >= max(1, limit):
                        break
            dest.write_bytes(b"".join(rows))
            n += len(rows)
        else:
            dest.write_bytes(z.read(info))
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "first %d records of each of the bulk zip's JSONL members" % limit}

"""Fetch singapore-acra-entities: ACRA 'Entities Registered with ACRA' (UEN register) from data.gov.sg.

data.gov.sg dataset d_3f960c10fed6145404ca7b821f263b87 (CSV, monthly). The v1 API hands out a pre-signed
S3 URL via poll-download. The detailed per-letter collection (27 CSVs) is listed in source.json leads.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N*1000 bytes of the CSV
  limit=None -> the whole CSV (~235 MB)
"""

from pathlib import Path

from ofd import http

DATASET = "d_3f960c10fed6145404ca7b821f263b87"
API = "https://api-open.data.gov.sg/v1/public/api/datasets/%s/poll-download" % DATASET


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(API)
    url = (meta.get("data") or {}).get("url")
    if not url:
        raise http.FetchError("no download url in poll-download response: %r" % meta)
    # truncated sample gets its own name so a later full run does not skip the real download
    dest = out_dir / ("acra_entities.sample.csv" if limit else "acra_entities.csv")
    if not dest.exists():
        http.download(url, dest, max_bytes=limit * 1000 if limit else None)
    return {"files": [str(dest)], "records": 1, "notes": "single CSV"}

"""Fetch open-ownership-register: Open Ownership's BODS (Beneficial Ownership Data Standard) datasets.

bods-data.openownership.org publishes each source converted to BODS v0.4 (entity, person and
relationship statements) as json.zip (one JSON-lines file inside), csv.zip, parquet.zip, sqlite.zip and
pgdump. Datasets listed on the index page (currently gleif_version_0_4 and uk_version_0_4); the
dataset names are scraped from the index so new sources are picked up.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N statements of each dataset, streamed from the remote
                json.zip with HTTP Range requests
  limit=None -> every dataset's json.zip (resumable). About 4.4 GB compressed, 62 GB unzipped.
"""

import io
import re
from pathlib import Path

from ofd import http

INDEX = "https://bods-data.openownership.org/"
S3 = "https://oo-bodsdata.s3.amazonaws.com/data/%s/json.zip"


def _datasets():
    html = http.get_text(INDEX)
    names = sorted(set(re.findall(r"oo-bodsdata\.s3\.amazonaws\.com/data/([a-z0-9_]+)/json\.zip", html)))
    if not names:
        raise http.FetchError("no datasets found on " + INDEX)
    return names


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n_total = [], 0
    names = _datasets()
    for ds in names:
        url = S3 % ds
        if limit is None:
            dest = out_dir / (ds + ".json.zip")
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / (ds + ".sample.jsonl")
        n = 0
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for line in io.TextIOWrapper(src, encoding="utf-8", errors="replace"):
                fh.write(line)
                n += 1
                if n >= limit:
                    break
        n_total += n
        files.append(str(dest))
    return {"files": files, "records": n_total or None, "notes": "datasets: %s" % ", ".join(names)}

"""Fetch india-supreme-court-judgments: Supreme Court of India judgments 1950-present (English and regional-language PDFs) from the AWS Open Data bucket indian-supreme-court-judgments (public, no key).

Layout: data/tar/year=YYYY/english|regional/english.tar.tar (judgment PDFs, with a sibling *.index.json listing file names, count and bytes),
metadata/json/year=YYYY/... one JSON per judgment (court, judges, parties, decision date, case numbers) and
metadata/tar | metadata/parquet bundles of the same metadata.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N PDFs (+ their metadata JSON) of one tar, read from the start of the
                tar with an HTTP Range request (no full download)
  limit=None -> every data tar and every metadata tar under the prefixes (resumable; existing files skipped).
                ~74 GB of PDFs.
"""

import io
import re
import tarfile
import urllib.parse
from pathlib import Path

from ofd import http

BUCKET = "https://indian-supreme-court-judgments.s3.amazonaws.com/"
SAMPLE_TAR = "data/tar/year=2020/english/english.tar"
SAMPLE_META_DIR = "metadata/json/year=2020/"


def list_keys(prefix):
    keys, marker = [], ""
    while True:
        t = http.get_text(BUCKET, params={"prefix": prefix, "marker": marker, "max-keys": 1000})
        got = re.findall(r"<Key>(.*?)</Key>.*?<Size>(\d+)</Size>", t)
        keys += [(k, int(s)) for k, s in got]
        if "<IsTruncated>true" in t and got:
            marker = got[-1][0]
        else:
            return keys


def url(key):
    return BUCKET + urllib.parse.quote(key, safe="/=")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        raw = http.get(url(SAMPLE_TAR), max_bytes=limit * 500000 + 2_000_000).content
        tf = tarfile.open(fileobj=io.BytesIO(raw), mode="r|")
        files, n = [], 0
        try:
            for m in tf:
                if not m.isfile() or not m.name.lower().endswith(".pdf"):
                    continue
                body = tf.extractfile(m).read()
                if len(body) != m.size:
                    break
                dest = out_dir / "pdf" / Path(m.name).name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(body)
                files.append(str(dest))
                stem = Path(m.name).name[:-4].replace("_EN", "")
                try:
                    meta = http.get(url(SAMPLE_META_DIR + stem + ".json"), retries=1).content
                    mdest = out_dir / "metadata" / (stem + ".json")
                    mdest.parent.mkdir(parents=True, exist_ok=True)
                    mdest.write_bytes(meta)
                    files.append(str(mdest))
                except http.FetchError:
                    pass
                n += 1
                if n >= limit:
                    break
        except (tarfile.ReadError, EOFError):
            pass
        return {"files": files, "records": n, "notes": "PDFs from the head of " + SAMPLE_TAR}
    files = []
    for prefix in ("data/tar/", "metadata/tar/"):
        for key, size in list_keys(prefix):
            dest = out_dir / key
            if not dest.exists():
                http.download(url(key), dest, timeout=900)
            files.append(str(dest))
    return {"files": files[:50], "records": len(files), "notes": "%d objects" % len(files)}

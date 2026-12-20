"""Fetch harvard-hupd-patent-applications: the Harvard USPTO Patent Dataset (HUPD), 4.5M US patent
applications filed 2004-2018, one JSON per application with abstract, claims, background, summary and
full description. Hosted as Hugging Face dataset HUPD/hupd (CC BY-SA 4.0), one tar.gz per filing year.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~6 MB of the January-2016 sample archive (data/sample-jan-2016.tar.gz),
                gunzipped as a stream; the first N complete application JSONs are written to sample.jsonl
  limit=None -> the fifteen yearly archives data/2004.tar.gz ... data/2018.tar.gz (about 57 GB), saved
                as-is and resumable; the 62 GB all-years.tar is the same content and is not needed
"""

import io
import json
import tarfile
import zlib
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/HUPD/hupd/resolve/main/data/%s"
YEARS = list(range(2004, 2019))


def _sample(out_dir, limit):
    r = http.get(BASE % "sample-jan-2016.tar.gz", max_bytes=max(4_000_000, limit * 400_000))
    raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(r.content)
    n, names = 0, []
    dest = out_dir / "sample.jsonl"
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf, open(dest, "w", encoding="utf-8") as out:
        try:
            for m in tf:
                if not (m.isfile() and m.name.endswith(".json")):
                    continue
                try:
                    obj = json.loads(tf.extractfile(m).read().decode("utf-8"))
                except (EOFError, tarfile.ReadError, ValueError):
                    break  # the tail of the truncated stream
                out.write(json.dumps(obj, ensure_ascii=False) + "\n")
                n += 1
                names.append(m.name)
                if n >= limit:
                    break
        except (EOFError, tarfile.ReadError):
            pass
    return dest, n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest, n = _sample(out_dir, limit)
        return {"files": [str(dest)], "records": n, "notes": "head of data/sample-jan-2016.tar.gz"}
    files = []
    for y in YEARS:
        dest = out_dir / ("%d.tar.gz" % y)
        if not dest.exists():
            http.download(BASE % ("%d.tar.gz" % y), dest, timeout=300)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d yearly archives" % len(files)}

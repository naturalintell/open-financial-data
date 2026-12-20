"""Fetch unarxive-fulltext: unarXive open subset, structured full text of permissively licensed arXiv papers (CC BY-SA 4.0).

Zenodo record 7752615: unarXive_230324_open_subset.tar.xz (4.8 GB; JSONL files with paper id, metadata, abstract,
body text paragraphs with in-text citation markers, bibliography entries linked to other papers, figure and table
captions). The full (all-licence) version, Zenodo 7752754, needs an access request and is not used here.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N JSONL records, taken from a ranged download of the first 6 MB of the
                tar.xz (xz and tar decoded as a stream, so nothing else is downloaded)
  limit=None -> the whole 4.8 GB archive plus README and LICENSE, resumable (existing files are skipped)
"""

import io
import lzma
import tarfile
from pathlib import Path

from ofd import http

REC = "https://zenodo.org/api/records/7752615/files/%s/content"
ARCHIVE = "unarXive_230324_open_subset.tar.xz"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        files = []
        for name in (ARCHIVE, "README", "LICENSE"):
            dest = out_dir / name
            if not dest.exists():
                http.download(REC % name, dest)
            files.append(str(dest))
        return {"files": files, "records": 1, "notes": "full open-subset archive"}
    raw = http.get(REC % ARCHIVE, max_bytes=6_000_000).content
    data = lzma.LZMADecompressor().decompress(raw)
    dest = out_dir / "sample.jsonl"
    rows, member = 0, None
    with open(dest, "wb") as out:
        try:
            tf = tarfile.open(fileobj=io.BytesIO(data), mode="r|")
            for ti in tf:
                if not ti.isfile():
                    continue
                member = ti.name
                fh = tf.extractfile(ti)
                for line in fh:
                    if not line.endswith(b"\n"):
                        break  # truncated by the ranged read
                    out.write(line)
                    rows += 1
                    if rows >= limit:
                        break
                break
        except (tarfile.TarError, EOFError):
            pass
    return {"files": [str(dest)], "records": rows, "notes": "first %d records of %s in %s" % (rows, member, ARCHIVE)}

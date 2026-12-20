"""Fetch un-parallel-corpus-english-documents: the English side of the United Nations Parallel Corpus v1.0 (official
records and other parliamentary documents of the UN in the public domain, 1990-2014, TEI XML, one file per document,
organised language/year/body/symbol).

  Download page  https://www.un.org/dgacm/en/content/uncorpus/Download
  English TEI    UNv1.0-TEI.en.tar.gz.00 (1.07 GB) and UNv1.0-TEI.en.tar.gz.01 (0.56 GB): a split archive, join with
                 `cat UNv1.0-TEI.en.tar.gz.0* > en.tar.gz` and untar.
  Other languages (ar, es, fr, ru, zh) and the 6-way aligned subset are listed on the same page; only English is fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N megabytes of part .00 (a truncated gzip, still readable as a tar prefix)
  limit=None -> both parts in full (1.6 GB); resumable through http.download (.part files)
"""

from pathlib import Path

from ofd import http

BASE = "https://www.un.org/dgacm/sites/www.un.org.dgacm/files/files/UNCORPUS/"
PARTS = ["UNv1.0-TEI.en.tar.gz.00", "UNv1.0-TEI.en.tar.gz.01"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for name in PARTS[:1] if limit is not None else PARTS:
        dest = out_dir / name
        cap = limit * 1_000_000 if limit is not None else None
        if not dest.exists():
            http.download(BASE + name, dest, max_bytes=cap, timeout=600)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(files),
        "notes": "%d archive part(s), %.1f MB; join parts with cat, then tar xzf" % (len(files), nbytes / 1e6),
    }

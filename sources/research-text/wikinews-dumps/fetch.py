"""Fetch wikinews-dumps: Wikinews article dumps (wikitext XML) for every language edition.

https://dumps.wikimedia.org/<wiki>/latest/<wiki>-latest-pages-articles.xml.bz2   (wiki = enwikinews, frwikinews, ...)
Keyless, official bulk files. English Wikinews carries ~25k original-reporting articles 2004-2019 plus archive.

fetch(out_dir, limit=None)
  limit=N    -> first ~4 MB of the compressed English dump, decompressed progressively (bz2 streams are valid up to
                the cut), plus the dump size of the first N editions.
  limit=None -> the complete dump of every edition in WIKIS, resumable (existing files skipped), kept as .bz2.
"""

import bz2
from pathlib import Path

from ofd import http

WIKIS = [
    "enwikinews",
    "frwikinews",
    "ruwikinews",
    "ptwikinews",
    "eswikinews",
    "dewikinews",
    "zhwikinews",
    "arwikinews",
    "itwikinews",
    "plwikinews",
    "svwikinews",
    "srwikinews",
    "cawikinews",
    "jawikinews",
    "cswikinews",
    "trwikinews",
    "fawikinews",
    "hewikinews",
    "rowikinews",
    "nowikinews",
    "fiwikinews",
    "ukwikinews",
    "elwikinews",
    "bswikinews",
    "tawikinews",
    "thwikinews",
    "kowikinews",
    "huwikinews",
    "bgwikinews",
    "etwikinews",
    "slwikinews",
    "ltwikinews",
    "swwikinews",
    "sqwikinews",
    "ptwikinews",
    "afwikinews",
    "knwikinews",
    "sdwikinews",
]
BASE = "https://dumps.wikimedia.org/%s/latest/%s-latest-pages-articles.xml.bz2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, sizes = [], {}
    if limit is not None:
        for w in WIKIS[: max(1, min(limit, 5))]:
            try:
                sizes[w] = http.content_length(BASE % (w, w))
            except http.FetchError:
                sizes[w] = None
        w = "enwikinews"
        raw = http.get(BASE % (w, w), max_bytes=4_000_000).content
        dec = bz2.BZ2Decompressor()
        text = dec.decompress(raw)
        dest = out_dir / "enwikinews-first-4MB.xml"
        dest.write_bytes(text)
        (out_dir / "dump_sizes.txt").write_text("\n".join("%s\t%s" % kv for kv in sizes.items()) + "\n")
        return {
            "files": [str(dest), str(out_dir / "dump_sizes.txt")],
            "records": text.count(b"<page>"),
            "notes": "decompressed prefix of the English dump; sizes (bytes) of %d editions: %s" % (len(sizes), sizes),
        }
    for w in dict.fromkeys(WIKIS):
        dest = out_dir / ("%s-latest-pages-articles.xml.bz2" % w)
        if dest.exists():
            continue
        try:
            http.download(BASE % (w, w), dest, timeout=600)
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d edition dumps" % len(files)}

"""Fetch chronicling-america-ocr: Library of Congress Chronicling America, OCR text of ~21M digitised US newspaper pages 1736-1963.

Bulk batches: https://chroniclingamerica.loc.gov/data/ocr/<batch>.tar.bz2 (index page lists name, date, size; 3,000+
batches, ~2.5 TB compressed). Each tarball holds per-page OCR text (ocr.txt) and ALTO XML. Keyless, public domain
(LoC: no known copyright restrictions on pre-1964 issues). Financial value: daily market reports, stock tables,
bank notices, panic-era coverage (1873, 1893, 1907, 1929) with state and LCCN metadata in the paths.

fetch(out_dir, limit=None)
  limit=N    -> N of the smallest batches above 5 MB (full batch download), keeping only the *.txt OCR members.
  limit=None -> every batch tarball, kept whole and resumable (skip existing); the collection run extracts txt.
"""

import re
import tarfile
from pathlib import Path

from ofd import http

INDEX = "https://chroniclingamerica.loc.gov/data/ocr/"
MULT = {"KB": 1e3, "MB": 1e6, "GB": 1e9, "B": 1}


def _batches():
    html = http.get_text(INDEX, timeout=120)
    rows = re.findall(r'href="([^"]+\.tar\.bz2)">[^<]*</a></td>\s*<td>([^<]*)</td>\s*<td>([\d.]+) (\w+)</td>', html)
    return [(n, d, float(s) * MULT.get(u, 1)) for n, d, s, u in rows]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _batches()
    files, pages = [], 0
    if limit is not None:
        rows = sorted([r for r in rows if r[2] > 5e6], key=lambda r: r[2])[: max(1, min(limit, 3))]
        for name, _, _ in rows:
            tmp = out_dir / name
            http.download(INDEX + name, tmp, timeout=300)
            with tarfile.open(tmp, "r:bz2") as t:
                for m in t:
                    if m.isfile() and m.name.endswith(".txt"):
                        dest = out_dir / (name.replace(".tar.bz2", "") + "__" + m.name.replace("/", "_"))
                        dest.write_bytes(t.extractfile(m).read())
                        pages += 1
                        if len(files) < 30:
                            files.append(str(dest))
            tmp.unlink()
        return {"files": files, "records": pages, "notes": "OCR pages from %d small batches of %d listed" % (len(rows), len(_batches()))}
    for name, _, _ in rows:
        dest = out_dir / name
        if dest.exists():
            continue
        http.download(INDEX + name, dest, timeout=1800)
        files.append(str(dest))
    return {"files": files[:50], "records": len(files), "notes": "%d batch tarballs" % len(files)}

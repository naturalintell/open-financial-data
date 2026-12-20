"""Fetch bcra-argentina-comunicaciones: Banco Central de la Republica Argentina Comunicaciones "A" and "B" (full text PDFs).

BCRA publishes every regulatory communication as a PDF at a predictable path:
  https://www.bcra.gob.ar/archivos/Pdfs/comytexord/A<n>.pdf   Comunicaciones "A": rules and ordered texts (prudential, exchange, payments)
  https://www.bcra.gob.ar/archivos/Pdfs/comytexord/B<n>.pdf   Comunicaciones "B": notices and information
(the old /Pdfs/comytexord/ path 301-redirects here). Numbers run roughly A1000-A8550 and B1000-B13300 with gaps; missing numbers
return HTTP 404 (a large HTML page, ignored). Older low-numbered PDFs do not exist online.

fetch(out_dir, limit=None)
  limit=N    -> N numbers spread evenly over both ranges (same request and parsing path as the full run)
  limit=None -> every number in both ranges (about 20,000 requests); resumable, existing files are skipped
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://www.bcra.gob.ar/archivos/Pdfs/comytexord/%s%d.pdf"
RANGES = (("A", 1000, 8600), ("B", 1000, 13400))


def _ids():
    out = []
    for letter, lo, hi in RANGES:
        out += [(letter, n) for n in range(lo, hi + 1)]
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    ids = _ids()
    if limit is not None and len(ids) > limit:
        step = len(ids) / float(limit)
        ids = [ids[int(i * step)] for i in range(limit)]
    files, found, tried = [], 0, 0
    index = out_dir / "index.jsonl"
    with open(index, "w", encoding="utf-8") as fh:
        for letter, n in ids:
            dest = out_dir / "pdf" / ("%s%d.pdf" % (letter, n))
            tried += 1
            if not (dest.exists() and dest.stat().st_size > 0):
                try:
                    http.download(BASE % (letter, n), dest, max_bytes=40_000_000)
                except http.FetchError as e:
                    if e.status in (403, 404, 410):
                        fh.write(json.dumps({"id": "%s%d" % (letter, n), "found": False}) + "\n")
                        continue
                    raise
                head = dest.read_bytes()[:5] if dest.exists() else b""
                if head != b"%PDF-":  # soft-404 HTML
                    dest.unlink()
                    fh.write(json.dumps({"id": "%s%d" % (letter, n), "found": False}) + "\n")
                    continue
            found += 1
            files.append(str(dest))
            fh.write(json.dumps({"id": "%s%d" % (letter, n), "found": True, "file": dest.name}) + "\n")
    return {"files": [str(index)] + files, "records": found, "notes": "%d numbers tried, %d PDFs found" % (tried, found)}

"""Fetch germany-offeneregister: OffeneRegister.de, the open German commercial-register dump (CC BY 4.0).

OpenCorporates published (June 2017 - Jan 2019 collection) about 5.1 million German companies with officers,
registered addresses and register-court identifiers, taken from the Handelsregisterbekanntmachungen, as one
JSON-lines file: https://daten.offeneregister.de/de_companies_ocdata.jsonl.bz2 (260 MB, bzip2).
It is a frozen snapshot (the official portals forbid scraping), so there is nothing to update.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read the first ~3 MB of the bz2 file with an HTTP Range request, decompress
                incrementally and keep the first N complete JSON lines
  limit=None -> download the whole bz2 file (resumable)
"""

import bz2
import json
from pathlib import Path

from ofd import http

URL = "https://daten.offeneregister.de/de_companies_ocdata.jsonl.bz2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "de_companies_ocdata.jsonl.bz2"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": None, "notes": "full bz2 snapshot"}
    r = http.get(URL, max_bytes=3 * 1024 * 1024)
    raw, data = b"", r.content
    while data:  # the file is a multi-stream bz2 (many 900 KB streams): decode as many as were downloaded
        dec = bz2.BZ2Decompressor()
        try:
            raw += dec.decompress(data)
        except (OSError, ValueError):
            break
        if not dec.eof:
            break
        data = dec.unused_data
    text = raw.decode("utf-8", errors="ignore")
    lines = text.split("\n")[:-1][:limit]  # last line of a truncated stream may be partial
    rows = []
    for ln in lines:
        try:
            rows.append(json.loads(ln))
        except ValueError:
            break
    dest = out_dir / "de_companies_ocdata.sample.jsonl"
    dest.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    return {"files": [str(dest)], "records": len(rows), "notes": "first %d companies of the snapshot" % len(rows)}

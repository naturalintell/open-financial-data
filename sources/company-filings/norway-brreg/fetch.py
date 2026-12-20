"""Fetch norway-brreg: Bronnoysund Register Centre open data (Enhetsregisteret).

Official bulk downloads from data.brreg.no (no key, no limits stated):
  enheter       all registered entities, gzip JSON array   (~210 MB gz, ~1.2M entities)
  underenheter  all sub-units / establishments, gzip JSON  (needs the underenhet Accept header)
  roller        all roles (board, CEO, auditor, accountant...) per entity, gzip JSON (~130 MB gz)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read only the first ~4 MB of the enheter bulk file with an HTTP Range
                request, inflate it incrementally and keep the first N complete entities
  limit=None -> download all three bulk files (resumable: existing files skipped)
"""

import json
import zlib
from pathlib import Path

from ofd import http

BASE = "https://data.brreg.no/enhetsregisteret/api/"
FILES = {
    "enheter": (BASE + "enheter/lastned", "application/vnd.brreg.enhetsregisteret.enhet.v2+gzip;charset=UTF-8"),
    "underenheter": (BASE + "underenheter/lastned", "application/vnd.brreg.enhetsregisteret.underenhet.v2+gzip;charset=UTF-8"),
    "roller": (BASE + "roller/totalbestand", "application/gzip"),
}


def _first_records(raw, n):
    """Yield the first n objects of a gzip-compressed JSON array from a truncated download."""
    text = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw).decode("utf-8", errors="ignore")
    dec = json.JSONDecoder()
    i = text.index("[") + 1
    out = []
    while len(out) < n:
        while i < len(text) and text[i] in " ,\r\n":
            i += 1
        try:
            obj, i = dec.raw_decode(text, i)
        except ValueError:
            break
        out.append(obj)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        url, accept = FILES["enheter"]
        r = http.get(url, headers={"Accept": accept}, max_bytes=4 * 1024 * 1024)
        rows = _first_records(r.content, limit)
        dest = out_dir / "enheter.sample.jsonl"
        dest.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
        return {"files": [str(dest)], "records": len(rows), "notes": "first %d entities of the enheter bulk file" % len(rows)}
    files = []
    for name, (url, accept) in FILES.items():
        dest = out_dir / (name + ".json.gz")
        if not dest.exists():
            http.download(url, dest, headers={"Accept": accept})
        files.append(str(dest))
    return {"files": files, "records": None, "notes": "3 bulk gzip files"}

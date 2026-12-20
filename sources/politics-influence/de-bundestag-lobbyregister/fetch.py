"""Fetch de-bundestag-lobbyregister: the German Bundestag Lobbyregister, one JSON document with every register entry in full.

Endpoint (keyless, official open-data download of the whole register incl. entry details):
  https://www.lobbyregister.bundestag.de/sucheDetailJson?sort=REGISTRATION_DESC     (~500 MB, all entries)
  https://www.lobbyregister.bundestag.de/sucheJson?sort=REGISTRATION_DESC           (~18 MB, summary only)

Output:
  lobbyregister_details.json   the raw download (sample mode: first max_bytes only, so truncated)
  entries.jsonl                one complete register entry per line (sample mode: first `limit` entries)

fetch(out_dir, limit=None)
  limit=N   -> read only the first ~N entries (a byte-range cut of the detail document)
  limit=None-> download the whole register (resumable) and split it into entries.jsonl
"""

import json
from pathlib import Path

from ofd import http

DETAIL = "https://www.lobbyregister.bundestag.de/sucheDetailJson"
SUMMARY = "https://www.lobbyregister.bundestag.de/sucheJson"
PARAMS = {"sort": "REGISTRATION_DESC"}
APPROX_BYTES_PER_ENTRY = 90_000  # measured: ~500 MB / 7000 entries ~ 70 kB; leave headroom


def _iter_entries(path):
    """Stream the objects of the top-level "results" array without loading the file."""
    dec = json.JSONDecoder()
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        buf = ""
        started = False
        while True:
            chunk = fh.read(4 << 20)
            if chunk:
                buf += chunk
            if not started:
                i = buf.find('"results"')
                if i < 0:
                    if not chunk:
                        return
                    continue
                j = buf.find("[", i)
                if j < 0:
                    continue
                buf = buf[j + 1 :]
                started = True
            while True:
                buf = buf.lstrip(" \n\r\t,")
                if not buf or buf[0] == "]":
                    break
                try:
                    obj, end = dec.raw_decode(buf)
                except ValueError:
                    break  # incomplete object, read more
                yield obj
                buf = buf[end:]
            if not chunk:
                return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "lobbyregister_details.json"
    max_bytes = None if limit is None else max(2_000_000, limit * APPROX_BYTES_PER_ENTRY)
    http.download(DETAIL, raw, params=PARAMS, max_bytes=max_bytes, timeout=600)
    n = 0
    jl = out_dir / "entries.jsonl"
    with open(jl, "w", encoding="utf-8") as out:
        for entry in _iter_entries(raw):
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")
            n += 1
            if limit is not None and n >= limit:
                break
    if limit is not None:
        raw.unlink()  # the truncated raw cut is not valid JSON; the complete entries are in entries.jsonl
    return {"files": [str(jl)], "records": n, "notes": "%d register entries (full detail JSON, keyless download)" % n}

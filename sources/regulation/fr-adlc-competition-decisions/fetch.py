"""Fetch fr-adlc-competition-decisions: full text of every decision and opinion of the French competition authority since 1988.

Official open dataset on data.gouv.fr (Autorite de la concurrence, Licence Ouverte v2.0), refreshed weekly:
  adlc-texte-complet-publications.json     French full text, one JSON object per publication (~222 MB, ~6,700 records)
  adlc-texte-complet-publications-en.json  the translated subset (~9 MB)
  metadata-publications-adlc.csv           id, sectors, companies, fine amount per publication (~2.4 MB)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~N records of each JSON file (a byte-range of the same files, parsed with the
                same incremental decoder) plus the whole metadata CSV
  limit=None -> the three files in full, then the JSON arrays are split into one JSON line per decision
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://www.data.gouv.fr/api/1/datasets/r/"
FILES = {
    "fr": ("be23f793-a37b-4613-8a80-c6b4116058fb", "adlc-texte-complet-publications.json"),
    "en": ("0274f7a6-5c25-4524-9253-48cca4bc36b7", "adlc-texte-complet-publications-en.json"),
}
META = ("f5311517-e389-4951-9196-3daf3f3a7193", "metadata-publications-adlc.csv")
BYTES_PER_RECORD = 40_000  # sample sizing only (mean record is ~33 kB)


def _records(path, max_records=None):
    """Yield the objects of a (possibly truncated) top-level JSON array without loading it whole."""
    dec = json.JSONDecoder()
    buf = open(path, "r", encoding="utf-8", errors="ignore").read()
    i = buf.find("[") + 1
    n = 0
    while True:
        while i < len(buf) and buf[i] in " \r\n\t,":
            i += 1
        if i >= len(buf) or buf[i] != "{":
            return
        try:
            obj, i = dec.raw_decode(buf, i)
        except ValueError:
            return  # truncated tail of a sample download
        yield obj
        n += 1
        if max_records and n >= max_records:
            return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    notes = []
    http.download(BASE + META[0], out_dir / META[1])
    files.append(str(out_dir / META[1]))
    for lang, (rid, name) in FILES.items():
        raw = out_dir / name
        cap = None if limit is None else max(1_500_000, limit * BYTES_PER_RECORD)
        if limit is None and raw.exists():
            pass  # resumable: keep a completed download
        else:
            http.download(BASE + rid, raw, max_bytes=cap)
        jl = out_dir / ("decisions_%s.jsonl" % lang)
        n = 0
        with open(jl, "w", encoding="utf-8") as fh:
            for rec in _records(raw, max_records=limit):
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
        if limit is not None:
            raw.unlink()  # sample keeps only the parsed JSON lines
        else:
            pass
        files.append(str(jl))
        total += n if lang == "fr" else 0
        notes.append("%s: %d records" % (lang, n))
    return {"files": files, "records": total, "notes": "; ".join(notes)}

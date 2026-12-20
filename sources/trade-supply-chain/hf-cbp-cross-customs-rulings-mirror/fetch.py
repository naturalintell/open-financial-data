"""Fetch hf-cbp-cross-customs-rulings-mirror: full text of 54,558 US Customs (CBP) CROSS binding rulings, 2000-2025,
from the Hugging Face dataset orlandowhite/hts-cross-rulings.

The original CROSS search (rulings.cbp.gov) is behind a reCAPTCHA, so cbp-cross-rulings is blocked. The rulings are
US government works; this dataset is a third-party copy: one JSON array of objects with
  ruling_id (NY I84264, HQ H123456), date, hts_code, original_ruling_text (the verbatim letter)
plus LLM-written fields (short_product_description, full_description, reasoning, ruling_info) that are NOT CBP text
and are dropped here.

fetch(out_dir, limit=None)
  limit=N    -> first ~N rulings (a byte-range of cross_rulings.json parsed with the same incremental decoder)
  limit=None -> the whole 292 MB file, then one JSON line per ruling (verbatim fields only)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://huggingface.co/datasets/orlandowhite/hts-cross-rulings/resolve/main/cross_rulings.json"
KEEP = ("ruling_id", "date", "hts_code", "original_ruling_text")
BYTES_PER_RULING = 6_000  # sample sizing only (about 4,000 bytes of text plus the LLM fields)


def _records(path, max_records=None):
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
            return
        yield obj
        n += 1
        if max_records and n >= max_records:
            return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "cross_rulings.json"
    cap = None if limit is None else max(500_000, limit * BYTES_PER_RULING)
    if not (limit is None and raw.exists()):
        http.download(URL, raw, max_bytes=cap)
    jl = out_dir / "cross_rulings.jsonl"
    n = 0
    with open(jl, "w", encoding="utf-8") as fh:
        for rec in _records(raw, max_records=limit):
            fh.write(json.dumps({k: rec.get(k) for k in KEEP}, ensure_ascii=False) + "\n")
            n += 1
    if limit is not None:
        raw.unlink()
    return {"files": [str(jl)], "records": n, "notes": "%d rulings (verbatim letter text only)" % n}

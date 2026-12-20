"""Fetch wikidata-organizations: companies and other organisations extracted from the Wikidata JSON dump.

Wikidata has no usable bulk API for this (the SPARQL endpoint times out on class scans), so we
stream the official dump https://dumps.wikimedia.org/wikidatawiki/entities/latest-all.json.bz2
(a single bz2 stream, one JSON entity per line) and keep entities that look like companies:
  - instance of (P31) a company-like class, or
  - carry a finance identifier: LEI P1278, ISIN P946, SEC CIK P5531, OpenCorporates id P1320,
    stock exchange P414 or ticker P249.
Each kept entity is slimmed to: id, English label/description/aliases, enwiki title, sitelink count
and a flattened set of ownership/finance claims (parent organisation, owned by, subsidiaries, industry,
country, HQ, inception/dissolution, CEO/chair/board, revenue, employees, market cap, identifiers).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read the dump prefix by HTTP Range in 8 MB steps until N organisations
                matched (or 240 MB of compressed data were scanned; early Q-ids are dense in big companies)
  limit=None -> download the full ~104 GB dump (resumable, to out_dir/latest-all.json.bz2), then filter it
                locally into organizations-NNN.jsonl shards. The bz2 stream cannot be resumed mid-way, so
                the filtering pass restarts from the beginning if interrupted (the download is kept).
"""

import bz2
import json
from pathlib import Path

from ofd import http

DUMP = "https://dumps.wikimedia.org/wikidatawiki/entities/latest-all.json.bz2"
STEP = 8_000_000
SAMPLE_SCAN_CAP = 240_000_000
ORG_CLASSES = {
    "Q4830453",
    "Q891723",
    "Q6881511",
    "Q783794",
    "Q167037",
    "Q22687",
    "Q658255",
    "Q1269299",
    "Q2085381",
    "Q1210636",
    "Q15911314",
    "Q43229",
    "Q1058914",
    "Q161726",
}  # business, public co, enterprise, company, corporation, bank, subsidiary, ...
ID_PROPS = {"P1278", "P946", "P5531", "P1320", "P414", "P249"}
KEEP = [
    "P17",
    "P159",
    "P452",
    "P571",
    "P576",
    "P749",
    "P127",
    "P355",
    "P1830",
    "P169",
    "P488",
    "P3320",
    "P112",
    "P1454",
    "P856",
    "P2139",
    "P1128",
    "P2226",
    "P414",
    "P249",
    "P946",
    "P1278",
    "P5531",
    "P1320",
    "P3225",
    "P2088",
    "P1138",
    "P1056",
    "P1037",
    "P2828",
    "P463",
    "P31",
    "P279",
]
SHARD = 200_000


def _val(snak):
    dv = snak.get("datavalue")
    if not dv:
        return None
    v = dv.get("value")
    if isinstance(v, dict):
        if "id" in v:
            return v["id"]
        if "amount" in v:
            return v["amount"]
        if "time" in v:
            return v["time"]
        if "text" in v:
            return v["text"]
        return None
    return v


def slim(e):
    claims = e.get("claims") or {}
    inst = {_val(c.get("mainsnak", {})) for c in claims.get("P31", [])}
    if not (inst & ORG_CLASSES or ID_PROPS & set(claims)):
        return None
    out = {"id": e["id"]}
    for key, field in (("labels", "label"), ("descriptions", "description")):
        out[field] = (e.get(key) or {}).get("en", {}).get("value")
    out["aliases"] = [a["value"] for a in (e.get("aliases") or {}).get("en", [])]
    sl = e.get("sitelinks") or {}
    out["sitelinks"] = len(sl)
    out["enwiki"] = (sl.get("enwiki") or {}).get("title")
    cl = {}
    for p in KEEP:
        vals = [_val(c.get("mainsnak", {})) for c in claims.get(p, [])]
        vals = [v for v in vals if v is not None]
        if vals:
            cl[p] = vals
    out["claims"] = cl
    return out


def _chunks_remote(cap):
    off = 0
    while off < cap:
        r = http.request(DUMP, headers={"Range": "bytes=%d-%d" % (off, off + STEP - 1)}, accept_gzip=False)
        if not r.content:
            return
        yield r.content
        off += len(r.content)


def _chunks_local(path):
    with open(path, "rb") as fh:
        while True:
            b = fh.read(1 << 24)
            if not b:
                return
            yield b


def _entities(chunks):
    d = bz2.BZ2Decompressor()
    buf = b""
    for c in chunks:
        if d.eof:
            break
        buf += d.decompress(c)
        *lines, buf = buf.split(b"\n")
        for ln in lines:
            ln = ln.rstrip().rstrip(b",")
            if ln.startswith(b"{"):
                yield json.loads(ln)
            yield None  # progress tick: lets the caller stop between lines


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dump = out_dir / "latest-all.json.bz2"
        http.download(DUMP, dump)
        chunks = _chunks_local(dump)
    else:
        chunks = _chunks_remote(SAMPLE_SCAN_CAP)
    kept = scanned = shard = 0
    files, fh = [], None
    try:
        for e in _entities(chunks):
            if e is None:
                continue
            scanned += 1
            rec = slim(e)
            if rec is None:
                continue
            if fh is None or (limit is None and kept % SHARD == 0 and kept):
                if fh:
                    fh.close()
                shard += 1
                path = out_dir / ("organizations-%03d.jsonl" % shard)
                files.append(str(path))
                fh = open(path, "w", encoding="utf-8")
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            kept += 1
            if limit is not None and kept >= limit:
                break
    finally:
        if fh:
            fh.close()
    return {"files": files, "records": kept, "notes": "kept %d organisations out of %d entities scanned" % (kept, scanned)}

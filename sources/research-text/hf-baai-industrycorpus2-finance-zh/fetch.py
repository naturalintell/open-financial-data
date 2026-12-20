"""Fetch hf-baai-industrycorpus2-finance-zh: BAAI IndustryCorpus2 finance and economics subset, Chinese part.

Repo: https://huggingface.co/datasets/BAAI/IndustryCorpus2_finance_economics (apache-2.0, not gated)
  chinese/{high,middle,low}/rank_*.parquet  (51 files, 40.8 GB, 13 columns: text, quality scores, industry_type ...)
  english/...                               (not fetched here; a different language and source)

fetch(out_dir, limit=None)
  Always: repo tree (tree.json, file sizes) and README.
  limit=N    -> sample mode: the first N documents (default 100) of the first Chinese parquet file, read with
                two HTTP Range requests (parquet footer is not needed: the first column chunk is a snappy-compressed
                dictionary page holding the text values), written as docs.jsonl.  The datasets-server /rows
                endpoint does not work for this repo (single 870 MB row group per file exceeds its scan limit).
  limit=None -> every chinese/*.parquet file downloaded raw (resumable; existing complete files are skipped).
                Read them with pyarrow (column `text`; `quality_score` and `industry_type` are useful filters).
"""

import json
from pathlib import Path

from ofd import http

REPO = "BAAI/IndustryCorpus2_finance_economics"
HUB = "https://huggingface.co/api/datasets/" + REPO + "/tree/main"
RESOLVE = "https://huggingface.co/datasets/" + REPO + "/resolve/main/"


def _snappy(buf):
    """Raw snappy block decompressor (pure Python)."""
    pos, shift, n = 0, 0, 0
    while True:
        b = buf[pos]
        pos += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            break
        shift += 7
    out = bytearray()
    L = len(buf)
    while pos < L:
        tag = buf[pos]
        pos += 1
        t = tag & 3
        if t == 0:
            ln = tag >> 2
            if ln >= 60:
                nb = ln - 59
                ln = int.from_bytes(buf[pos : pos + nb], "little")
                pos += nb
            ln += 1
            out += buf[pos : pos + ln]
            pos += ln
            continue
        if t == 1:
            ln = ((tag >> 2) & 7) + 4
            off = ((tag >> 5) << 8) | buf[pos]
            pos += 1
        elif t == 2:
            ln = (tag >> 2) + 1
            off = int.from_bytes(buf[pos : pos + 2], "little")
            pos += 2
        else:
            ln = (tag >> 2) + 1
            off = int.from_bytes(buf[pos : pos + 4], "little")
            pos += 4
        start = len(out) - off
        if off >= ln:
            out += out[start : start + ln]
        else:
            for i in range(ln):
                out.append(out[start + i])
    if len(out) != n:
        raise ValueError("snappy length mismatch %d != %d" % (len(out), n))
    return bytes(out)


def _thrift_page_header(b, pos):
    """Parse a Parquet PageHeader (thrift compact). Returns (dict of top-level i32 fields, end position)."""
    fields = {}

    def varint():
        nonlocal pos
        r = s = 0
        while True:
            x = b[pos]
            pos += 1
            r |= (x & 0x7F) << s
            if not x & 0x80:
                return r
            s += 7

    def struct(depth):
        nonlocal pos
        last = 0
        res = {}
        while True:
            h = b[pos]
            pos += 1
            if h == 0:
                return res
            delta, typ = h >> 4, h & 0xF
            fid = last + delta if delta else (varint() >> 1)
            last = fid
            if typ in (1, 2):
                res[fid] = typ == 1
            elif typ in (4, 5, 6):
                v = varint()
                res[fid] = (v >> 1) ^ -(v & 1)
            elif typ == 12:
                res[fid] = struct(depth + 1)
            else:
                raise ValueError("unsupported thrift type %d" % typ)

    fields = struct(0)
    return fields, pos


def _dictionary_docs(url, limit):
    head = http.get(url, headers={"Range": "bytes=0-9000000"}, max_bytes=9_100_000).content
    if head[:4] != b"PAR1":
        raise ValueError("not a parquet file")
    hdr, end = _thrift_page_header(head, 4)
    ptype, usize, csize = hdr[1], hdr[2], hdr[3]
    if ptype != 2:
        raise ValueError("first page is not a dictionary page (type %s)" % ptype)
    page = head[end : end + csize]
    if len(page) < csize:  # dictionary larger than the prefetched range: fetch exactly the rest
        page = http.get(url, headers={"Range": "bytes=%d-%d" % (end, end + csize - 1)}, max_bytes=csize + 10).content
    raw = _snappy(page)
    docs, pos = [], 0
    while pos + 4 <= len(raw) and (limit is None or len(docs) < limit):
        ln = int.from_bytes(raw[pos : pos + 4], "little")
        docs.append(raw[pos + 4 : pos + 4 + ln].decode("utf-8", "replace"))
        pos += 4 + ln
    return docs, {"dictionary_page_compressed": csize, "dictionary_page_uncompressed": usize}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = http.get_json(HUB, params={"recursive": "true"})
    (out_dir / "tree.json").write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")
    zh = sorted(
        (f for f in tree if f.get("type") == "file" and f["path"].startswith("chinese/") and f["path"].endswith(".parquet")),
        key=lambda f: f["path"],
    )
    files = [str(out_dir / "tree.json")]
    records = 0
    notes = "%d chinese parquet files, %.1f GB" % (len(zh), sum(f["size"] for f in zh) / 1e9)
    if limit is not None:
        docs, info = _dictionary_docs(RESOLVE + zh[0]["path"], limit)
        p = out_dir / "docs.jsonl"
        with open(p, "w", encoding="utf-8") as fh:
            for i, d in enumerate(docs):
                fh.write(json.dumps({"i": i, "file": zh[0]["path"], "text": d}, ensure_ascii=False) + "\n")
        files.append(str(p))
        records = len(docs)
        notes += "; sample = first %d documents of %s; %s" % (len(docs), zh[0]["path"], info)
        return {"files": files, "records": records, "notes": notes}
    for f in zh:
        dest = out_dir / "raw" / f["path"]
        if dest.exists() and dest.stat().st_size == f["size"]:
            continue
        http.download(RESOLVE + f["path"], dest, timeout=600)
        files.append(str(dest))
        records += 1
    return {"files": files, "records": records, "notes": notes + "; downloaded %d parquet files" % records}

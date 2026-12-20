"""Fetch hf-mitchel-irs-private-letter-rulings: text of 45,587 IRS written determinations (private letter rulings, TAMs, CCAs; 1999-2026), from the Hugging Face mirror andrew-mitchel/private-letter-rulings.

Source: Hugging Face dataset andrew-mitchel/private-letter-rulings (MIT licence on the card), one parquet file `plrs.parquet` with 45,587 rows.
Columns used: wd_number (9-digit IRS written determination number: year, week of release, sequence) and text (pdfminer text, OCR by pytesseract where the PDF is an image).

The repo's standard library has no parquet reader, so this fetcher carries a small one (Thrift footer, snappy and
gzip pages, PLAIN and dictionary encoding, BYTE_ARRAY columns only), reads the remote file through HTTP Range
requests (http.RangeFile) and writes one JSON line per row.

fetch(out_dir, limit=None)
  limit=N    -> the first N rows (about 10-15 MB of Range reads: the first dictionary page of the text column)
  limit=None -> every row: the whole 175-210 MB file is read in 1 MB Range blocks and decoded in pure Python
                (several minutes of CPU); written to irs_private_letter_rulings.jsonl
"""

import json
import struct
import zlib
from pathlib import Path

from ofd import http

URL = "https://huggingface.co/datasets/andrew-mitchel/private-letter-rulings/resolve/main/plrs.parquet"
KEY_COLUMN = "wd_number"
TEXT_COLUMN = "text"

# ---- minimal parquet reader (stdlib) ---------------------------------------------------------------------------


def snappy_decompress(buf):
    pos = 0
    n = 0
    shift = 0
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
        else:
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
    return bytes(out)


class Thrift:
    def __init__(self, b, pos=0):
        self.b = b
        self.pos = pos

    def varint(self):
        r = 0
        s = 0
        while True:
            c = self.b[self.pos]
            self.pos += 1
            r |= (c & 0x7F) << s
            if not c & 0x80:
                return r
            s += 7

    def zigzag(self):
        n = self.varint()
        return (n >> 1) ^ -(n & 1)

    def value(self, t):
        if t in (1, 2):
            return t == 1
        if t == 3:
            v = self.b[self.pos]
            self.pos += 1
            return v
        if t in (4, 5, 6):
            return self.zigzag()
        if t == 7:
            v = struct.unpack("<d", self.b[self.pos : self.pos + 8])[0]
            self.pos += 8
            return v
        if t == 8:
            n = self.varint()
            v = self.b[self.pos : self.pos + n]
            self.pos += n
            return v
        if t in (9, 10):
            h = self.b[self.pos]
            self.pos += 1
            n = h >> 4
            et = h & 15
            if n == 15:
                n = self.varint()
            return [self.value(et) for _ in range(n)]
        if t == 12:
            return self.struct()
        raise ValueError("thrift type %d" % t)

    def struct(self):
        d = {}
        last = 0
        while True:
            h = self.b[self.pos]
            self.pos += 1
            if h == 0:
                return d
            t = h & 15
            delta = h >> 4
            fid = last + delta if delta else self.zigzag()
            last = fid
            if t in (1, 2):
                d[fid] = t == 1
            else:
                d[fid] = self.value(t)


def read_footer(tail):
    """tail: the last bytes of the file (at least footer length + 8)."""
    flen = struct.unpack("<I", tail[-8:-4])[0]
    return Thrift(tail[-8 - flen : -8]).struct(), flen


def _hybrid(b, pos, bit_width, count):
    out = []
    while len(out) < count:
        h = 0
        s = 0
        while True:
            c = b[pos]
            pos += 1
            h |= (c & 0x7F) << s
            if not c & 0x80:
                break
            s += 7
        if h & 1:
            groups = h >> 1
            nvals = groups * 8
            nbytes = groups * bit_width
            chunk = int.from_bytes(b[pos : pos + nbytes], "little")
            pos += nbytes
            mask = (1 << bit_width) - 1
            for i in range(nvals):
                out.append((chunk >> (i * bit_width)) & mask)
        else:
            run = h >> 1
            nb = (bit_width + 7) // 8
            v = int.from_bytes(b[pos : pos + nb], "little") if nb else 0
            pos += nb
            out.extend([v] * run)
    return out[:count], pos


def column_pages(f, col_meta, max_bytes=None):
    """Yield lists of str values from the pages of one BYTE_ARRAY column chunk (optional, flat). f: file-like with seek/read."""
    codec = col_meta[4]
    start = col_meta.get(11) or col_meta[9]
    if 11 in col_meta and col_meta[11] and col_meta[11] < col_meta[9]:
        start = col_meta[11]
    total = col_meta[7]
    f.seek(start)
    raw = f.read(min(total, max_bytes) if max_bytes else total)
    pos = 0
    dictionary = None
    while pos < len(raw):
        t = Thrift(raw, pos)
        ph = t.struct()
        pos = t.pos
        csize = ph[3]
        if pos + csize > len(raw):
            return
        body = raw[pos : pos + csize]
        pos += csize
        if codec == 1:
            body = snappy_decompress(body)
        elif codec == 2:
            body = zlib.decompress(body, 31)
        elif codec != 0:
            raise ValueError("codec %d unsupported" % codec)
        ptype = ph[1]
        if ptype == 2:
            n = ph[7][1]
            p = 0
            dictionary = []
            for _ in range(n):
                ln = struct.unpack("<I", body[p : p + 4])[0]
                p += 4
                dictionary.append(body[p : p + ln].decode("utf-8", "replace"))
                p += ln
        elif ptype == 0:
            dh = ph[5]
            nvals = dh[1]
            enc = dh[2]
            p = 0
            ln = struct.unpack("<I", body[p : p + 4])[0]
            p += 4
            defs, _ = _hybrid(body[p : p + ln], 0, 1, nvals)
            p += ln
            nn = sum(defs)
            vals = []
            if enc == 0:
                for _ in range(nn):
                    l = struct.unpack("<I", body[p : p + 4])[0]
                    p += 4
                    vals.append(body[p : p + l].decode("utf-8", "replace"))
                    p += l
            else:
                bw = body[p]
                p += 1
                idx, _ = _hybrid(body, p, bw, nn)
                vals = [dictionary[i] for i in idx]
            it = iter(vals)
            yield [next(it) if d else None for d in defs]
        else:
            raise ValueError("page type %d unsupported" % ptype)


def _flatten(pages):
    for page in pages:
        for v in page:
            yield v


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    f = http.RangeFile(URL, block_size=1 << 20, max_blocks=24)
    f.seek(-8, 2)
    flen = struct.unpack("<I", f.read(4))[0]
    f.seek(-(8 + flen + 8), 2)
    footer, _ = read_footer(f.read())
    names = [s.get(4, b"").decode() for s in footer[2]][1:]
    total_rows = footer[3]
    cols = {}
    for rg in footer[4][:1]:  # one row group in this file
        for i, c in enumerate(rg[1]):
            cols[names[i]] = c[3]
    keys = _flatten(column_pages(f, cols[KEY_COLUMN]))
    texts = _flatten(column_pages(f, cols[TEXT_COLUMN]))
    dest = out_dir / "irs_private_letter_rulings.jsonl"
    n = 0
    with open(dest, "w", encoding="utf-8") as fh:
        for key, text in zip(keys, texts):
            fh.write(json.dumps({KEY_COLUMN: key, "text": text}, ensure_ascii=False) + "\n")
            n += 1
            if limit is not None and n >= limit:
                break
    return {
        "files": [str(dest)],
        "records": n,
        "notes": "%d of %d rows (text column %d bytes uncompressed per the parquet footer)" % (n, total_rows, cols[TEXT_COLUMN][6]),
    }

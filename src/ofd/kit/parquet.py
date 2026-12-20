"""A small Parquet reader in pure Python, for sampling remote files without pyarrow.

    from ofd.kit import parquet

    get = parquet.range_reader(url)                 # get(first_byte, last_byte) -> bytes, one Range request each
    md = parquet.read_footer(get, size)              # file metadata (thrift dicts keyed by field id)
    texts = parquet.read_column(get, md, 0, "text")  # one column of row group 0, decoded

It reads what public text and table datasets use: data page v1, PLAIN and dictionary encodings,
UNCOMPRESSED / SNAPPY / GZIP / ZSTD pages (ZSTD needs the ``zstd`` command), flat columns and one
list level. Strings come back as ``bytes`` and nulls as ``None``. A sample needs only the footer and
one column chunk, so a few Range requests replace a download of a multi-gigabyte file.

The first part of the module is pure (bytes in, values out) and unit-tested with hand-built
fixtures: the thrift compact protocol, Snappy, the RLE / bit-packed hybrid, page decoding. The
last part builds the Range getter on ``ofd.http``; nothing runs at import time.

Metadata field ids used here (from parquet.thrift): FileMetaData 2 schema, 3 num_rows, 4 row_groups;
RowGroup 1 columns, 3 num_rows; ColumnChunk 3 meta_data; ColumnMetaData 3 path_in_schema, 4 codec,
5 num_values, 7 total_compressed_size, 9 data_page_offset, 11 dictionary_page_offset.
"""

from __future__ import annotations

import struct
import subprocess
import zlib
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import http

Getter = Callable[[int, int], bytes]

CODEC_UNCOMPRESSED, CODEC_SNAPPY, CODEC_GZIP, CODEC_ZSTD = 0, 1, 2, 6
PAGE_DATA, PAGE_DICTIONARY = 0, 2
ENC_PLAIN, ENC_PLAIN_DICTIONARY, ENC_RLE_DICTIONARY = 0, 2, 8
TYPE_INT32, TYPE_INT64, TYPE_FLOAT, TYPE_DOUBLE, TYPE_BYTE_ARRAY = 1, 2, 4, 5, 6  # physical types as parquet.thrift numbers them

# struct format per physical type for PLAIN values (0 BOOLEAN, 3 INT96 and 7 FIXED_LEN_BYTE_ARRAY are not supported)
_TYPE_FORMAT = {TYPE_INT32: "i", TYPE_INT64: "q", TYPE_FLOAT: "f", TYPE_DOUBLE: "d"}


# ---------------------------------------------------------------------------------------------
# Thrift compact protocol, Snappy, RLE / bit-packed hybrid (pure)
# ---------------------------------------------------------------------------------------------


class ThriftReader:
    """Reader for the thrift compact protocol that Parquet metadata and page headers use.

    ``struct()`` returns a dict keyed by field id; strings are ``bytes``, lists are Python lists.
    """

    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.b = data
        self.p = pos

    def byte(self) -> int:
        v = self.b[self.p]
        self.p += 1
        return v

    def varint(self) -> int:
        """An unsigned LEB128 integer."""
        result = shift = 0
        while True:
            c = self.byte()
            result |= (c & 0x7F) << shift
            shift += 7
            if not c & 0x80:
                return result

    def zigzag(self) -> int:
        n = self.varint()
        return (n >> 1) ^ -(n & 1)

    def value(self, t: int) -> Any:
        if t in (1, 2):  # boolean true / false in a field header
            return t == 1
        if t == 3:
            return self.byte()
        if t in (4, 5, 6):
            return self.zigzag()
        if t == 7:
            v = struct.unpack("<d", self.b[self.p : self.p + 8])[0]
            self.p += 8
            return v
        if t == 8:
            n = self.varint()
            v = self.b[self.p : self.p + n]
            self.p += n
            return v
        if t in (9, 10):  # list, set
            h = self.byte()
            n, et = h >> 4, h & 15
            if n == 15:
                n = self.varint()
            return [self.value(et) if et not in (1, 2) else bool(self.byte()) for _ in range(n)]
        if t == 12:
            return self.struct()
        raise ValueError("unsupported thrift type %d" % t)

    def struct(self) -> Dict[int, Any]:
        d: Dict[int, Any] = {}
        last = 0
        while True:
            h = self.byte()
            if h == 0:
                return d
            delta = h >> 4
            fid = last + delta if delta else self.zigzag()
            last = fid
            d[fid] = self.value(h & 15)


def snappy_decompress(data: bytes) -> bytes:
    """Decompress a raw Snappy block (the format Parquet pages use, not the framing format)."""
    r = ThriftReader(data)
    expected = r.varint()  # same LEB128 as thrift's varint
    out = bytearray()
    p = r.p
    while p < len(data):
        tag = data[p]
        p += 1
        kind = tag & 3
        if kind == 0:  # literal
            n = tag >> 2
            if n >= 60:
                nb = n - 59
                n = int.from_bytes(data[p : p + nb], "little")
                p += nb
            n += 1
            out += data[p : p + n]
            p += n
            continue
        if kind == 1:  # copy, 1-byte offset
            n = 4 + ((tag >> 2) & 7)
            off = ((tag >> 5) << 8) | data[p]
            p += 1
        elif kind == 2:  # copy, 2-byte offset
            n = 1 + (tag >> 2)
            off = int.from_bytes(data[p : p + 2], "little")
            p += 2
        else:  # copy, 4-byte offset
            n = 1 + (tag >> 2)
            off = int.from_bytes(data[p : p + 4], "little")
            p += 4
        start = len(out) - off
        if off >= n:
            out += out[start : start + n]
        else:  # overlapping copy repeats the last `off` bytes
            for i in range(n):
                out.append(out[start + i])
    if len(out) != expected:
        raise ValueError("snappy length mismatch: %d != %d" % (len(out), expected))
    return bytes(out)


def decode_hybrid(data: bytes, pos: int, bit_width: int, count: int) -> Tuple[List[int], int]:
    """Decode ``count`` values of the RLE / bit-packed hybrid encoding starting at ``data[pos]``.

    Returns ``(values, position after the last run read)``. Runs alternate between repeated values
    (header ``n << 1``, then the value in ``ceil(bit_width / 8)`` bytes) and bit-packed groups of 8
    (header ``groups << 1 | 1``, then ``groups * bit_width`` bytes, least significant bit first).
    """
    out: List[int] = []
    value_bytes = (bit_width + 7) // 8
    mask = (1 << bit_width) - 1
    while len(out) < count:
        header = shift = 0
        while True:
            c = data[pos]
            pos += 1
            header |= (c & 0x7F) << shift
            shift += 7
            if not c & 0x80:
                break
        if header & 1:
            groups = header >> 1
            for _ in range(groups):
                if not bit_width:
                    out.extend([0] * 8)
                    continue
                chunk = int.from_bytes(data[pos : pos + bit_width], "little")
                pos += bit_width
                out.extend((chunk >> (i * bit_width)) & mask for i in range(8))
        else:
            v = int.from_bytes(data[pos : pos + value_bytes], "little") if value_bytes else 0
            pos += value_bytes
            out.extend([v] * (header >> 1))
    return out[:count], pos


# ---------------------------------------------------------------------------------------------
# Footer, schema, column chunks (pure given a Range getter)
# ---------------------------------------------------------------------------------------------


def read_footer(get: Getter, size: int, tail_bytes: int = 65536) -> Dict[int, Any]:
    """File metadata of a Parquet file ``size`` bytes long, read from its end through ``get(first, last)``.

    ``tail_bytes`` is how much of the end to read first; a larger footer costs one more read.
    """
    tail = get(size - tail_bytes if size > tail_bytes else 0, size - 1)
    n = struct.unpack("<I", tail[-8:-4])[0]
    if n + 8 > len(tail):
        tail = get(size - n - 8, size - 1)
    return ThriftReader(tail[-8 - n : -8]).struct()


def schema_columns(md: Dict[int, Any]) -> Dict[str, Tuple[int, int, Optional[int]]]:
    """Leaf columns of the schema as ``{dotted path: (max definition level, max repetition level, physical type)}``."""
    schema = md[2]
    index = [1]  # element 0 is the root
    cols: Dict[str, Tuple[int, int, Optional[int]]] = {}

    def walk(path: List[str], dl: int, rl: int, count: int) -> None:
        for _ in range(count):
            e = schema[index[0]]
            index[0] += 1
            name = e[4].decode()
            rep = e.get(3, 0)  # 0 required, 1 optional, 2 repeated
            children = e.get(5, 0)
            d = dl + (1 if rep in (1, 2) else 0)
            r = rl + (1 if rep == 2 else 0)
            if children:
                walk([*path, name], d, r, children)
            else:
                cols[".".join([*path, name])] = (d, r, e.get(1))

    walk([], 0, 0, schema[0][5])
    return cols


def column_path(chunk: Dict[int, Any]) -> str:
    """Dotted path of a column chunk's ColumnMetaData (``path_in_schema``)."""
    return ".".join(x.decode() for x in chunk[3])


def chunk_metadata(md: Dict[int, Any], row_group: int) -> Dict[str, Dict[int, Any]]:
    """ColumnMetaData of every column chunk of a row group, keyed by dotted column path."""
    return {column_path(c[3]): c[3] for c in md[4][row_group][1]}


def _decompress(body: bytes, codec: int) -> bytes:
    if codec == CODEC_UNCOMPRESSED:
        return body
    if codec == CODEC_SNAPPY:
        return snappy_decompress(body)
    if codec == CODEC_GZIP:
        return zlib.decompress(body, 31)
    if codec == CODEC_ZSTD:
        return subprocess.run(["zstd", "-d", "-c"], input=body, capture_output=True, check=True).stdout
    raise ValueError("unsupported codec %d" % codec)


def _plain_values(body: bytes, pos: int, ptype: Optional[int], n: int) -> List[Any]:
    """``n`` PLAIN-encoded values of physical type ``ptype`` from ``body[pos:]``."""
    if ptype == TYPE_BYTE_ARRAY:
        out = []
        for _ in range(n):
            length = struct.unpack_from("<I", body, pos)[0]
            pos += 4
            out.append(body[pos : pos + length])
            pos += length
        return out
    fmt = _TYPE_FORMAT.get(ptype or 0)
    if fmt is None:
        raise ValueError("plain type %s" % ptype)
    return list(struct.unpack_from("<%d%s" % (n, fmt), body, pos))


def decode_column_chunk(
    buf: bytes, meta: Dict[int, Any], max_def: int, max_rep: int, ptype: Optional[int], truncated: bool = False
) -> List[Any]:
    """Decode the pages in ``buf`` (the bytes of one column chunk, from its first page) into a list of row values.

    Flat columns give one value per row (``None`` for nulls); a list column gives one list per row.
    With ``truncated`` the buffer may end inside a page: decoding stops at the last complete page and the rows
    of the pages read are returned.
    """
    codec = meta[4]
    total = meta[5]
    p = 0
    dictionary: Optional[List[Any]] = None
    vals: List[Any] = []
    defs: List[int] = []
    reps: List[int] = []
    while p < len(buf) and (len(defs) if max_def or max_rep else len(vals)) < total:
        try:
            r = ThriftReader(buf, p)
            ph = r.struct()
            p = r.p
        except IndexError:
            if not truncated:
                raise
            break
        if truncated and p + ph[3] > len(buf):
            break
        body = _decompress(buf[p : p + ph[3]], codec)
        p += ph[3]
        if ph[1] == PAGE_DICTIONARY:
            dictionary = _plain_values(body, 0, ptype, ph[7][1])
            continue
        if ph[1] != PAGE_DATA:
            raise ValueError("only data page v1 is supported")
        header = ph[5]
        nv, enc = header[1], header[2]
        q = 0
        if max_rep:
            length = struct.unpack_from("<I", body, q)[0]
            reps += decode_hybrid(body, q + 4, max_rep.bit_length(), nv)[0]
            q += 4 + length
        if max_def:
            length = struct.unpack_from("<I", body, q)[0]
            dv = decode_hybrid(body, q + 4, max_def.bit_length(), nv)[0]
            q += 4 + length
            defs += dv
        else:
            dv = [max_def] * nv
        present = sum(1 for x in dv if x == max_def)
        if enc in (ENC_PLAIN_DICTIONARY, ENC_RLE_DICTIONARY):
            if dictionary is None:
                raise ValueError("dictionary-encoded page without a dictionary page")
            idx = decode_hybrid(body, q + 1, body[q], present)[0]
            vals += [dictionary[i] for i in idx]
        elif enc == ENC_PLAIN:
            vals += _plain_values(body, q, ptype, present)
        else:
            raise ValueError("unsupported encoding %d" % enc)
    if not max_rep:
        if max_def:  # put the nulls back
            it = iter(vals)
            return [next(it) if d == max_def else None for d in defs]
        return vals
    rows: List[Any] = []
    it = iter(vals)
    cur: Optional[List[Any]] = None
    for rl, dl in zip(reps, defs):
        if rl == 0:
            cur = []
            rows.append(cur)
        if dl == max_def and cur is not None:
            cur.append(next(it))
    return rows


def first_values(column: List[Any]) -> List[Any]:
    """One value per row from a decoded column: list columns give their first element (or None when empty)."""
    return [(v[0] if v else None) if isinstance(v, list) else v for v in column]


def read_column(get: Getter, md: Dict[int, Any], row_group: int, name: str, max_bytes: Optional[int] = None) -> List[Any]:
    """Read column ``name`` of one row group through ``get``.

    ``name`` may be a prefix of a nested path (``"tokens"`` finds ``tokens.list.element``). ``max_bytes`` reads only
    the start of the column chunk and returns the rows whose pages are complete in it: a cheap sample of a huge column.
    """
    cols = schema_columns(md)
    full = next(k for k in cols if k == name or k.startswith(name + "."))
    max_def, max_rep, ptype = cols[full]
    meta = chunk_metadata(md, row_group).get(full)
    if meta is None:
        raise KeyError(name)
    start = meta.get(11) or meta[9]
    if meta.get(11) is not None and meta[11] > 0:
        start = min(meta[11], meta[9])
    want = meta[7] if not max_bytes else min(meta[7], max_bytes)
    buf = get(start, start + want - 1)
    return decode_column_chunk(buf, meta, max_def, max_rep, ptype, truncated=want < meta[7])


# ---------------------------------------------------------------------------------------------
# Remote files (network, through ofd.http)
# ---------------------------------------------------------------------------------------------


def range_reader(url: str, identity: bool = False) -> Getter:
    """A ``get(first, last)`` that fetches those bytes of ``url`` with a Range request (``identity``: ask for no compression)."""

    def get(first: int, last: int) -> bytes:
        headers = {"Range": "bytes=%d-%d" % (first, last)}
        if identity:
            headers["Accept-Encoding"] = "identity"
        return http.get(url, headers=headers).content

    return get


def remote_size(url: str) -> int:
    """Size of a remote file from the ``Content-Range`` of a one-byte request (0 when the server does not say)."""
    r = http.get(url, max_bytes=1, accept_gzip=False)
    return int(r.headers.get("content-range", "/0").split("/")[-1])

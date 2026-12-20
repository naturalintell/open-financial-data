"""Fetch nasdaq-itch-historical: Nasdaq TotalView-ITCH 5.0 full-depth order book message archive.

Nasdaq's EMI server publishes whole trading days of every order add / execute / cancel /
delete / replace and trade message on Nasdaq (plus BX and PSX in sub-folders), as gzip
files of length-prefixed binary ITCH 5.0 messages. Files are 3.5-18 GB gzipped each.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: range-read the first ~(N * 1.25) MB of the newest day file,
                decode its first N * 100,000 messages to CSV (decoded/<file>.csv)
  limit=None -> every .gz day file in the directory listing, saved raw and resumable
                (decode later with iter_messages() / decode_to_csv() below)

decode_to_csv() is the same parser used by sample mode, so the full run's raw files can be
turned into text with identical code. ITCH 5.0 spec: https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/NQTVITCHspecification.pdf
"""

import re
import struct
import zlib
from pathlib import Path

from ofd import http

LISTING = "https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/"

# message type -> (struct format of the body after the 11-byte header, field names)
# body formats use: Q=8-byte int, I=4-byte, H=2-byte, s=bytes, B=1-byte; ts handled separately.
MSG = {
    "S": (">c", ["event"]),
    "R": (
        ">8sccIcc2scccccIc",
        [
            "stock",
            "mkt_cat",
            "fin_status",
            "lot",
            "lots_only",
            "issue_class",
            "subtype",
            "authentic",
            "short_thresh",
            "ipo",
            "luld_tier",
            "etp",
            "etp_lev",
            "inverse",
        ],
    ),
    "H": (">8scc4s", ["stock", "state", "rsv", "reason"]),
    "Y": (">8sc", ["stock", "action"]),
    "L": (">4s8sccc", ["mpid", "stock", "primary", "mode", "state"]),
    "V": (">QQQ", ["l1", "l2", "l3"]),
    "W": (">c", ["level"]),
    "K": (">8sIcI", ["stock", "release", "qual", "price"]),
    "J": (">8sIII", ["stock", "ref_price", "upper", "lower"]),
    "h": (">8scc", ["stock", "mkt", "action"]),
    "A": (">Qc4s8sI", ["ref", "side", "shares", "stock", "price"]),
    "F": (">Qc4s8sI4s", ["ref", "side", "shares", "stock", "price", "mpid"]),
    "E": (">Q4sQ", ["ref", "shares", "match"]),
    "C": (">Q4sQcI", ["ref", "shares", "match", "printable", "price"]),
    "X": (">Q4s", ["ref", "shares"]),
    "D": (">Q", ["ref"]),
    "U": (">QQ4sI", ["old_ref", "new_ref", "shares", "price"]),
    "P": (">Qc4s8sIQ", ["ref", "side", "shares", "stock", "price", "match"]),
    "Q": (">Q8sIQc", ["shares", "stock", "price", "match", "cross"]),
    "B": (">Q", ["match"]),
    "I": (">QQc8sIIIcc", ["paired", "imbalance", "dir", "stock", "far", "near", "current", "cross", "var"]),
    "N": (">8sc", ["stock", "flag"]),
}
_COMPILED = {k: struct.Struct(v[0]) for k, v in MSG.items()}
_PRICE_FIELDS = {"price", "far", "near", "current", "ref_price", "upper", "lower"}


def _val(name, v):
    if isinstance(v, bytes):
        if name in ("shares",) and len(v) == 4:
            return str(int.from_bytes(v, "big"))
        return v.decode("ascii", "replace").strip()
    if name in _PRICE_FIELDS and isinstance(v, int):
        return "%d.%04d" % (v // 10000, v % 10000)
    return str(v)


def iter_messages(chunks):
    """Yield (type, locate, tracking, timestamp_ns, [fields]) from an iterable of decompressed byte chunks."""
    buf = b""
    for chunk in chunks:
        buf += chunk
        i, n = 0, len(buf)
        while i + 2 <= n:
            ln = (buf[i] << 8) | buf[i + 1]
            if i + 2 + ln > n:
                break
            body = buf[i + 2 : i + 2 + ln]
            i += 2 + ln
            t = chr(body[0])
            st = _COMPILED.get(t)
            if st is None or ln < 11 + st.size:
                continue  # unknown or short message type: skip rather than fail
            locate, tracking = struct.unpack(">HH", body[1:5])
            ts = int.from_bytes(body[5:11], "big")
            fields = st.unpack(body[11 : 11 + st.size])
            names = MSG[t][1]
            yield t, locate, tracking, ts, [_val(nm, f) for nm, f in zip(names, fields)]
        buf = buf[i:]


def decode_to_csv(gz_chunks, out_path, max_messages=None):
    """Decode a gzip byte-chunk iterable of ITCH messages into CSV lines: type,locate,tracking,ts_ns,fields..."""
    d = zlib.decompressobj(31)

    def raw():
        for c in gz_chunks:
            try:
                yield d.decompress(c)
            except zlib.error:
                return  # truncated range read ends mid-stream

    n = 0
    with open(out_path, "w", encoding="ascii", newline="\n") as fh:
        for t, loc, trk, ts, fields in iter_messages(raw()):
            fh.write("%s,%d,%d,%d,%s\n" % (t, loc, trk, ts, ",".join(fields)))
            n += 1
            if max_messages and n >= max_messages:
                break
    return n


def _listing():
    html = http.get_text(LISTING)
    out = []
    for m in re.finditer(r"(\d{1,2}/\d{1,2}/\d{4})\s+\d{1,2}:\d{2}\s+[AP]M\s+(\d+)\s+<A HREF=\"([^\"]+\.gz)\"", html, re.I):
        out.append((m.group(3).rsplit("/", 1)[-1], int(m.group(2)), m.group(1)))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _listing()
    if not files:
        raise http.FetchError("no .gz files found in the Nasdaq ITCH listing", None, LISTING)
    if limit is not None:
        name = [f for f in files if f[0].startswith("S")][-1][0] if any(f[0].startswith("S") for f in files) else files[-1][0]
        want = int(limit * 1.25 * 1_000_000)
        r = http.get(LISTING + name, max_bytes=want)
        dest = out_dir / "decoded" / (name + ".csv")
        dest.parent.mkdir(parents=True, exist_ok=True)
        n = decode_to_csv([r.content], dest, max_messages=limit * 100_000)
        return {
            "files": [str(dest)],
            "records": n,
            "notes": "first %d messages of %s (%d of %d bytes gz read)"
            % (n, name, len(r.content), dict((a, b) for a, b, c in files)[name]),
        }
    got, total = [], 0
    for name, size, _ in files:
        dest = out_dir / "raw" / name
        if dest.exists() and dest.stat().st_size == size:
            got.append(str(dest))
            continue
        http.download(LISTING + name, dest, timeout=600)
        got.append(str(dest))
        total += size
    return {"files": got[:30], "records": 0, "notes": "%d raw gz files downloaded (decode with decode_to_csv)" % len(got)}

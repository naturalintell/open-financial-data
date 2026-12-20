"""Fetch openstates-bulk-session-csv: Open States (Plural Policy) state legislature data, keyless route.

The per-session CSV/JSON archives on https://open.pluralpolicy.com/data/ need a logged-in account, but the same project
publishes a public, keyless monthly PostgreSQL dump of its whole database (people, organisations, bills, sponsorships,
actions, votes, per-legislator vote records, version/link metadata) on the same page:
  https://data.openstates.org/postgres/monthly/YYYY-MM-public.pgdump   (~11 GB, pg_dump custom format, zlib per table)
  https://data.openstates.org/postgres/schema/YYYY-MM-schema.pgdump    (~0.3 MB, DDL only)
The page says the dump is "only supported in the context of restoring a database for development" and may change.
The current file names are read from the data page at run time (falling back to this and last month).

fetch(out_dir, limit=None)
  limit=N    -> sample: the schema file, then the TOC read from the first 256 KiB of the dump (it lists a byte offset for every
                table) and, for a fixed set of tables (jurisdictions, sessions, organisations, bills, actions, sponsorships,
                abstracts, searchable bill text, vote events, per-legislator votes), the first N MiB of that table fetched by
                HTTP Range and zlib-decoded. Output is preview/<table>.tsv, raw COPY rows cut at a line boundary.
  limit=None -> download the schema and the complete dump, resumable (.part files), raw. Restore it into Postgres
                (pg_restore) or walk the blocks in a later parsing stage; parsing is not done here.
"""

import datetime as dt
import re
import struct
import zlib
from pathlib import Path

from ofd import http

PAGE = "https://open.pluralpolicy.com/data/"
BASE = "https://data.openstates.org/postgres/"
SAMPLE_TABLES = [
    "opencivicdata_jurisdiction",
    "opencivicdata_legislativesession",
    "opencivicdata_organization",
    "opencivicdata_bill",
    "opencivicdata_billaction",
    "opencivicdata_billsponsorship",
    "opencivicdata_billabstract",
    "opencivicdata_searchablebill",
    "opencivicdata_voteevent",
    "opencivicdata_personvote",
]
MAX_PREVIEW = 2 * 1024 * 1024  # decoded bytes kept per table in sample mode


def _urls():
    """(dump_url, schema_url) for the newest month that exists."""
    try:
        t = http.get_text(PAGE)
        d = re.search(r"https://data\.openstates\.org/postgres/monthly/\d{4}-\d{2}-public\.pgdump", t)
        s = re.search(r"https://data\.openstates\.org/postgres/schema/\d{4}-\d{2}-schema\.pgdump", t)
        if d and s and http.content_length(d.group(0)):
            return d.group(0), s.group(0)
    except http.FetchError:
        pass
    today = dt.date.today().replace(day=1)
    for back in (0, 1, 2):
        m = today
        for _ in range(back):
            m = (m - dt.timedelta(days=1)).replace(day=1)
        tag = m.strftime("%Y-%m")
        d = "%smonthly/%s-public.pgdump" % (BASE, tag)
        if http.content_length(d):
            return d, "%sschema/%s-schema.pgdump" % (BASE, tag)
    raise RuntimeError("no Open States pgdump found")


class _Reader:
    """Minimal reader for the pg_dump custom-format header and table of contents (ints are sign byte + 4 bytes LE)."""

    def __init__(self, b):
        self.b, self.p = b, 0

    def int(self):
        s, v = self.b[self.p], struct.unpack("<I", self.b[self.p + 1 : self.p + 5])[0]
        self.p += 5
        return -v if s else v

    def str(self):
        n = self.int()
        if n < 0:
            return None
        v = self.b[self.p : self.p + n]
        self.p += n
        return v.decode("utf-8", "replace")


def _toc(b):
    """{table name: (data offset, dumpId)} from the start of a custom-format dump."""
    if b[:5] != b"PGDMP":
        raise RuntimeError("not a pg_dump custom-format file")
    r = _Reader(b)
    r.p = 5 + 3 + 3  # magic, version, int size, offset size, format
    r.int()
    for _ in range(7):
        r.int()  # compression, then the dump timestamp fields
    r.str()
    r.str()
    r.str()  # database, server version, pg_dump version
    out = {}
    for _ in range(r.int()):
        did = r.int()
        r.int()
        for _ in range(2):
            r.str()
        tag, desc = r.str(), r.str()
        r.int()
        for _ in range(7):
            r.str()
        r.str()
        while r.str() is not None:  # dependencies
            pass
        flag, off = b[r.p], struct.unpack("<Q", b[r.p + 1 : r.p + 9])[0]
        r.p += 9
        if desc == "TABLE DATA" and flag == 2:
            out[tag] = (off, did)
    return out


def _decode_block(raw, max_out):
    """Decode a (possibly truncated) data block: type byte, dumpId, then length-prefixed chunks of one zlib stream."""
    z, out, n, p = zlib.decompressobj(), [], 0, 6
    while p + 5 <= len(raw) and n < max_out:
        ln = struct.unpack("<I", raw[p + 1 : p + 5])[0]
        p += 5
        if ln == 0:
            break
        piece = z.decompress(raw[p : p + ln])
        out.append(piece)
        n += len(piece)
        p += ln
    data = b"".join(out)[:max_out]
    return data[: data.rindex(b"\n") + 1] if b"\n" in data else data


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dump_url, schema_url = _urls()
    schema = out_dir / Path(schema_url).name
    if not schema.exists():
        http.download(schema_url, schema)
    files = [str(schema)]
    if limit is None:
        dump = out_dir / Path(dump_url).name
        if not dump.exists():
            http.download(dump_url, dump, timeout=600)
        files.append(str(dump))
        return {"files": files, "records": 0, "notes": "full pg_dump downloaded raw; restore with pg_restore"}
    toc = _toc(http.get(dump_url, max_bytes=256 * 1024, timeout=120).content)
    rows = 0
    for name in SAMPLE_TABLES:
        off, _ = toc[name]
        raw = http.get(
            dump_url, headers={"Range": "bytes=%d-%d" % (off, off + limit * 1024 * 1024 - 1), "Accept-Encoding": "identity"}, timeout=300
        ).content
        data = _decode_block(raw, MAX_PREVIEW)
        dest = out_dir / "preview" / (name.replace("opencivicdata_", "") + ".tsv")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        files.append(str(dest))
        rows += data.count(b"\n")
    return {
        "files": files,
        "records": rows,
        "notes": "sample: schema + first %d MiB of %d tables, located via the dump TOC" % (limit, len(SAMPLE_TABLES)),
    }

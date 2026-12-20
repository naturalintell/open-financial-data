"""Fetch openparliament-ca: Canadian House of Commons Hansard, bills, votes, MPs and committees (openparliament.ca).

Bulk route (preferred by the site's own API page for large pulls): the monthly Postgres pg_dump of the whole site
database, https://openparliament.ca/media/openparliament.public.sql.bz2 (about 1.5 GB bz2, several GB of SQL text).
It holds Hansard speeches (1994-), bills and bill texts, votes and ballots, politicians, committees.
A JSON API exists too (https://openparliament.ca/api/: /speeches/, /debates/, /bills/, /votes/ ballots) but is
meant for light use; sample mode below also takes one page from it so the API shape is on record.

Output: openparliament.public.sql.bz2 (full run), or in sample mode head-<n>.sql (the first part of the dump,
decompressed from a Range-limited prefix) plus api/speeches-page.json
fetch(out_dir, limit=None)
  limit=N    -> N MB (compressed) of the dump prefix decompressed to text (capped at 16 MB of SQL), plus one API page
  limit=None -> the complete dump, resumable download
"""

import bz2
import json
from pathlib import Path

from ofd import http

DUMP = "https://openparliament.ca/media/openparliament.public.sql.bz2"
API = "https://openparliament.ca/speeches/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        r = http.download(DUMP, out_dir / "openparliament.public.sql.bz2")
        return {"files": [r["path"]], "records": 1, "notes": "full pg_dump, %d bytes" % r["bytes"]}
    nbytes = max(1, int(limit)) * 1024 * 1024
    raw = http.get(DUMP, max_bytes=nbytes).content
    text = bz2.BZ2Decompressor().decompress(raw)[: 16 * 1024 * 1024]
    head = out_dir / ("head-%dmb.sql" % limit)
    head.write_bytes(text)
    (out_dir / "api").mkdir(exist_ok=True)
    page = http.get_json(API, params={"format": "json", "limit": 50})
    ap = out_dir / "api" / "speeches-page.json"
    ap.write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
    return {
        "files": [str(head), str(ap)],
        "records": len(page.get("objects", [])),
        "notes": "dump prefix %d bytes -> %d bytes SQL" % (len(raw), len(text)),
    }

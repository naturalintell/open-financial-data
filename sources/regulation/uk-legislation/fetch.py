"""Fetch uk-legislation: every Act, Statutory Instrument and retained EU instrument from legislation.gov.uk as CLML XML.

legislation.gov.uk publishes a documented, open Atom API (https://www.legislation.gov.uk/developer):
  https://www.legislation.gov.uk/{type}/data.feed?page=N     20 entries per page, newest first, ends with an empty page
  https://www.legislation.gov.uk/{type}/{year}/{number}/data.xml   the item in CLML (latest revised version)

Types are visited most finance-relevant first: ukpga (UK public general Acts), uksi (UK statutory instruments, where FCA/PRA
and Treasury rules are made), asp/ssi (Scotland), anaw/asc/wsi (Wales), nia/nisr (Northern Ireland), local and private Acts,
and retained EU law (eur, eudn, eudr).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest items of ukpga
  limit=None -> every item of every type (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.legislation.gov.uk/"
TYPES = [
    "ukpga",
    "uksi",
    "asp",
    "ssi",
    "anaw",
    "asc",
    "wsi",
    "nia",
    "nisr",
    "nisi",
    "ukla",
    "apgb",
    "aep",
    "aosp",
    "mwa",
    "ukcm",
    "ukmo",
    "ukci",
    "eur",
    "eudn",
    "eudr",
    "eut",
]
ID = re.compile(r"<id>https?://www\.legislation\.gov\.uk/id/([a-z]+)/([^/<]+)/([^/<]+)</id>")


def _items(typ):
    page = 1
    while True:
        body = http.get_text("%s%s/data.feed" % (BASE, typ), params={"page": page})
        found = ID.findall(body)
        if not found:
            return
        for t, year, num in found:
            yield t, year, num
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, nbytes = [], 0, 0
    for typ in TYPES:
        for t, year, num in _items(typ):
            if limit is not None and n >= limit:
                break
            dest = out_dir / t / year / ("%s.xml" % num)
            if not dest.exists():
                try:
                    http.download(BASE + "%s/%s/%s/data.xml" % (t, year, num), dest, timeout=300)
                except http.FetchError as e:
                    if e.status in (404, 410):  # repealed items without a revised document
                        continue
                    raise
            n += 1
            nbytes += dest.stat().st_size
            if len(files) < 20:
                files.append(str(dest))
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d items, %.1f MB of CLML XML" % (n, nbytes / 1e6)}

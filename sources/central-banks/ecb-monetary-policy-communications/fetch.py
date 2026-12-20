"""Fetch ecb-monetary-policy-communications: ECB monetary policy decisions, introductory statements (press conference) and accounts of Governing Council meetings.

Three streams, each indexed per year through ECB's "index_include" fragments (the lists on the HTML pages are
loaded from these):
  /press/govcdec/mopo/<Y>/html/index_include.en.html                              decisions press releases, 1999-
  /press/press_conference/monetary-policy-statement/<Y>/html/index_include.en.html introductory statements, 1998-
  /press/accounts/<Y>/html/index_include.en.html                                   accounts of GC meetings, 2015-
English pages only; each document is saved as raw HTML with index.jsonl.

fetch(out_dir, limit=None)
  limit=N    -> newest N documents
  limit=None -> all years (about 1,000 documents); resumable
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.ecb.europa.eu"
STREAMS = [
    ("decision", "/press/govcdec/mopo/%d/html/index_include.en.html", 1999),
    ("statement", "/press/press_conference/monetary-policy-statement/%d/html/index_include.en.html", 1998),
    ("account", "/press/accounts/%d/html/index_include.en.html", 2015),
]
LINK = re.compile(r'href="(/press/(?:pr|press_conference|accounts|govcdec)/[^"#?]*?\.en\.html)"')
SKIP = re.compile(r"index")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    seen, n, files = set(), 0, []
    year_now = dt.date.today().year
    with open(index, "w", encoding="utf-8") as fh:
        for year in range(year_now, 1997, -1):
            for kind, pattern, first in STREAMS:
                if year < first:
                    continue
                try:
                    frag = http.get_text(BASE + pattern % year)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
                for path in LINK.findall(frag):
                    if path in seen or SKIP.search(path.rsplit("/", 1)[-1]):
                        continue
                    seen.add(path)
                    dest = out_dir / "pages" / path.strip("/").replace("/", "__")
                    if not dest.exists():
                        try:
                            http.download(BASE + path, dest)
                        except http.FetchError as e:
                            if e.status == 404:
                                continue
                            raise
                    name = path.rsplit("/", 1)[-1]
                    kind = "account" if ".mg" in name else "statement" if re.match(r"(ecb\.)?is\d", name) else "decision"
                    fh.write(json.dumps({"url": BASE + path, "kind": kind, "year": year, "file": dest.name}) + "\n")
                    files.append(str(dest))
                    n += 1
                    if limit is not None and n >= limit:
                        return {"files": [str(index)] + files, "records": n, "notes": "sample: newest documents"}
    return {"files": [str(index)] + files, "records": n, "notes": "all decisions, statements and accounts"}

"""Fetch rba-publications: RBA Board minutes, Statements on Monetary Policy and speeches (HTML), English.

  /monetary-policy/rba-board-minutes/<YYYY>/<date>.html   minutes of RBA Board meetings, 2006-
  /publications/smp/<YYYY>/<mon>/ ... .html               Statement on Monetary Policy chapters, 1997-
  /speeches/<YYYY>/*.html                                 speeches by Governor, Deputy and Assistant Governors, 1990-
Pages are saved raw under pages/ with index.jsonl.

fetch(out_dir, limit=None)
  limit=N    -> about N pages, newest first, split evenly between minutes, SMP chapters and speeches
  limit=None -> everything (about 4,000 pages); resumable
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.rba.gov.au"
MIN = re.compile(r'href="(/monetary-policy/rba-board-minutes/[0-9]{4}/[0-9\-]+\.html)"')
SPEECH = re.compile(r'href="(/speeches/[0-9]{4}/[A-Za-z0-9_\-]+\.html)"')
SMP_DIR = re.compile(r'href="(/publications/smp/[0-9]{4}/[a-z]{3}/)"')
SMP_PAGE = re.compile(r'href="(/publications/smp/[0-9]{4}/[a-z]{3}/[A-Za-z0-9_\-]+\.html)"')


def _get(path):
    try:
        return http.get_text(BASE + path)
    except http.FetchError as e:
        if e.status == 404:
            return ""
        raise


def _items():
    for year in range(dt.date.today().year, 1989, -1):
        if year >= 2006:
            for p in dict.fromkeys(MIN.findall(_get("/monetary-policy/rba-board-minutes/%d/" % year))):
                yield "minutes", year, p
        if year >= 1997:
            for d in dict.fromkeys(SMP_DIR.findall(_get("/publications/smp/%d/" % year))):
                for p in dict.fromkeys(SMP_PAGE.findall(_get(d))):
                    yield "smp", year, p
        for p in dict.fromkeys(SPEECH.findall(_get("/speeches/%d/" % year))):
            yield "speech", year, p


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    seen, n, files = set(), 0, []
    per_kind = -(-limit // 3) if limit is not None else None  # sample: spread over minutes, SMP and speeches
    kind_n = {"minutes": 0, "smp": 0, "speech": 0}
    with open(index, "w", encoding="utf-8") as fh:
        for kind, year, path in _items():
            if path in seen:
                continue
            if per_kind is not None and kind_n[kind] >= per_kind:
                if all(v >= per_kind for v in kind_n.values()):
                    break
                continue
            seen.add(path)
            kind_n[kind] += 1
            dest = out_dir / "pages" / path.strip("/").replace("/", "__")
            if not dest.exists():
                try:
                    http.download(BASE + path, dest)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
            fh.write(json.dumps({"url": BASE + path, "kind": kind, "year": year, "file": dest.name}) + "\n")
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                break
    return {"files": [str(index)] + files, "records": n, "notes": "minutes, SMP chapters and speeches"}

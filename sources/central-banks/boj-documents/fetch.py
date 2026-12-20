"""Fetch boj-documents: Bank of Japan monetary policy statements, Minutes of MPM, Summary of Opinions and Outlook Reports (English).

Index pages (all under https://www.boj.or.jp/en/mopo/):
  mpmdeci/mpr_<YYYY>/index.htm          Statements on Monetary Policy, 1998-
  mpmsche_minu/minu_<YYYY>/index.htm    Minutes of Monetary Policy Meetings, 1998-
  mpmsche_minu/opinion_<YYYY>/index.htm Summary of Opinions at MPMs
  outlook/index.htm                     Outlook for Economic Activity and Prices (Outlook Report) archive
Every linked .htm/.pdf below those folders is saved raw with index.jsonl. The time-series side of the BoJ is in
the sibling source boj-time-series-flat-files.

fetch(out_dir, limit=None)
  limit=N    -> about N documents, newest first, spread evenly over statements, minutes, opinions and outlook reports
  limit=None -> everything (about 2,000 files); resumable
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.boj.or.jp"
DOC = re.compile(
    r'href="(/en/mopo/(?:mpmdeci/mpr_[0-9]{4}|mpmsche_minu/(?:minu|opinion)_[0-9]{4}|outlook/[a-z0-9_]+)/[a-z0-9_]+\.(?:htm|pdf)'
    r'|/en/mopo/outlook/[a-z0-9_]+\.(?:htm|pdf))"',
    re.I,
)


def _kind(path):
    for key, kind in (("mpmdeci", "statement"), ("minu_", "minutes"), ("opinion_", "summary-of-opinions"), ("outlook", "outlook-report")):
        if key in path:
            return kind
    return "other"


def _pages():
    yield "/en/mopo/outlook/index.htm"
    for y in range(dt.date.today().year, 1997, -1):
        yield "/en/mopo/mpmdeci/mpr_%d/index.htm" % y
        yield "/en/mopo/mpmsche_minu/minu_%d/index.htm" % y
        yield "/en/mopo/mpmsche_minu/opinion_%d/index.htm" % y


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    seen, n, files = set(), 0, []
    # sample mode spreads the budget over the four document kinds instead of taking only the newest outlook PDFs
    per_kind = max(1, -(-limit // 4)) if limit is not None else None
    kind_n = {}
    with open(index, "w", encoding="utf-8") as fh:
        for page in _pages():
            try:
                html = http.get_text(BASE + page)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            for path in DOC.findall(html):
                if path in seen or path.endswith("index.htm"):
                    continue
                kind = _kind(path)
                if per_kind is not None and kind_n.get(kind, 0) >= per_kind:
                    continue
                seen.add(path)
                kind_n[kind] = kind_n.get(kind, 0) + 1
                dest = out_dir / "files" / path[len("/en/mopo/") :].replace("/", "__")
                if not dest.exists():
                    try:
                        http.download(BASE + path, dest)
                    except http.FetchError as e:
                        if e.status == 404:
                            continue
                        raise
                fh.write(json.dumps({"url": BASE + path, "kind": _kind(path), "listed_on": page, "file": dest.name}) + "\n")
                files.append(str(dest))
                n += 1
                if limit is not None and n >= limit:
                    return {"files": [str(index)] + files, "records": n, "notes": "sample: newest documents"}
            if per_kind is not None and len(kind_n) == 4 and all(v >= per_kind for v in kind_n.values()):
                break
    return {"files": [str(index)] + files, "records": n, "notes": "all statements, minutes, opinions, outlook reports"}

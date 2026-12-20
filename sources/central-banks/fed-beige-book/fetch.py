"""Fetch fed-beige-book: the Federal Reserve Beige Book (Summary of Commentary on Current Economic Conditions), 1996-present.

Index pages: /monetarypolicy/beige-book-default.htm (current year) and /monetarypolicy/beigebook<YYYY>.htm
(archive 1996-2025). Each lists the per-release HTML page and, for most releases, a PDF. Both are saved
(HTML under html/, PDFs under pdf/) with an index.jsonl. Releases from 1970 to 1995 are only on the
Minneapolis Fed site (see source leads).

fetch(out_dir, limit=None)
  limit=N    -> newest N documents
  limit=None -> every release 1996-present (~230 HTML + ~230 PDF); resumable
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
HREF = re.compile(
    r'href="((?:https://www\.federalreserve\.gov)?/(?:fomc/beigebook/[0-9]{4}/[0-9]{8}/[A-Za-z0-9_\-]+\.htm'
    r"|monetarypolicy/beigebook/(?:files/)?[Bb]eige[Bb]ook[0-9_\-]*(?:summary)?\.(?:htm|pdf)"
    r"|monetarypolicy/beigebook[0-9]{6}(?:-summary)?\.htm"
    r'|monetarypolicy/files/[Bb]eige[Bb]ook_[0-9]{8}\.pdf))"'
)


def _pages():
    yield "/monetarypolicy/beige-book-default.htm"
    for y in range(2025, 1995, -1):
        yield "/monetarypolicy/beigebook%d.htm" % y


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("html", "pdf"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    seen, n, files = set(), 0, []
    with open(index, "w", encoding="utf-8") as fh:
        for page in _pages():
            try:
                html = http.get_text(BASE + page)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            for href in HREF.findall(html):
                path = href.replace(BASE, "")
                if path in seen:
                    continue
                seen.add(path)
                name = path.strip("/").replace("/", "__")
                dest = out_dir / ("pdf" if path.endswith(".pdf") else "html") / name
                if not dest.exists():
                    try:
                        http.download(BASE + path, dest)
                    except http.FetchError as e:
                        if e.status == 404:
                            continue
                        raise
                fh.write(json.dumps({"url": BASE + path, "file": str(dest.relative_to(out_dir)), "listed_on": page}) + "\n")
                files.append(str(dest))
                n += 1
                if limit is not None and n >= limit:
                    return {"files": [str(index)] + files, "records": n, "notes": "sample: newest documents"}
    return {"files": [str(index)] + files, "records": n, "notes": "all Beige Book releases 1996-present"}

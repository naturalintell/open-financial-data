"""Fetch fed-feds-working-papers: Federal Reserve Board staff research (FEDS working papers and FEDS Notes), 1996-present.

https://www.federalreserve.gov/econres/feds/all-years.htm links one page per year (/econres/feds/<YYYY>.htm).
Each year page links the abstract page of every paper (/econres/feds/<slug>.htm); the abstract page links the
full-text PDF (/econres/feds/files/<YYYY><NNN>pap.pdf or /econresdata/feds/<YYYY>/files/...). Saved: year pages and
abstract pages (html/), every paper PDF (pdf/), plus index.jsonl.

fetch(out_dir, limit=None)
  limit=N    -> N newest PDFs
  limit=None -> all years (about 4,000 PDFs, a few GB); resumable
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
PDF = re.compile(r'href="(/econres(?:data)?/(?:feds/)?(?:[0-9]{4}/)?(?:feds/)?files/[A-Za-z0-9_\-]+\.pdf)"')
ABSTRACT = re.compile(r'href="(/econres/feds/[a-z0-9\-]{12,}\.htm)"')
SKIP = ("all-years", "index")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("html", "pdf"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    n, files, seen = 0, [], set()
    with open(index, "w", encoding="utf-8") as fh:
        for year in range(dt.date.today().year, 1995, -1):
            page = "/econres/feds/%d.htm" % year
            try:
                html = http.get_text(BASE + page)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            (out_dir / "html" / ("%d.htm" % year)).write_text(html, encoding="utf-8")
            cands = [("pdf", p) for p in PDF.findall(html)] + [("abs", p) for p in ABSTRACT.findall(html) if not any(k in p for k in SKIP)]
            for kind, path in cands:
                if path in seen:
                    continue
                seen.add(path)
                if kind == "abs":
                    adest = out_dir / "html" / path.strip("/").replace("/", "__")
                    if not adest.exists():
                        try:
                            http.download(BASE + path, adest)
                        except http.FetchError as e:
                            if e.status == 404:
                                continue
                            raise
                    pdfs = [x for x in PDF.findall(adest.read_text(encoding="utf-8", errors="replace")) if x not in seen]
                    if not pdfs:
                        continue
                    path = pdfs[0]
                    seen.add(path)
                dest = out_dir / "pdf" / path.strip("/").replace("/", "__")
                if not dest.exists():
                    try:
                        http.download(BASE + path, dest)
                    except http.FetchError as e:
                        if e.status == 404:
                            continue
                        raise
                fh.write(json.dumps({"url": BASE + path, "year": year, "listed_on": page, "file": dest.name}) + "\n")
                files.append(str(dest))
                n += 1
                if limit is not None and n >= limit:
                    return {"files": [str(index)] + files, "records": n, "notes": "sample: newest PDFs"}
    return {"files": [str(index)] + files, "records": n, "notes": "all FEDS PDFs"}

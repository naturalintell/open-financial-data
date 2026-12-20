"""Fetch fed-speeches-testimony: speeches and congressional testimony of Federal Reserve Board officials.

Index sources on federalreserve.gov:
  /json/ne-speeches.json, /json/ne-testimony.json   newest ~10 years (date, title, speaker, venue, link)
  /newsevents/speech/<YYYY>speech.htm, /newsevents/testimony/<YYYY>testimony.htm   per-year archive pages, 1996-2016
Each speech/testimony page is saved as raw HTML under pages/; index.jsonl lists metadata.

fetch(out_dir, limit=None)
  limit=N    -> newest N items
  limit=None -> everything (about 3,000 pages, ~300 MB HTML); resumable
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
LINK = re.compile(
    r'href="(/newsevents/(?:speech|testimony)/[A-Za-z0-9_\-]*[0-9]{8}[a-z0-9]*\.htm'
    r'|/boarddocs/(?:speeches|testimony)/[0-9]{4}/[0-9a-z]+(?:/default)?\.htm)"'
)


def _items():
    """Yield dict(url, kind, meta) newest first."""
    seen = set()
    for kind in ("speeches", "testimony"):
        data = json.loads(http.get("%s/json/ne-%s.json" % (BASE, kind)).content.decode("utf-8-sig"))
        for r in data:
            if r.get("l") and r["l"] not in seen:
                seen.add(r["l"])
                yield {"path": r["l"], "kind": kind, "date": r.get("d"), "title": r.get("t"), "speaker": r.get("s"), "venue": r.get("lo")}
    for year in range(2016, 1995, -1):
        for kind, folder, suffix in (("speeches", "speech", "speech"), ("testimony", "testimony", "testimony")):
            # archive page naming changed over time: 2006-2010 "<Y>speech.htm", 2011+ "<Y>-speeches.htm"
            for page in ("%d%s.htm" % (year, suffix), "%d-%s.htm" % (year, "speeches" if kind == "speeches" else "testimony")):
                try:
                    html = http.get_text("%s/newsevents/%s/%s" % (BASE, folder, page))
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
                for p in LINK.findall(html):
                    if p not in seen:
                        seen.add(p)
                        yield {"path": p, "kind": kind, "year": year}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    n, files = 0, []
    with open(index, "w", encoding="utf-8") as fh:
        for item in _items():
            dest = out_dir / "pages" / item["path"].strip("/").replace("/", "__")
            if not dest.exists():
                try:
                    http.download(BASE + item["path"], dest)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
            item["file"] = dest.name
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                break
    return {"files": [str(index)] + files, "records": n, "notes": "speech and testimony HTML pages + index.jsonl"}

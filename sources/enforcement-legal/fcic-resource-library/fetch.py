"""Fetch fcic-resource-library: the Financial Crisis Inquiry Commission document archive hosted by Stanford Law School.

https://fcic-static.law.stanford.edu/cdn_media/fcic-docs/ is an Apache autoindex of about 2,130 files (2,090 PDFs, spreadsheets,
slide decks): subpoenaed bank and rating agency documents, interview records, Commission memos, testimony, press releases,
regulator letters, data series. File names start with a date (YYYY-MM-DD) and a short title.

fetch(out_dir, limit=None)
  limit=N    -> the first N files of 2 MB or smaller, in index order (whole files, not truncated)
  limit=None -> every file (resumable: existing files are skipped); writes index.json listing name, size and URL
"""

import html
import json
import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://fcic-static.law.stanford.edu/cdn_media/fcic-docs/"
ROW = re.compile(r'<td><a href="([^"?/][^"]*)">[^<]*</a></td><td align="right">\s*([\d.]+[KMG]?|-)\s*</td>')
UNIT = {"K": 1e3, "M": 1e6, "G": 1e9}


def _size(s):
    if s == "-":
        return None
    return int(float(s[:-1] if s[-1] in UNIT else s) * UNIT.get(s[-1], 1))


def _index():
    raw = http.get(BASE).content.decode("latin-1")
    seen, out = set(), []
    for href, size in ROW.findall(raw):
        if href in seen:
            continue
        seen.add(href)
        name = urllib.parse.unquote(href)
        out.append({"name": html.unescape(name), "href": href, "size": _size(size)})
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    idx = _index()
    (out_dir / "index.json").write_text(json.dumps(idx, indent=1), encoding="utf-8")
    todo = [e for e in idx if limit is None or (e["size"] or 0) <= 2_000_000]
    if limit is not None:
        todo = todo[:limit]
    files, nbytes = [str(out_dir / "index.json")], 0
    for e in todo:
        dest = out_dir / "files" / re.sub(r'[\\/:*?"<>|]', "_", e["name"])[:180]
        if not dest.exists():
            http.download(BASE + e["href"], dest)
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": len(todo), "notes": "%d of %d indexed files, %d bytes" % (len(todo), len(idx), nbytes)}

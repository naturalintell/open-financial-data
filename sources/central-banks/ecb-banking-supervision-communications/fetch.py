"""Fetch ecb-banking-supervision-communications: ECB Banking Supervision (SSM) press releases, speeches, interviews, newsletters, blog posts and the supervisory sanctions register.

Site: https://www.bankingsupervision.europa.eu (English pages only, saved as raw HTML with index.jsonl)
  /press/pr/date/<Y>/html/index_include.en.html            press releases, 2014-
  /press/speeches/date/<Y>/html/index_include.en.html      speeches (Supervisory Board Chair, Vice-Chair, members), 2014-
  /press/interviews/date/<Y>/html/index_include.en.html    interviews, 2014-
  /press/publications/newsletter/<Y>/html/index_include.en.html  Supervision Newsletter articles, 2016-
  /press/blog/html/index.en.html                           SSM blog posts, 2020-
  /activities/sanctions/supervisory-sanctions/html/index.en.html  table of sanctions on banks (ECB and national authorities) with decision PDFs

fetch(out_dir, limit=None)
  limit=N    -> about N documents spread over the six streams (newest first) plus the sanctions table
  limit=None -> every year of every stream (about 1,300 pages) and all sanction publication PDFs; resumable
"""

import datetime as dt
import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.bankingsupervision.europa.eu"
STREAMS = [
    ("press-release", "/press/pr/date/%d/html/index_include.en.html", 2014),
    ("speech", "/press/speeches/date/%d/html/index_include.en.html", 2014),
    ("interview", "/press/interviews/date/%d/html/index_include.en.html", 2014),
    ("newsletter", "/press/publications/newsletter/%d/html/index_include.en.html", 2016),
]
LINK = re.compile(r'<dt isoDate="([0-9-]+)">.*?<div class="title"><a href="([^"]+\.en\.html)"[^>]*>(.*?)</a>', re.S)
SANCTIONS = "/activities/sanctions/supervisory-sanctions/html/index.en.html"


def _text(s):
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _save(path, out_dir, sub):
    dest = out_dir / sub / path.strip("/").replace("/", "__")
    if not dest.exists():
        try:
            http.download(BASE + path, dest)
        except http.FetchError as e:
            if e.status in (403, 404):
                return None
            raise
    return dest


def _sanctions(out_dir, fh, limit):
    page = http.get_text(BASE + SANCTIONS)
    (out_dir / "sanctions-table.html").write_text(page, encoding="utf-8")
    rows = re.findall(r"<tr>(.*?)</tr>", page, re.S)
    files, n, last = [], 0, None
    for r in rows:
        cells = re.findall(r"<(?:th|td)([^>]*)>(.*?)</(?:th|td)>", r, re.S)
        if len(cells) < 3 or "Date of decision" in r:
            continue
        # rowspan rows omit the shared leading cells: repeat the previous row's date/entity/authority
        texts = [_text(c[1]) for c in cells]
        if len(cells) < 7 and last:
            texts = last[:3] + texts
        else:
            last = texts[:3]
        links = re.findall(r'href="([^"]+)"', r)
        rec = {"kind": "sanction", "cells": texts, "links": links}
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n += 1
        if limit is None or n <= 3:
            for href in links:
                if href.endswith(".pdf") and href.startswith("/"):
                    d = _save(href, out_dir, "sanction-pdfs")
                    if d:
                        files.append(str(d))
    return n, files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("pages", "sanction-pdfs"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    files, n = [], 0
    per_stream = max(1, -(-limit // 6)) if limit is not None else None
    with open(index, "w", encoding="utf-8") as fh:
        for kind, pattern, first in STREAMS:
            k = 0
            for year in range(dt.date.today().year, first - 1, -1):
                if per_stream is not None and k >= per_stream:
                    break
                try:
                    frag = http.get_text(BASE + pattern % year)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
                for date, path, title in LINK.findall(frag):
                    if per_stream is not None and k >= per_stream:
                        break
                    dest = _save(path, out_dir, "pages")
                    if dest is None:
                        continue
                    fh.write(
                        json.dumps(
                            {"kind": kind, "date": date, "title": _text(title), "url": BASE + path, "file": dest.name}, ensure_ascii=False
                        )
                        + "\n"
                    )
                    files.append(str(dest))
                    k += 1
                    n += 1
        # blog: one index page lists every post
        blog = http.get_text(BASE + "/press/blog/html/index.en.html")
        posts = sorted(set(re.findall(r'href="(/press/blog/[0-9]{4}/html/ssm\.blog[^"#]+\.en\.html)"', blog)), reverse=True)
        for path in posts[:per_stream] if per_stream else posts:
            dest = _save(path, out_dir, "pages")
            if dest:
                fh.write(json.dumps({"kind": "blog", "url": BASE + path, "file": dest.name}) + "\n")
                files.append(str(dest))
                n += 1
        sn, sfiles = _sanctions(out_dir, fh, limit)
        n += sn
        files += sfiles
    return {"files": [str(index)] + files, "records": n, "notes": "press releases, speeches, interviews, newsletters, blog, sanctions rows"}

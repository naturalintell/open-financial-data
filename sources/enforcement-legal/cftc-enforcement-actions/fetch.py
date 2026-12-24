"""Fetch cftc-enforcement-actions: CFTC enforcement actions table with press releases and court/administrative documents.

https://www.cftc.gov/LawRegulation/Enforcement/EnforcementActions/index.htm?page=N  (Drupal table, ~260 pages, 0-based)
Each row = date + title (link to the press release /PressRoom/PressReleases/<n>-<yy>) + a list of linked documents
(complaints, consent orders, judgments) under cftc.gov/media/<id>/download or whistleblower.gov.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest rows, their press release HTML and their linked documents
  limit=None -> every page of the table, every press release and document (resumable: existing files skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.cftc.gov"
LIST = BASE + "/LawRegulation/Enforcement/EnforcementActions/index.htm"


def _text(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def parse_page(page):
    rows = []
    for tr in re.findall(r"<tr>\s*<td headers=\"view-field-date.*?</tr>", page, re.S):
        date = re.search(r'datetime="([^"]+)"', tr)
        link = re.search(r'<td headers="view-title[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', tr, re.S)
        if not (date and link):
            continue
        docs = [
            {"url": (u if u.startswith("http") else BASE + u).strip().replace(" ", "%20"), "label": _text(l)}
            for u, l in re.findall(r'<li><a href="([^"]+)"[^>]*>(.*?)</a></li>', tr, re.S)
        ]
        rows.append(
            {
                "date": date.group(1),
                "title": _text(link.group(2)),
                "press_release": BASE + link.group(1) if link.group(1).startswith("/") else link.group(1),
                "documents": docs,
            }
        )
    return rows


def _save(url, dest, as_text=False):
    if dest.exists():
        return str(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        http.download(url, dest, retries=2)
    except http.FetchError as e:
        if e.status in (403, 404):
            return None
        raise
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, page = [], 0
    while True:
        got = parse_page(http.get_text(LIST, params={"page": page}))
        if not got:
            break
        rows += got
        page += 1
        if limit is not None and len(rows) >= limit:
            break
    rows = rows[:limit] if limit is not None else rows
    meta = out_dir / "actions.jsonl"
    meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files, ndocs = [str(meta)], 0
    for r in rows:
        pr = r["press_release"].rstrip("/").rsplit("/", 1)[-1]
        f = _save(r["press_release"], out_dir / "press_releases" / (pr + ".html"))
        if f:
            files.append(f)
        for d in r["documents"]:
            m = re.search(r"/media/(\d+)/", d["url"])
            name = "%s_%s.pdf" % (pr, m.group(1) if m else re.sub(r"\W+", "_", d["url"][-40:]))
            f = _save(d["url"], out_dir / "documents" / name)
            if f:
                files.append(f)
                ndocs += 1
    return {"files": files, "records": len(rows), "notes": "%d table rows over %d pages, %d documents" % (len(rows), page, ndocs)}

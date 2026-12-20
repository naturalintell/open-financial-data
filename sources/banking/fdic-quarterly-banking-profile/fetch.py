"""Fetch fdic-quarterly-banking-profile: FDIC Quarterly Banking Profile (QBP) editions and Statistics at a Glance.

fdic.gov answers scripted clients with HTTP 403 (bot challenge), so this fetcher reads the Internet Archive's public
captures of the same files (web.archive.org, honest User-Agent, no bypass of fdic.gov's own controls). The Wayback CDX
index lists every archived URL below /analysis/quarterly-banking-profile/qbp/ (one folder per quarter, for example
qbp/2019dec/: qbp.pdf, the community-bank section com-sav.pdf, chart workbooks chart*.xlsx, and an index page; plus
qbp/archive/qbp-<year>-<q>q.pdf for 2001 and earlier) and /analysis/quarterly-banking-profile/statistics-at-a-glance/
(industry summary tables as PDF and Excel). Each one is downloaded in its original form (the `id_` capture URL returns
the original bytes, no Wayback banner). The Graph Book and FDIC Quarterly journal folders are not fetched here.

Layout under out_dir:
  qbp/<period or archive>/<file>                  QBP files as archived
  statistics-at-a-glance/<period>/<file>          summary tables
  cdx.json                                        the CDX listing used
  manifest.jsonl                                  url, capture timestamp, file, bytes, truncated flag (or error)

fetch(out_dir, limit=None)
  limit=N    -> sample: N files spread evenly over the whole listing (all years, PDFs and workbooks)
  limit=None -> every archived QBP and Statistics at a Glance PDF, workbook and index page (about 900 files);
                resumable (existing files are skipped); allow several hours at the archive's pace
The archive does not hold every quarter (it stops in 2024), so recent editions are missing.
"""

import gzip
import json
import re
from pathlib import Path
from urllib.parse import unquote

from ofd import http

ROOT = "/analysis/quarterly-banking-profile/"
PREFIXES = ("qbp", "statistics-at-a-glance")
CDX = (
    "https://web.archive.org/cdx/search/cdx?url=fdic.gov" + ROOT + "%s/*&output=json&fl=timestamp,original,mimetype"
    "&collapse=urlkey&filter=statuscode:200"
)
WB = "https://web.archive.org/web/%sid_/%s"
KEEP = {
    "application/pdf": ".pdf",
    "application/vnd.ms-excel": ".xls",
    "text/html": ".html",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
}


def _listing():
    items, seen = [], set()
    for pre in PREFIXES:
        rows = json.loads(http.get(CDX % pre, timeout=300).text)[1:]
        for ts, url, mime, *_ in rows:
            if "?" in url or "#" in url or mime not in KEEP:
                continue
            path = unquote(url.split("fdic.gov", 1)[1]).split(ROOT, 1)[1].strip("/")
            key = path.lower()
            if key in seen or key in PREFIXES or "leftside" in key:
                continue
            seen.add(key)
            name = re.sub(r"[^A-Za-z0-9._/+-]+", "_", path)
            if not name.lower().endswith(tuple(KEEP.values())):
                name += "/index.html" if mime == "text/html" else KEEP[mime]
            items.append({"ts": ts, "url": url, "mime": mime, "rel": name})
    items.sort(key=lambda r: r["rel"])
    return items


def _captures(url):
    """Every 200 capture timestamp of one URL, newest first (the listing only keeps the first capture of each URL)."""
    q = "https://web.archive.org/cdx/search/cdx?url=%s&output=json&fl=timestamp&filter=statuscode:200" % url.split("://", 1)[1]
    try:
        return [r[0] for r in json.loads(http.get(q, timeout=180).text)[1:]][::-1]
    except (http.FetchError, ValueError):
        return []


def _try(ts, item, dest):
    r = http.get(WB % (ts, item["url"]), timeout=180, retries=2)  # plain GET: Wayback answers Range requests with short or looping replies
    raw = r.content
    if raw[:2] == b"\x1f\x8b":  # some captures come back gzip-compressed without a Content-Encoding header
        raw = gzip.decompress(raw)
    if item["mime"] == "text/html" and (len(raw) < 3000 or b"fdic" not in raw.lower()):
        raise http.FetchError("capture is not an FDIC page", None, item["url"])
    dest.write_bytes(raw)
    bad = item["mime"] == "application/pdf" and b"%%EOF" not in raw[-2048:]  # Wayback sometimes stores a PDF cut off
    return len(raw), bad


def _get(item, dest):
    """Download one capture; a listed capture can replay as a redirect loop or 404, so fall back to the URL's other captures."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        return _try(item["ts"], item, dest) + (item["ts"],)
    except http.FetchError as first:
        err = first
    for ts in [t for t in _captures(item["url"]) if t != item["ts"]][:3]:
        try:
            return _try(ts, item, dest) + (ts,)
        except http.FetchError as e:
            err = e
    raise err


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _listing()
    (out_dir / "cdx.json").write_text(json.dumps(items, indent=0), encoding="utf-8")
    if limit is not None:
        step = max(1, len(items) // int(limit))
        items = items[::step][: int(limit)]
    files, ok, errors = [str(out_dir / "cdx.json")], 0, 0
    with open(out_dir / "manifest.jsonl", "a", encoding="utf-8") as man:
        for it in items:
            dest = out_dir / it["rel"]
            if dest.exists():
                files.append(str(dest))
                ok += 1
                continue
            try:
                n, trunc, used = _get(it, dest)
            except http.FetchError as e:
                errors += 1
                man.write(json.dumps({"url": it["url"], "capture": it["ts"], "error": str(e)[:200]}) + "\n")
                continue
            ok += 1
            files.append(str(dest))
            man.write(json.dumps({"url": it["url"], "capture": used, "file": it["rel"], "bytes": n, "truncated": trunc}) + "\n")
            man.flush()
    return {
        "files": files[:25],
        "records": ok,
        "notes": "via Internet Archive captures; %d files ok, %d errors; %d files listed in the archive"
        % (ok, errors, len(_listing_cache(out_dir))),
    }


def _listing_cache(out_dir):
    return json.loads((Path(out_dir) / "cdx.json").read_text(encoding="utf-8"))

"""Fetch fdic-financial-institution-letters: FDIC Financial Institution Letters (FILs), 1994 to present.

fdic.gov answers scripted clients with HTTP 403 (bot challenge), so this fetcher reads the Internet Archive's public
captures of the same pages (web.archive.org, honest User-Agent, no bypass of fdic.gov's own controls). The Wayback CDX
index lists every archived URL below /news/financial-institution-letters/ (letter pages, attachment PDFs and the yearly
index pages); each one is then downloaded in its original form (the `id_` capture URL returns the original bytes, no
Wayback banner).

Layout written under out_dir:
  years/<year>.html           yearly index page (FIL number, title, date, category for every letter of that year)
  letters/<year>/<name>       letter pages (fil0088.html, fil24001a.pdf, <slug>.html ...) as archived
  letters/_undated/<slug>.html   letters whose URL has no year folder (newer slug-style URLs)
  cdx.json                    the CDX listing used (timestamp, url, mimetype)
  manifest.jsonl              url, capture timestamp, file, bytes, truncated flag (or error), one row per attempt

fetch(out_dir, limit=None)
  limit=N    -> sample: two yearly index pages and N letters (pages or PDFs) spread evenly over all years
  limit=None -> every archived yearly index, letter page and attachment PDF (about 2,200 pages and 1,000 PDFs);
                resumable (existing files are skipped); allow several hours at the archive's pace

The archive is not complete (it holds about 3,200 files against roughly 4,000+ letters ever issued, plus attachments), so
letters that were never captured are missing; the yearly index pages show what the full list was.
"""

import gzip
import json
import re
from pathlib import Path
from urllib.parse import unquote

from ofd import http

PREFIX = "fdic.gov/news/financial-institution-letters/"
CDX = (
    "https://web.archive.org/cdx/search/cdx?url=" + PREFIX + "*&output=json&fl=timestamp,original,mimetype"
    "&collapse=urlkey&filter=statuscode:200"
)
WB = "https://web.archive.org/web/%sid_/%s"
KEEP = {"text/html": ".html", "application/pdf": ".pdf", "application/msword": ".doc"}


def _listing():
    """CDX rows -> (years, letters): lists of dicts {ts, url, mime, rel}. Query-string, junk and non-document captures dropped."""
    rows = json.loads(http.get(CDX, timeout=300).text)[1:]
    years, letters, seen = {}, {}, set()
    for ts, url, mime, *_ in rows:
        if "?" in url or "#" in url or mime not in KEEP:
            continue
        path = unquote(url.split("fdic.gov", 1)[1]).split("/news/financial-institution-letters", 1)[1].strip("/")
        key = path.lower()
        if key in seen:
            continue
        if re.fullmatch(r"\d{4}", path):  # yearly index
            seen.add(key)
            years[path] = {"ts": ts, "url": url, "mime": mime, "rel": "years/%s.html" % path}
            continue
        if not path or re.fullmatch(r"(\d{4}/)?(index|inactive)\.html?", path) or "leftside" in path:
            continue
        seen.add(key)
        m = re.match(r"(\d{4})/(.+)", path)
        year, name = (m.group(1), m.group(2)) if m else ("_undated", path)
        name = re.sub(r"[^A-Za-z0-9._+-]+", "_", name.replace("/", "__"))
        if not name.lower().endswith((".html", ".htm", ".pdf", ".doc")):
            name += KEEP[mime]
        letters[key] = {"ts": ts, "url": url, "mime": mime, "rel": "letters/%s/%s" % (year, name), "year": year}
    order = sorted(letters.values(), key=lambda r: (r["year"] != "_undated", r["year"], r["rel"]), reverse=True)
    return years, order


def _captures(url):
    """Every 200 capture timestamp of one URL, newest first (the listing only keeps the first capture of each URL)."""
    q = "https://web.archive.org/cdx/search/cdx?url=%s&output=json&fl=timestamp&filter=statuscode:200" % url.split("://", 1)[1]
    try:
        return [r[0] for r in json.loads(http.get(q, timeout=180).text)[1:]][::-1]
    except (http.FetchError, ValueError):
        return []


def _try(ts, item, dest):
    r = http.get(
        WB % (ts, item["url"]), timeout=120, retries=2
    )  # plain GET: Wayback answers Range requests with 96-byte or looping redirect replies
    raw = r.content
    if raw[:2] == b"\x1f\x8b":  # some captures come back gzip-compressed without a Content-Encoding header
        raw = gzip.decompress(raw)
    if item["mime"] == "text/html" and (len(raw) < 3000 or b"fdic" not in raw.lower()):
        raise http.FetchError("capture is not an FDIC page", None, item["url"])
    dest.write_bytes(raw)
    bad = item["mime"] == "application/pdf" and not r.truncated and b"%%EOF" not in raw[-2048:]
    return len(raw), bad


def _get(item, dest):
    """Download one capture; some listed captures replay as redirect loops or 404, so fall back to the URL's other captures.
    Returns (bytes, truncated, timestamp used)."""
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
    years, letters = _listing()
    (out_dir / "cdx.json").write_text(json.dumps({"years": years, "letters": letters}, indent=0), encoding="utf-8")
    if limit is None:
        todo = [years[y] for y in sorted(years, reverse=True)] + letters
    else:
        step = max(1, len(letters) // int(limit))  # spread the sample over 1995-present rather than only the newest year
        ys = sorted(years, reverse=True)
        todo = [years[y] for y in (ys[len(ys) // 4], ys[len(ys) // 2])] + letters[::step][: int(limit)]
    files, ok, errors = [str(out_dir / "cdx.json")], 0, 0
    with open(out_dir / "manifest.jsonl", "a", encoding="utf-8") as man:
        for it in todo:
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
        "notes": "via Internet Archive captures; %d files ok, %d errors; %d yearly indexes and %d letter files listed in the archive"
        % (ok, errors, len(years), len(letters)),
    }

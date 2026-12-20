"""Fetch china-nbs-data: National Bureau of Statistics of China, China Statistical Yearbook tables as Excel files (keyless).

The NBS data portal (data.stats.gov.cn easyquery.htm) answers HTTP 403 (UrlACL) to automated clients, but the yearbook
section of the main site (https://www.stats.gov.cn/sj/ndsj/) is open. Each yearbook edition has frame pages
  /sj/ndsj/{year}/left.htm    Chinese table of contents (GB18030, one link per table)
  /sj/ndsj/{year}/left_.htm   English table of contents
and each table is published as an image, and for some editions also as a binary .xls file next to it (same base name).
Excel files exist for the 2021 edition and for editions up to 2014 (probed per edition below); the 2015-2020 and 2022-2025
editions publish images only and are skipped (nothing in them is fetchable as text without OCR).

Saved files:
  structure/years.json               editions found on the index page and whether Excel files were found
  data/{year}/{lang}/{table}.xls     raw Excel file as served (lang = zh or en); parse later with an xls reader
  data/_failed.txt                   tables that errored

fetch(out_dir, limit=None)
  limit=N    -> sample: N tables per language from the newest edition that publishes Excel files
  limit=None -> every table of every edition that publishes Excel files, both languages; resumable (existing files skipped)
"""

import json
import re
import socket
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

BASE = "https://www.stats.gov.cn/sj/ndsj/"
LANGS = {"zh": "left.htm", "en": "left_.htm"}
SKIP = re.compile(r"(^|/)(sm|ge|shu|note|board|notepyright|left|top|bottom|index|aa)[^/]*$", re.I)


def years():
    html = http.get_text(BASE, timeout=120)
    ys = sorted({int(y) for y in re.findall(r"/sj/ndsj/(\d{4})/indexch\.htm", html)}, reverse=True)
    if not ys:
        raise RuntimeError("no yearbook editions found on the index page (site changed?)")
    return ys


def tables(year, lang):
    """Relative paths (to the edition folder) of the table pages listed in the edition's contents frame."""
    raw = http.get(BASE + "%d/%s" % (year, LANGS[lang]), timeout=120).content
    text = raw.decode("gb18030", errors="replace")
    out = []
    for href in re.findall(r"href=['\"]([^'\"]+)['\"]", text):
        href = href.strip()
        if not re.search(r"\.(jpg|htm|html)$", href, re.I) or SKIP.search(href):
            continue
        if href not in out:
            out.append(href)
    return out


def xls_candidates(href):
    base = href.rsplit(".", 1)[0]
    c = [base + ".xls"]
    if base[-1:].isalpha():
        c.append(base[:-1] + base[-1].upper() + ".xls")  # e.g. Z0101e.htm is published as Z0101E.xls
        c.append(base[:-1] + base[-1].lower() + ".xls")
    return list(dict.fromkeys(c))


def get_xls(year, href, dest):
    last = None
    for rel in xls_candidates(href):
        try:
            r = http.get(BASE + "%d/%s" % (year, rel), timeout=120)
        except http.FetchError as e:
            last = e
            if e.status == 404:
                continue
            raise
        if r.content[:4] not in (b"\xd0\xcf\x11\xe0", b"PK\x03\x04"):  # OLE2 (.xls) or zip (.xlsx) signature
            last = http.FetchError("not an Excel file: %s" % rel)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(r.content)
        return len(r.content)
    raise last or http.FetchError("no Excel file")


def has_excel(year):
    """True when the edition publishes .xls files (probe the first table pages)."""
    for href in tables(year, "en")[:3]:
        for rel in xls_candidates(href):
            try:
                r = http.get(BASE + "%d/%s" % (year, rel), timeout=120)
            except http.FetchError:
                continue
            if r.content[:4] in (b"\xd0\xcf\x11\xe0", b"PK\x03\x04"):
                return True
    return False


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "structure").mkdir(parents=True, exist_ok=True)
    ys = years()
    status, files, failed, nbytes = {}, [], [], 0
    for y in ys:
        if y < 2005:
            continue  # 2004 and earlier use other layouts (pdf or old mulu pages)
        if limit is not None and any(status.values()):
            break
        try:
            status[y] = has_excel(y)
        except http.FetchError:
            status[y] = False  # edition without the expected contents pages
        if not status[y]:
            continue
        for lang in LANGS:
            try:
                tl = tables(y, lang)
            except http.FetchError as e:
                failed.append("%d/%s\tcontents page: %s" % (y, lang, str(e)[:100]))
                continue
            if limit is not None:
                tl = tl[:limit]
            for href in tl:
                dest = out_dir / "data" / str(y) / lang / (Path(href).stem.upper() + ".xls")
                if dest.exists() and limit is None:
                    files.append(str(dest))
                    continue
                try:
                    nbytes += get_xls(y, href, dest)
                except http.FetchError as e:
                    failed.append("%d/%s/%s\t%s" % (y, lang, href, str(e)[:120]))
                    continue
                files.append(str(dest))
    (out_dir / "structure" / "years.json").write_text(json.dumps({"editions": ys, "excel_available": status}, indent=1), encoding="utf-8")
    files.append(str(out_dir / "structure" / "years.json"))
    if not any(status.values()):
        raise RuntimeError("no edition with Excel files found (site changed?)")
    if failed:
        (out_dir / "data").mkdir(exist_ok=True)
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    n = len([f for f in files if f.endswith(".xls")])
    return {
        "files": files,
        "records": n,
        "notes": "%d Excel tables (%d bytes), %d failures; editions with Excel: %s"
        % (n, nbytes, len(failed), [y for y, ok in status.items() if ok]),
    }

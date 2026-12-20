"""Fetch eu-ted-notice-prose: the free-text descriptions inside EU TED procurement notices.

Constructed source (method "extract"). TED daily packages (tar.gz of one XML per notice; TED-XML
2011-2023, eForms UBL since 2023) are downloaded; every leaf element with >= 8 words and
>= 50 characters is kept (contract object, short description, award criteria, conditions of
participation, award justifications, eForms Description/Note). Output: JSON lines per package,
one record per notice: {"notice": file name, "fields": [{"tag", "text"}]}.

  limit=N    -> sample mode: N notices, taken from three packages (2015, 2020, newest year), each
                downloaded whole (about 8-16 MB); same parser as the full run.
  limit=None -> every daily package 2011-today, newest first, resumable (finished jsonl skipped).
"""

import datetime as dt
import io
import json
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ofd import http

URL = "https://ted.europa.eu/packages/daily/%04d%05d"
START_YEAR = 2011
MIN_WORDS, MIN_CHARS = 8, 50
SKIP_TAGS = {"FORM_LG_LIST", "ORIGINAL_CPV", "ADDRESS", "StreetName"}  # language lists, CPV labels, addresses


def extract(xml_bytes):
    fields, seen = [], set()
    try:
        for _, el in ET.iterparse(io.BytesIO(xml_bytes)):
            t = (el.text or "").strip()
            tag = el.tag.split("}")[-1]
            if tag in SKIP_TAGS or t in seen:
                continue
            if len(t) >= MIN_CHARS and len(t.split()) >= MIN_WORDS:
                seen.add(t)
                fields.append({"tag": el.tag.split("}")[-1], "text": " ".join(t.split())})
    except ET.ParseError:
        pass
    return fields


def _package(year, n, dest, max_notices=None):
    """Parse one daily package into dest (jsonl). Returns (notices_with_prose, chars)."""
    data = http.get(URL % (year, n), max_bytes=80_000_000).content
    count = chars = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf, dest.open("w", encoding="utf-8") as f:
        for m in tf:
            if not m.isfile() or not m.name.endswith(".xml"):
                continue
            fields = extract(tf.extractfile(m).read())
            if fields:
                f.write(json.dumps({"notice": m.name.rsplit("/", 1)[-1], "fields": fields}, ensure_ascii=False) + "\n")
                count += 1
                chars += sum(len(x["text"]) for x in fields)
            if max_notices and count >= max_notices:
                break
    return count, chars


def _exists(year, n):
    try:
        http.head(URL % (year, n))
        return True
    except http.FetchError as e:
        if e.status in (404, 400):
            return False
        raise


def _last_issue(year):
    if not _exists(year, 1):
        return 0
    lo, hi = 1, 400
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _exists(year, mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, notices, chars = [], 0, 0
    if limit is not None:
        now = dt.date.today().year
        per = max(1, limit // 3)
        for year in (2015, 2020, now):
            n = 100 if year < now else max(1, min(100, _last_issue(year)))
            dest = out_dir / ("prose_%04d%05d.sample.jsonl" % (year, n))
            c, ch = _package(year, n, dest, max_notices=per)
            files.append(str(dest))
            notices += c
            chars += ch
        return {"files": files, "records": notices, "notes": "%d notices with prose, %d prose chars from 3 packages" % (notices, chars)}
    for year in range(dt.date.today().year, START_YEAR - 1, -1):
        for n in range(_last_issue(year), 0, -1):
            dest = out_dir / str(year) / ("%04d%05d.jsonl" % (year, n))
            files.append(str(dest))
            if dest.exists():
                continue
            dest.parent.mkdir(exist_ok=True)
            part = dest.with_suffix(".part")
            c, ch = _package(year, n, part)
            part.rename(dest)
            notices += c
            chars += ch
    return {"files": files[:50], "records": notices, "notes": "%d packages" % len(files)}

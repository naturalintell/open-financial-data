"""Fetch ocds-registry-tender-prose: free-text of national procurement records in the OCP Data Registry.

Constructed source (method "extract"). The Open Contracting Partnership registry republishes about
135 national and local procurement datasets in OCDS (one contracting process per JSON line,
full.jsonl.gz per publication). This fetcher keeps only prose string leaves (>= 8 words and
>= 50 characters after stripping HTML tags; URLs, ids, ocids, contact data and "key: value;" metadata dumps are dropped): tender title and description, item and lot descriptions, award
criteria, rationale of the procurement method, clarification questions and answers, award and
contract descriptions. OpenTender and Diavgis re-processings of TED and the UK publisher are skipped
here (they repeat eu-ted-notice-prose and uk-contracts-finder-find-a-tender), as are publications
whose own licence is CC BY-NC-SA (non-commercial).

Output: <publication-id>.jsonl, one record per process: {"ocid", "publication", "fields": [{"path", "text"}]}

  limit=N    -> sample mode: first 2 MB of compressed data from N publications spread over the size range
                (never the OpenTender ones), cut at a line boundary, same parser as the full run.
  limit=None -> every native publication: download full.jsonl.gz, parse, write jsonl, delete the gz
                (resumable: finished jsonl skipped).
"""

import gzip
import html
import json
import re
import urllib.request
import zlib
from pathlib import Path

from ofd import http

BASE = "https://data.open-contracting.org"
SEARCH = BASE + "/en/search/"
# OpenTender and Diavgis (Greece) re-process TED notices, the UK publisher is a separate source
SKIP_TITLE = ("OpenTender", "Tenders Electronic Daily", "United Kingdom", "Diavgis")
UNITS = {"KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12, "B": 1}


def _size(s):
    txt = (s or "").replace(chr(92) + "u00a0", " ").replace(chr(160), " ").replace("<", "").strip()
    m = re.match(r"([\d.,]+)\s*([KMGT]?B)", txt)
    return int(float(m.group(1).replace(",", "")) * UNITS[m.group(2)]) if m else None


def publications():
    ids = sorted({int(i) for i in re.findall(r"/en/publication/(\d+)", http.get_text(SEARCH))})
    out = []
    for pid in ids:
        html = http.get_text("%s/en/publication/%d" % (BASE, pid))
        title = re.search(r"<title>(.*?) \|", html)
        m = re.search(r'"contentSize":\s*"([^"]*)",\s*"contentUrl":\s*"[^"]*download\?name=full\.jsonl\.gz"', html)
        t = title.group(1) if title else ""
        lic = re.search(r'"license":\s*"([^"]*)"', html)
        lic = lic.group(1) if lic else ""
        if "/by-nc" in lic:
            continue  # non-commercial publisher licence (CC BY-NC-SA): not collected
        if m and not any(s in t for s in SKIP_TITLE):
            out.append(
                {
                    "id": pid,
                    "title": t,
                    "license": lic,
                    "bytes": _size(m.group(1)),
                    "url": "%s/en/publication/%d/download?name=full.jsonl.gz" % (BASE, pid),
                }
            )
    return out


# keys that hold identifiers, names of parties or contact data rather than prose (ocid and id embed
# the official's or supplier's name in some publications)
SKIP_KEYS = {
    "id",
    "ocid",
    "legalName",
    "uri",
    "url",
    "email",
    "telephone",
    "faxNumber",
    "streetAddress",
    "contactPoint",
    "scheme",
    "cpv",
    "classification",
}
TAG = re.compile(r"<[^>]+>")


def _prose(text):
    """Visible text of a string leaf, or None when it is markup-only, a key: value dump or too short."""
    if "<" in text and ">" in text:
        text = html.unescape(TAG.sub(" ", text))
    text = " ".join(text.split())
    if len(text) < 50 or len(text.split()) < 8 or text.startswith("http"):
        return None
    if sum(1 for seg in text.split(";") if re.match(r"\s*[^:;]{2,45}: ", seg)) >= 3:
        return None  # "codeA: 1; nameA: x; ..." metadata dumps, not sentences
    return text


def _walk(o, key, out):
    if isinstance(o, dict):
        for k, v in o.items():
            if k not in SKIP_KEYS:
                _walk(v, k, out)
    elif isinstance(o, list):
        for v in o:
            _walk(v, key, out)
    elif isinstance(o, str) and len(o) >= 50:
        t = _prose(o)
        if t:
            out.append((key, t))


def record(line, pub):
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    found, seen, fields = [], set(), []
    _walk(obj, "", found)
    for path, text in found:
        if text not in seen:
            seen.add(text)
            fields.append({"path": path, "text": text})
    if not fields:
        return None
    ocid = obj.get("ocid") or (obj.get("records") or [{}])[0].get("ocid") if isinstance(obj, dict) else None
    return {"ocid": ocid, "publication": pub, "fields": fields}


def _write(lines, pub, dest):
    n = 0
    with Path(dest).open("w", encoding="utf-8") as f:
        for line in lines:
            r = record(line, pub)
            if r:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
    return n


def _head(url, want):
    http.throttle(url)
    req = urllib.request.Request(url, headers={"User-Agent": http.USER_AGENT, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read(want)
    out = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
    return out[: out.rfind(b"\n")].split(b"\n")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pubs = sorted(publications(), key=lambda p: p["bytes"] or 0)
    files, rows = [], 0
    if limit is not None:
        mid = [p for p in pubs if 5e6 < (p["bytes"] or 0) < 3e9]
        step = max(1, len(mid) // limit)
        for p in mid[::step][:limit]:
            dest = out_dir / ("publication-%d.sample.jsonl" % p["id"])
            try:
                rows += _write(_head(p["url"], 2 * 1024 * 1024), p["id"], dest)
            except Exception as e:  # a publication whose CDN refuses ranged reads: skip it in the sample
                print("skip", p["id"], e)
                continue
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%d native publications of %d" % (len(files), len(pubs))}
    for p in pubs:
        dest = out_dir / ("publication-%d.jsonl" % p["id"])
        files.append(str(dest))
        if dest.exists():
            continue
        gz = out_dir / ("publication-%d.jsonl.gz" % p["id"])
        http.download(p["url"], gz, resume=True)
        with gzip.open(gz, "rt", encoding="utf-8", errors="replace") as f:
            rows += _write(f, p["id"], dest.with_suffix(".part"))
        dest.with_suffix(".part").rename(dest)
        gz.unlink()
    return {"files": files[:50], "records": rows, "notes": "%d publications" % len(pubs)}

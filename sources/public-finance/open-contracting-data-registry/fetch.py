"""Fetch open-contracting-data-registry: OCP Data Registry, national and local procurement in OCDS.

The Open Contracting Partnership's registry (https://data.open-contracting.org) republishes about
135 procurement datasets (Colombia, Mexico, Paraguay, Moldova, Ukraine, Canada, Argentina, Nigeria,
Spain, Uganda, Kenya, ...) in the Open Contracting Data Standard. Every publication page has
schema.org JSON-LD that gives the title, spatial coverage and, for each download, size and URL.
The all-time file is  /en/publication/<id>/download?name=full.jsonl.gz  (one contracting process per
JSON line, gzip; 302 to a CDN). Yearly splits and CSV/XLSX variants are not fetched here.

  limit=N    -> sample mode: the first 2 MB of compressed data of the N smallest publications' full.jsonl.gz,
                inflated with zlib and cut at a line boundary
  limit=None -> every publication's full.jsonl.gz (resumable: existing files skipped) plus catalogue.jsonl
"""

import json
import re
import urllib.request
import zlib
from pathlib import Path

from ofd import http

BASE = "https://data.open-contracting.org"
SEARCH = BASE + "/en/search/"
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
        out.append(
            {
                "id": pid,
                "title": title.group(1) if title else None,
                "full_jsonl_gz_bytes": _size(m.group(1)) if m else None,
                "url": "%s/en/publication/%d/download?name=full.jsonl.gz" % (BASE, pid),
                "page": "%s/en/publication/%d" % (BASE, pid),
            }
        )
    return out


def _sample(url, dest, want):
    http.throttle(url)
    req = urllib.request.Request(url, headers={"User-Agent": http.USER_AGENT, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read(want)
    out = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
    out = out[: out.rfind(b"\n") + 1]
    Path(dest).write_bytes(out)
    return out.count(b"\n")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pubs = publications()
    (out_dir / "catalogue.jsonl").write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pubs), encoding="utf-8")
    files, rows = [str(out_dir / "catalogue.jsonl")], 0
    have = [p for p in pubs if p["full_jsonl_gz_bytes"]]
    if limit is not None:
        for p in sorted(have, key=lambda p: p["full_jsonl_gz_bytes"])[:limit]:
            dest = out_dir / ("publication-%d.sample.jsonl" % p["id"])
            rows += _sample(p["url"], dest, 2 * 1024 * 1024)
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%d publications catalogued, %d sampled" % (len(pubs), limit)}
    for p in have:
        dest = out_dir / ("publication-%d.jsonl.gz" % p["id"])
        if not dest.exists():
            http.download(p["url"], dest, resume=True)
        files.append(str(dest))
    return {"files": files[:50], "records": 0, "notes": "%d publications downloaded in full (records are inside the gz files)" % len(have)}

"""Fetch czech-ares-register: ARES (Administrativni registr ekonomickych subjektu), the Czech
Ministry of Finance aggregator over the business register, trade licences, tax (VAT), statistics
register (RES) and others. One record per ICO (8-digit company number): name, legal form, seat,
NACE, registrations present in each source register, VAT number.

REST API (keyless): POST /ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/vyhledat accepts a
list of ICOs, so we sweep ICO space in batches. ICOs carry a mod-11 check digit, so only 1/11 of
the 8-digit numbers are candidates (about 9.1 million of 100 million).

fetch(out_dir, limit=None)
  limit=N    -> sweep the first N*? candidate ICOs from 00000001 upwards until ~N entities found
  limit=None -> whole ICO space in blocks of 1,000,000, one JSONL per block (resumable)
"""

import json
import urllib.request
from pathlib import Path

from ofd import http

URL = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/vyhledat"
BATCH = 100


def valid_ico(n):
    s = "%08d" % n
    t = sum(int(s[i]) * (8 - i) for i in range(7))
    r = t % 11
    c = 1 if r == 0 else 0 if r == 1 else 11 - r
    return c == int(s[7])


def _post(icos):
    body = json.dumps({"start": 0, "pocet": len(icos), "ico": icos}).encode()
    req = urllib.request.Request(
        URL,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": http.user_agent(URL)},
    )
    http.throttle(URL)  # shared per-host politeness
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8")).get("ekonomickeSubjekty", [])
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):  # NENALEZENO: nothing in this batch
            return []
        raise http.FetchError("HTTP %d from ARES" % e.code, e.code, URL)


def _sweep(lo, hi, fh, limit=None):
    found, batch = 0, []
    for n in range(lo, hi):
        if valid_ico(n):
            batch.append("%08d" % n)
        if len(batch) == BATCH or (n == hi - 1 and batch):
            for row in _post(batch):
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                found += 1
            batch = []
            if limit and found >= limit:
                break
    return found


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        out = out_dir / "ares_sample.jsonl"
        with open(out, "w", encoding="utf-8") as fh:
            n = _sweep(1, 100_000_000, fh, limit)
        return {"files": [str(out)], "records": n, "notes": "first entities by ICO"}
    files, total = [], 0
    for block in range(100):
        out = out_dir / ("ares_%02d.jsonl" % block)
        if not out.exists():
            tmp = out.with_suffix(".part")
            with open(tmp, "w", encoding="utf-8") as fh:
                total += _sweep(max(block * 1_000_000, 1), (block + 1) * 1_000_000, fh)
            tmp.rename(out)
        files.append(str(out))
    return {"files": files, "records": total, "notes": "100 blocks of 1M ICO candidates"}

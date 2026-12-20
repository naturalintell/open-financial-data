"""Fetch poland-krs-api: Poland's National Court Register (KRS) via the Ministry of Justice open API.

https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/{KRS 10 digits}?rejestr=P|S&format=json returns the current
extract of one entity (no key, no registration): register P (entrepreneurs: companies, partnerships) or
S (associations, foundations, public bodies). The JSON has six sections (dzial1-6): entity identity (REGON, NIP,
legal form), registered office, articles, shareholders / sole shareholder, share capital, management board
(reprezentacja), supervisory board, procurators, and last entry data. KRS numbers run 1 to about 1.3M with gaps.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: scan KRS numbers upward from 19000 until N extracts were found (P first, then S)
  limit=None -> every KRS number 1..MAX_KRS in shards of 5,000 numbers (krs-NNNNNNN.jsonl), resumable per shard;
                numbers with no entity are skipped. About 1.3M numbers x up to 2 registers: many hours.
"""

import json
from pathlib import Path

from ofd import http

API = "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/%010d"
MAX_KRS = 1300000
SHARD = 5000
SAMPLE_START = 19000


def _get(n):
    for reg in ("P", "S"):
        try:
            r = http.get(API % n, params={"rejestr": reg, "format": "json"}, retries=2)
        except http.FetchError as e:
            if e.status in (404, 400):
                continue
            raise
        if r.content:
            return r.json()
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest = out_dir / "krs-sample.jsonl"
        found = n = 0
        n = SAMPLE_START
        with open(dest, "w", encoding="utf-8") as fh:
            while found < limit and n < SAMPLE_START + limit * 4 + 50:
                doc = _get(n)
                if doc:
                    fh.write(json.dumps(doc, ensure_ascii=False) + "\n")
                    found += 1
                n += 1
        return {"files": [str(dest)], "records": found, "notes": "KRS numbers %d-%d scanned" % (SAMPLE_START, n - 1)}
    files, found = [], 0
    for start in range(1, MAX_KRS, SHARD):
        dest = out_dir / ("krs-%07d.jsonl" % start)
        if not dest.exists():
            tmp = dest.with_suffix(".part")
            with open(tmp, "w", encoding="utf-8") as fh:
                for n in range(start, min(start + SHARD, MAX_KRS)):
                    doc = _get(n)
                    if doc:
                        fh.write(json.dumps(doc, ensure_ascii=False) + "\n")
            tmp.replace(dest)
        files.append(str(dest))
    return {"files": files[:20], "records": None, "notes": "%d shards" % len(files)}

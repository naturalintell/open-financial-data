"""Fetch poland-saos-court-judgments: SAOS (System Analizy Orzeczen Sadowych) full-text Polish court judgments.

Official dump API (no key): https://www.saos.org.pl/api/dump/judgments?pageSize=100&pageNumber=N
Each item carries courtType (COMMON, SUPREME, CONSTITUTIONAL_TRIBUNAL, NATIONAL_APPEAL_CHAMBER), judges, division id,
legal bases, referenced regulations and textContent (HTML). Court and division reference lists come from
/api/dump/commonCourts (nested divisions).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N judgments (pages of 100 from the start of the dump)
  limit=None -> the whole dump (about 550,000 judgments, about 5,500 pages), one JSON file per page, resumable
"""

import socket
from pathlib import Path

from ofd import http

_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_first(host, *a, **k):
    # www.saos.org.pl publishes an AAAA record that does not answer; without this every request waits 60 s for IPv6 to time out.
    res = _orig_getaddrinfo(host, *a, **k)
    if str(host).endswith("saos.org.pl"):
        v4 = [r for r in res if r[0] == socket.AF_INET]
        return v4 or res
    return res


socket.getaddrinfo = _ipv4_first

BASE = "https://www.saos.org.pl/api/dump/"
PAGE = 100


def fetch(out_dir, limit=None):
    PAGE = 100 if limit is None else max(10, min(100, limit))  # the API refuses pageSize < 10
    out_dir = Path(out_dir)
    (out_dir / "judgments").mkdir(parents=True, exist_ok=True)
    files, n, pg = [], 0, 0
    ref = out_dir / "commonCourts.json"
    if not ref.exists():
        items = []
        p = 0
        while True:
            d = http.get_json(BASE + "commonCourts", params={"pageSize": PAGE, "pageNumber": p})
            items += d.get("items", [])
            if not any(l.get("rel") == "next" for l in d.get("links", [])):
                break
            p += 1
        import json

        ref.write_text(json.dumps(items, ensure_ascii=False))
    files.append(str(ref))
    while True:
        dest = out_dir / "judgments" / ("page%05d.json" % pg if limit is None else "sample%05d.json" % pg)
        if dest.exists():
            import json

            items = json.loads(dest.read_text())["items"]
            more = len(items) == PAGE
        else:
            d = http.get_json(BASE + "judgments", params={"pageSize": PAGE, "pageNumber": pg})
            items = d.get("items", [])
            more = any(l.get("rel") == "next" for l in d.get("links", []))
            if items:
                import json

                dest.write_text(json.dumps({"items": items}, ensure_ascii=False))
        if items:
            files.append(str(dest))
            n += len(items)
        if not more or not items or (limit is not None and n >= limit):
            break
        pg += 1
    return {"files": files[:20], "records": n, "notes": "%d judgments in %d pages" % (n, pg + 1)}

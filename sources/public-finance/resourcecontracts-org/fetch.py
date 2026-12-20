"""Fetch resourcecontracts-org: full OCR text of every contract on ResourceContracts.org (NRGI / World Bank).

List endpoint:  GET /contracts?per_page=100&from=OFFSET   (page= is ignored; `from` is the offset)
Text endpoint:  GET /contract/{id}/text                    (one entry per PDF page, with page text)

Output: contracts/{id}.json per contract = list-record metadata + "pages": [{page_no, text}]
Resumable: existing files are skipped.

fetch(out_dir, limit=None)
  limit=N    -> the first N contracts of the listing (one list page + N text calls)
  limit=None -> all ~5,100 contracts
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.resourcecontracts.org"
PER_PAGE = 100


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    cdir = out_dir / "contracts"
    cdir.mkdir(parents=True, exist_ok=True)
    files, n, chars, offset, total = [], 0, 0, 0, None
    while total is None or offset < total:
        page = http.get_json(API + "/contracts", params={"per_page": PER_PAGE, "from": offset})
        total = int(page.get("total") or 0)
        rows = page.get("results") or []
        if not rows:
            break
        for r in rows:
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample: %d contracts, %d chars of text, of %s listed" % (n, chars, total)}
            dest = cdir / ("%s.json" % r["id"])
            if not dest.exists():
                t = http.get_json("%s/contract/%s/text" % (API, r["id"]))
                pages = [{"page_no": p.get("page_no"), "text": p.get("text") or ""} for p in t.get("result") or []]
                rec = dict(r, pages=pages, page_count=t.get("total"))
                dest.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
            else:
                rec = json.loads(dest.read_text(encoding="utf-8"))
            chars += sum(len(p["text"]) for p in rec["pages"])
            files.append(str(dest))
            n += 1
        offset += PER_PAGE
    return {"files": files[:20], "records": n, "notes": "%d contracts, %d chars of text, of %s listed" % (n, chars, total)}

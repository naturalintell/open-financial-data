"""Fetch europarl-mep-conflict-interest-declarations: MEP declarations on awareness of conflicts of interest.

European Parliament Open Data Portal API v2 (no key):
  GET https://data.europarl.europa.eu/api/v2/meps-declarations?year=YYYY&limit=100&offset=N&format=application/ld+json
returns one Work per declaration (rapporteur, committee or delegation role, MEP name in the title, date, related procedure
or body). Each has a PDF at https://data.europarl.europa.eu/distribution/doc/{id}_{lang}.pdf.

Output: declarations/YYYY.jsonl (metadata, one declaration per line) and pdf/{id}_en.pdf (the declaration itself).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest declarations of the newest year with data (metadata plus PDFs)
  limit=None -> every year back to START_YEAR, all metadata and PDFs (resumable: existing PDFs are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://data.europarl.europa.eu/api/v2/meps-declarations"
DIST = "https://data.europarl.europa.eu/"
START_YEAR = 2023
PAGE = 100


def _page(year, offset):
    r = http.request(API, params={"year": year, "limit": PAGE, "offset": offset, "format": "application/ld+json"}, timeout=120)
    return [] if r.status == 204 or not r.content else (r.json().get("data") or [])


def _pdf_path(rec):
    for ex in rec.get("is_realized_by") or []:
        if str(ex.get("id", "")).endswith("/en"):
            for m in ex.get("is_embodied_by") or []:
                if m.get("is_exemplified_by", "").endswith(".pdf"):
                    return m["is_exemplified_by"]
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "declarations").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for year in range(dt.date.today().year, START_YEAR - 1, -1):
        recs, offset = [], 0
        while True:
            data = _page(year, offset)
            recs.extend(data)
            offset += PAGE
            if len(data) < PAGE or (limit is not None and len(recs) >= limit - n):
                break
        if limit is not None:
            recs = recs[: limit - n]
        if not recs:
            continue
        meta = out_dir / "declarations" / ("%d.jsonl" % year)
        meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
        files.append(str(meta))
        for r in recs:
            rel = _pdf_path(r)
            if rel:
                dest = out_dir / "pdf" / rel.rsplit("/", 1)[-1]
                if not dest.exists():
                    try:
                        http.download(DIST + rel, dest, retries=2)
                    except http.FetchError as e:
                        if e.status != 404:
                            raise
                        continue
                if len(files) < 20:
                    files.append(str(dest))
            n += 1
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d declarations with PDFs" % n}

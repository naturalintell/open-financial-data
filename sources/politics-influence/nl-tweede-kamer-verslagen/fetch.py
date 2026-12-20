"""Fetch nl-tweede-kamer-verslagen: verbatim reports (Handelingen and committee debate reports) of the Dutch House of Representatives.

Official Open Data Portal of the Tweede Kamer, OData v4 (no key):
  GET https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Verslag?$select=...&$top=250&$skip=N      (24,000 report versions)
  GET https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Verslag/{Id}/resource                      (VLOS XML of the report)
A meeting (Vergadering) can have several versions: Voorpublicatie (draft), Tussenpublicatie (interim), Eindpublicatie
(final corrected). One version per meeting is downloaded: the final one if it exists, else the newest interim/draft.

Output: xml/{Vergadering_Id}.xml (VLOS 'vlosCoreDocument'), index.jsonl (one line of metadata per downloaded report).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recently changed meetings that have a report
  limit=None -> every meeting since 2013, resumable (existing XML files are skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/"
RANK = {"Eindpublicatie": 3, "Tussenpublicatie": 2, "Voorpublicatie": 1}
PAGE = 250


def _rows(limit):
    skip = 0
    while True:
        params = {
            "$select": "Id,Soort,Status,ContentLength,GewijzigdOp,Verwijderd,Vergadering_Id",
            "$orderby": "GewijzigdOp desc",
            "$top": PAGE,
            "$skip": skip,
        }
        data = http.get_json(BASE + "Verslag", params=params, timeout=120).get("value") or []
        for r in data:
            yield r
        if len(data) < PAGE or (limit is not None and skip >= 1000):
            return
        skip += PAGE


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "xml").mkdir(parents=True, exist_ok=True)
    best = {}
    for r in _rows(limit):
        if r.get("Verwijderd") or not r.get("Vergadering_Id"):
            continue
        k = r["Vergadering_Id"]
        cur = best.get(k)
        if cur is None or (RANK.get(r["Soort"], 0), r["GewijzigdOp"]) > (RANK.get(cur["Soort"], 0), cur["GewijzigdOp"]):
            best[k] = r
        if limit is not None and len(best) >= limit and skip_enough(best, limit):
            break
    chosen = sorted(best.values(), key=lambda r: r["GewijzigdOp"], reverse=True)
    if limit is not None:
        chosen = chosen[:limit]
    files, n, nbytes = [], 0, 0
    idx = open(out_dir / "index.jsonl", "a", encoding="utf-8")
    for r in chosen:
        dest = out_dir / "xml" / (r["Vergadering_Id"] + ".xml")
        if not (dest.exists() and dest.stat().st_size > 0):
            res = http.download(BASE + "Verslag/%s/resource" % r["Id"], dest, timeout=180)
            nbytes += res["bytes"]
        idx.write(json.dumps(r, ensure_ascii=False) + "\n")
        files.append(str(dest))
        n += 1
    idx.close()
    return {"files": files[:20], "records": n, "notes": "%d meeting reports, %.1f MB downloaded" % (n, nbytes / 1e6)}


def skip_enough(best, limit):
    return len(best) >= limit

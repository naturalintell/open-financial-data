"""Fetch banque-de-france-webstat: Banque de France Webstat open-data portal (Opendatasoft, keyless parts).

  GET /api/explore/v2.1/catalog/datasets/tableaux_rapports_preetablis/records   179 pre-built tables and reports with attachments
       (national financial accounts annual/quarterly, balance of payments, ACPR historical series, credit and deposit archives,
        LIBOR and exchange-rate history, methodological notes); each record has piece_jointe.url -> CSV/ZIP/XLSX/PNG
  GET /api/explore/v2.1/catalog/exports/json                                   the series catalogue: 43,602 series (dataset_id = lower-cased SDMX key,
       bilingual titles and descriptions, dimensions). The series VALUES are not served by this keyless API (has_records=false);
       they need the official Banque de France API (OAuth client id) or the SDMX portal.

fetch(out_dir, limit=None)
  limit=N    -> first N pre-built table attachments (non-image, each cut at 3 MB) and the first 100 catalogue entries
  limit=None -> all attachments, plus the full catalogue export (about 430 MB JSON), resumable
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://webstat.banque-france.fr/api/explore/v2.1/catalog"
TABLES = BASE + "/datasets/tableaux_rapports_preetablis/records"
IMAGE = {"png", "jpg", "jpeg", "gif", "svg"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    files, n, records = [], 0, []
    offset = 0
    while True:
        page = http.get_json(TABLES, params={"limit": 100, "offset": offset})
        batch = page.get("results", [])
        if not batch:
            break
        records += batch
        offset += len(batch)
        if offset >= page.get("total_count", 0):
            break
    meta = out_dir / "tables.jsonl"
    with open(meta, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    files.append(str(meta))
    for r in records:
        if limit is not None and n >= limit:
            break
        pj = r.get("piece_jointe")
        if not pj or (pj.get("format") or "").lower() in IMAGE or not pj.get("url"):
            continue
        dest = out_dir / "files" / (("" if limit is None else "sample__") + "%s__%s" % (pj["id"][:8], pj.get("filename") or "file"))
        if not dest.exists():
            http.download(pj["url"], dest, timeout=300, max_bytes=3_000_000 if limit is not None else None)
        files.append(str(dest))
        n += 1
    cat = out_dir / ("series-catalogue.json" if limit is None else "series-catalogue.sample.json")
    if limit is not None:
        data = http.get_json(BASE + "/datasets", params={"limit": 100})
        cat.write_text(json.dumps(data.get("results", []), ensure_ascii=False), encoding="utf-8")
    elif not cat.exists():
        http.download(BASE + "/exports/json", cat, timeout=1800)
    files.append(str(cat))
    return {
        "files": files,
        "records": n,
        "notes": "table attachments downloaded; series catalogue only (values need the Banque de France API)",
    }

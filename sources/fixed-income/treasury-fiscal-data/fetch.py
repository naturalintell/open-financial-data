"""Fetch treasury-fiscal-data: every table in the US Treasury Fiscal Data API.

Discovers all endpoints from the official metadata catalogue
(https://api.fiscaldata.treasury.gov/services/dtg/metadata/), then pages each one
(page[size]=10000) into endpoints/<table>.jsonl. Resumable: finished tables are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample: metadata catalogue plus the first max(1, N//10) tables, 10 rows each
  limit=None -> all ~190 tables (about 19 million rows)
"""

import json
from pathlib import Path

from ofd import http

HOST = "https://api.fiscaldata.treasury.gov"
META = HOST + "/services/dtg/metadata/"
PAGE = 10000
SAMPLE_ROWS = 10


def fetch_table(endpoint, dest, max_rows=None):
    """Page one endpoint into dest (jsonl). Returns rows written."""
    part = dest.with_name(dest.name + ".part")
    n, number = 0, 1
    with open(part, "w", encoding="utf-8") as fh:
        while True:
            size = PAGE if max_rows is None else min(PAGE, max_rows - n)
            page = http.get_json(HOST + endpoint, params={"page[size]": size, "page[number]": number})
            rows = page.get("data") or []
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += len(rows)
            pages = (page.get("meta") or {}).get("total-pages", 1)
            if not rows or number >= pages or (max_rows is not None and n >= max_rows):
                break
            number += 1
    part.replace(dest)
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "endpoints").mkdir(parents=True, exist_ok=True)
    catalogue = http.get_json(META)
    (out_dir / "metadata.json").write_text(json.dumps(catalogue, ensure_ascii=False), encoding="utf-8")
    endpoints = []
    for ds in sorted(catalogue, key=lambda d: d.get("popularity_rank") or 9999):
        for api in ds.get("apis", []):
            if api.get("endpoint_txt"):
                endpoints.append(api["endpoint_txt"])
    if limit is not None:
        endpoints = endpoints[: max(1, limit // 10)]
    files, total = [str(out_dir / "metadata.json")], 0
    for ep in endpoints:
        dest = out_dir / "endpoints" / (ep.split("/fiscal_service/")[-1].replace("/", "__") + ".jsonl")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        total += fetch_table(ep, dest, None if limit is None else SAMPLE_ROWS)
        files.append(str(dest))
    return {"files": files, "records": total, "notes": "%d tables" % len(endpoints)}

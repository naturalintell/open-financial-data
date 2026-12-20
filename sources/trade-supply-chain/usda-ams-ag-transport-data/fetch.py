"""Fetch usda-ams-ag-transport-data: USDA AMS Agricultural Transportation Open Data Platform (agtransport.usda.gov).

A keyless Socrata portal with about 410 tabular datasets: barge, rail, truck and ocean freight rates, grain
transportation indicators, fertilizer movements and prices, Brazil and Ukraine transport and landed costs,
container port agricultural trade, and the weekly Grain Transportation Report series.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N tabular datasets (catalogue order), each paged through /resource/<id>.csv and capped at about 3 MB
  limit=None -> the catalogue JSON plus every tabular dataset as CSV, one table view per underlying table (about 110),
                resumable (existing files skipped); datasets whose export fails or times out are listed in failed.json
"""

import json
from pathlib import Path

from ofd import http

HOST = "https://agtransport.usda.gov"


def _catalogue():
    views, page = [], 1
    while True:
        batch = http.get_json(HOST + "/api/views.json", params={"limit": 200, "page": page})
        if not batch:
            break
        views += batch
        page += 1
        if page > 20:
            break
    # chart and map views are tabular too but their rows.csv export is blank; only real table views carry data
    tab = [v for v in views if v.get("viewType") == "tabular" and v.get("displayType") == "table"]
    if not tab:
        raise http.FetchError("no tabular datasets in catalogue", None, HOST)
    return views, tab


PAGE = 50000


def _table(view_id, dest, max_bytes=None):
    """Page one table through the SODA resource endpoint (stable order by :id); writes dest atomically.

    Paging avoids the multi-minute rows.csv exports that time out on the multi-million row tables."""
    part = Path(str(dest) + ".part")
    offset, size = 0, 0
    with open(part, "wb") as fh:
        while True:
            raw = http.get(
                "%s/resource/%s.csv" % (HOST, view_id), params={"$limit": PAGE, "$offset": offset, "$order": ":id"}, timeout=300
            ).content
            if offset:  # drop the repeated header line of later pages
                raw = raw.split(b"\n", 1)[1] if b"\n" in raw else b""
            fh.write(raw)
            size += len(raw)
            nrows = raw.count(b"\n")
            offset += PAGE
            if nrows < PAGE - 5 or (max_bytes and size >= max_bytes):
                break
    part.replace(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "csv").mkdir(parents=True, exist_ok=True)
    views, tab = _catalogue()
    meta = [{k: v.get(k) for k in ("id", "name", "category", "description", "rowsUpdatedAt", "viewType", "downloadCount")} for v in views]
    (out_dir / "catalogue.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    files, rows, failed, seen_tables = [str(out_dir / "catalogue.json")], 0, [], set()
    picked = 0
    for v in tab[:limit] if limit else tab:
        # about 410 views sit on only ~110 underlying tables; chart views of one table repeat its rows
        key = v.get("tableId")
        if key in seen_tables:
            continue
        seen_tables.add(key)
        dest = out_dir / "csv" / ("%s.csv" % v["id"])
        try:
            if not dest.exists():
                _table(v["id"], dest, max_bytes=3_000_000 if limit else None)
        except http.FetchError as e:
            failed.append({"id": v["id"], "name": v["name"], "error": str(e)[:200]})
            continue
        body = dest.read_bytes()
        if not body.replace(b",", b"").strip():
            dest.unlink()
            failed.append({"id": v["id"], "name": v["name"], "error": "blank export"})
            continue
        rows += max(0, body.count(b"\n") - 1)
        files.append(str(dest))
        picked += 1
    if failed:
        (out_dir / "failed.json").write_text(json.dumps(failed, indent=1), encoding="utf-8")
    if not picked:
        raise http.FetchError("no dataset downloaded", None, HOST)
    return {"files": files[:20], "records": rows, "notes": "%d datasets downloaded, %d failed (see failed.json)" % (picked, len(failed))}

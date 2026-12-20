"""Fetch global-energy-monitor: Global Energy Monitor (GEM) asset trackers and ownership graph via GEM's public
Ownership Tracing API (https://api.globalenergymonitor.org, no key): about 59k fossil/steel/cement/bioenergy assets
(coal plants and mines, gas/oil/NGL pipelines, oil and gas plants, iron and steel, iron ore, cement, bioenergy) with owner
entities (LEI / PermID where known), parent-owner aggregation and per-tracker detail fields (capacity, status, emissions).

GEM's own spreadsheet downloads sit behind a request form, so this source uses the open API instead.

Phases (all paged with limit<=500, JSON lines):
  assets/        GET /assets            list rows (id, name, type, status, capacity, country, lat/lon, owners)
  entities/      GET /entities          owner entities with external_ids {lei, permid}
  owners/        GET /owners            eventual owners with asset counts
  catalog/       GET /catalog/{sources,metadata,asset-classes}
  asset_detail/  GET /assets/{id}       full tracker fields per asset (full run only, ~59k requests, resumable)
fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of assets/entities/owners plus detail for the first N assets
  limit=None -> everything
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.globalenergymonitor.org"
PAGE = 500


def _paged(path, dest_dir, name, limit):
    n_total, files, offset = 0, [], 0
    while True:
        size = PAGE if limit is None else min(PAGE, limit - offset)
        if size <= 0:
            break
        dest = dest_dir / ("%s_%06d.jsonl" % (name, offset))
        if dest.exists():
            rows = [json.loads(line) for line in open(dest, encoding="utf-8")]
        else:
            data = http.get_json(API + path, params={"limit": size, "offset": offset})
            rows = data.get("results", [])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            total = data.get("total", 0)
            if not rows or offset + len(rows) >= total:
                files.append(str(dest))
                n_total += len(rows)
                break
        files.append(str(dest))
        n_total += len(rows)
        offset += len(rows)
        if not rows or len(rows) < size:
            break
    return files, n_total, dest_dir


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, records = [], 0
    for path, name in (("/assets", "assets"), ("/entities", "entities"), ("/owners", "owners")):
        f, n, _ = _paged(path, out_dir / name, name, limit)
        files += f
        records += n
    for ep in ("sources", "metadata", "field-mappings", "asset-classes"):
        dest = out_dir / "catalog" / (ep + ".json")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(
                json.dumps(http.get_json("%s/catalog/%s" % (API, ep), params={"limit": 500}), ensure_ascii=False), encoding="utf-8"
            )
        files.append(str(dest))
    # per-asset detail, written in blocks of 500 asset ids
    ids = []
    for f in sorted((out_dir / "assets").glob("assets_*.jsonl")):
        ids += [json.loads(line)["asset_id"] for line in open(f, encoding="utf-8")]
    if limit is not None:
        ids = ids[:limit]
    for start in range(0, len(ids), PAGE):
        dest = out_dir / "asset_detail" / ("asset_detail_%06d.jsonl" % start)
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                for aid in ids[start : start + PAGE]:
                    fh.write(json.dumps(http.get_json("%s/assets/%s" % (API, aid)), ensure_ascii=False) + "\n")
            tmp.replace(dest)
        files.append(str(dest))
        records += len(ids[start : start + PAGE])
    return {"files": files[:30], "records": records, "notes": "assets+entities+owners lists, catalog, %d asset detail records" % len(ids)}

"""Fetch imf-portwatch: IMF PortWatch daily port calls and trade estimates (satellite AIS derived).

Layers read from the public ArcGIS FeatureServer behind portwatch.imf.org:
  Daily_Ports_Data               one row per port per day: port calls and import/export estimates by vessel type
  PortWatch_ports_database       port master list (id, name, country, coordinates, vessel counts)
  Daily_Chokepoints_Data         daily transits through 28 maritime chokepoints
  PortWatch_chokepoints_database chokepoint master list
  portwatch_disruptions_database disruption events (storms, floods, etc.) with affected ports

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of each layer
  limit=None -> every row of every layer; paged 1000 rows at a time, resumable per layer
                (a layer file that already has a .done marker is skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/%s/FeatureServer/0/query"
LAYERS = [
    "PortWatch_ports_database",
    "PortWatch_chokepoints_database",
    "portwatch_disruptions_database",
    "Daily_Chokepoints_Data",
    "Daily_Ports_Data",
]
PAGE = 1000  # layer maxRecordCount


def _layer(out_dir, name, limit):
    url = BASE % name
    path = out_dir / (name + ".jsonl")
    done = out_dir / (name + ".done")
    if limit is None and done.exists():
        return path, 0, None
    total = http.get_json(url, params={"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count")
    n = 0
    # resume: count complete lines already written
    mode = "w"
    if limit is None and path.exists():
        with open(path, "rb") as fh:
            n = sum(1 for _ in fh)
        mode = "a"
    new = 0
    with open(path, mode, encoding="utf-8") as out:
        while True:
            size = PAGE if limit is None else min(PAGE, limit - n)
            if size <= 0:
                break
            page = http.get_json(
                url,
                params={
                    "where": "1=1",
                    "outFields": "*",
                    "returnGeometry": "false",
                    "orderByFields": "ObjectId",
                    "resultOffset": n,
                    "resultRecordCount": size,
                    "f": "json",
                },
            )
            if "error" in page:
                raise http.FetchError("ArcGIS error: %s" % page["error"], None, url)
            feats = page.get("features") or []
            for f in feats:
                out.write(json.dumps(f.get("attributes"), ensure_ascii=False) + "\n")
            n += len(feats)
            new += len(feats)
            if not feats or (total is not None and n >= total):
                if limit is None:
                    done.write_text("ok")
                break
    return path, new, total


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for name in LAYERS:
        path, n, total = _layer(out_dir, name, limit)
        files.append(str(path))
        records += n
        notes.append("%s: %d rows (layer total %s)" % (name, n, total))
    return {"files": files, "records": records, "notes": "; ".join(notes)}

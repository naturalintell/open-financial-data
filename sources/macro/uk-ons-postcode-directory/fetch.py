"""Fetch uk-ons-postcode-directory: ONS Postcode Directory (ONSPD), via the ONS Open Geography Portal feature service.

Every current and terminated UK postcode with its grid reference, latitude/longitude and the codes of the areas it
sits in: country, region, county, local authority, ward, parish, parliamentary constituency, 2011 and 2021 output
areas, LSOA, MSOA, ITL (NUTS), ICB, police force, travel-to-work area and deprivation decile (IMD).

Service: https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/ONSPD_Online_latest_Postcode_Centroids/FeatureServer/0
(ArcGIS REST, keyless, maxRecordCount 2000, about 2.7M rows). The service name keeps 'latest' while the content
rolls forward each quarter, so the vintage is recorded in the output.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N postcodes (ordered by OBJECTID), attributes only, no geometry
  limit=None -> every postcode, 2,000 per request, one JSONL part per 100,000 OBJECTIDs; a rerun resumes after the highest OBJECTID already on disk
"""

import json
from pathlib import Path

from ofd import http

LAYER = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/ONSPD_Online_latest_Postcode_Centroids/FeatureServer/0"
PAGE = 2000
PART = 100000


def _query(where, offset, count):
    res = http.get_json(
        LAYER + "/query",
        params={
            "where": where,
            "outFields": "*",
            "returnGeometry": "false",
            "orderByFields": "OBJECTID",
            "resultOffset": offset,
            "resultRecordCount": count,
            "f": "json",
        },
    )
    if "error" in res:
        raise http.FetchError("ArcGIS error: %s" % res["error"], None, LAYER)
    return [f["attributes"] for f in res.get("features", [])]


def _resume_point(out_dir):
    """Highest OBJECTID already written (0 on a fresh run). A torn last line from an interrupted run is cut off."""
    parts = sorted(out_dir.glob("onspd_[0-9][0-9][0-9][0-9].jsonl"))
    for path in reversed(parts):
        with open(path, "rb") as fh:
            data = fh.read()
        good = data.rfind(b"\n") + 1
        if good != len(data):
            with open(path, "wb") as fh:
                fh.write(data[:good])
        lines = data[:good].splitlines()
        if lines:
            return json.loads(lines[-1])["OBJECTID"]
    return 0


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(LAYER, params={"f": "json"})
    total = http.get_json(LAYER + "/query", params={"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    (out_dir / "layer_metadata.json").write_text(
        json.dumps(
            {
                "name": meta.get("name"),
                "description": meta.get("description"),
                "count": total,
                "fields": [f["name"] for f in meta.get("fields", [])],
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    files, n = [str(out_dir / "layer_metadata.json")], 0
    if limit is not None:
        out = out_dir / "onspd_sample.jsonl"
        rows = _query("1=1", 0, min(limit, PAGE))[:limit]
        with open(out, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return {"files": files + [str(out)], "records": len(rows), "notes": "service holds %d postcodes" % total}
    # Full run: keyset pagination on OBJECTID (stable, no deep offsets), one part file per PART ids
    last = _resume_point(out_dir)
    part_idx = 0
    fh = None
    while True:
        rows = http.get_json(
            LAYER + "/query",
            params={
                "where": "OBJECTID>%d" % last,
                "outFields": "*",
                "returnGeometry": "false",
                "orderByFields": "OBJECTID",
                "resultRecordCount": PAGE,
                "f": "json",
            },
        )
        feats = [f["attributes"] for f in rows.get("features", [])]
        if not feats:
            break
        for r in feats:
            idx = r["OBJECTID"] // PART
            if fh is None or idx != part_idx:
                if fh:
                    fh.close()
                part_idx = idx
                path = out_dir / ("onspd_%04d.jsonl" % idx)
                if str(path) not in files:
                    files.append(str(path))
                fh = open(path, "a", encoding="utf-8")
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
        last = feats[-1]["OBJECTID"]
    if fh:
        fh.close()
    return {"files": files, "records": n, "notes": "service holds %d postcodes" % total}

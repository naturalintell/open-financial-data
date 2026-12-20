"""Fetch hud-user-datasets: HUD's published housing datasets via the HUD Open Data hub (ArcGIS Hub / FeatureServer).

huduser.gov (HUD USER) sits behind an AWS WAF bot challenge and its JSON API needs a registered token (see source
hud-user-api, not here). The same HUD datasets are published keyless on hudgis-hud.opendata.arcgis.com: Public Housing
buildings and developments, Multifamily assisted and insured properties, LIHTC properties, Housing Choice Vouchers by tract,
Fair Market Rents and Small Area FMRs, CHAS and ACS estimates by tract/place/county, Opportunity Zones, FHA insurance in
force by tract, REO, Location Affordability Index, etc. (about 100 datasets, hundreds of layers).

Steps: list datasets via the hub search API, then page each FeatureServer layer with
  <service>/<layer>/query?where=1=1&outFields=*&returnGeometry=false&resultOffset=..&resultRecordCount=..
and write one JSONL file of attributes per layer (geometry dropped; tract/FIPS keys are in the attributes).
  limit=N    -> sample mode: first 6 datasets, first N rows of layer 0 of each
  limit=None -> every layer of every dataset, resumable per layer file
"""

import json
import re
from pathlib import Path

from ofd import http

HUB = "https://hudgis-hud.opendata.arcgis.com/api/search/v1/collections/dataset/items"
PAGE = 2000


def datasets():
    out, start = [], 1
    while True:
        d = http.get_json(HUB, params={"limit": 100, "startindex": start})
        feats = d.get("features") or []
        for f in feats:
            p = f.get("properties") or {}
            if p.get("url") and "FeatureServer" in p["url"]:
                out.append((p.get("title") or p["url"], p["url"]))
        if len(feats) < 100:
            return out
        start += 100


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:80]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ds = datasets()
    if limit is not None:
        ds = ds[:6]
    files, total = [], 0
    for title, url in ds:
        try:
            meta = http.get_json(url, params={"f": "json"})
        except http.FetchError:
            continue
        layers = [l["id"] for l in meta.get("layers", [])] or [0]
        if limit is not None:
            layers = layers[:1]
        for lid in layers:
            dest = out_dir / ("%s__layer%s.jsonl" % (slug(title), lid))
            if dest.exists():
                files.append(str(dest))
                continue
            q = "%s/%s/query" % (url, lid)
            tmp = dest.with_suffix(".part")
            n = 0
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    while True:
                        size = PAGE if limit is None else min(PAGE, limit - n)
                        if size <= 0:
                            break
                        r = http.get_json(
                            q,
                            params={
                                "where": "1=1",
                                "outFields": "*",
                                "returnGeometry": "false",
                                "resultOffset": n,
                                "resultRecordCount": size,
                                "f": "json",
                            },
                        )
                        feats = r.get("features")
                        if feats is None:
                            break
                        for f in feats:
                            fh.write(json.dumps(f.get("attributes", f), ensure_ascii=False) + "\n")
                        n += len(feats)
                        if len(feats) < size and not r.get("exceededTransferLimit"):
                            break
                        if not feats:
                            break
            except http.FetchError:
                tmp.exists() and tmp.unlink()
                continue
            if n:
                tmp.rename(dest)
                files.append(str(dest))
                total += n
            else:
                tmp.unlink()
    return {"files": files, "records": total, "notes": "%d datasets listed in the hub" % len(datasets_cache(ds))}


def datasets_cache(ds):
    return ds

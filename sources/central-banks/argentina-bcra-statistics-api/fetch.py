"""Fetch argentina-bcra-statistics-api: Banco Central de la Republica Argentina public statistics APIs (keyless).

  GET /estadisticas/v4.0/monetarias                         catalogue of ~4,000 monetary/financial variables (paged, limit<=1000)
  GET /estadisticas/v4.0/monetarias/{idVariable}?desde&hasta&limit&offset   observations of one variable
  GET /estadisticascambiarias/v1.0/Maestros/Divisas         currency list
  GET /estadisticascambiarias/v1.0/Cotizaciones/{moneda}?fechadesde&fechahasta   official FX quotes per currency
  GET /cheques/v1.0/entidades                               banks (rejected-cheque service; per-cheque lookups need a cheque number)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the catalogue plus the first N variables (full history, 1000 rows a page) and USD quotes for one year
  limit=None -> catalogue, every variable's full history, every currency's quotes from 2002; resumable per variable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

B = "https://api.bcra.gob.ar/"
MON = B + "estadisticas/v4.0/monetarias"


def get(url, **params):
    try:
        return http.get_json(url, params=params or None, timeout=120)
    except http.FetchError as e:
        if e.status in (400, 404):
            return None
        raise


def catalogue():
    rows, off = [], 0
    while True:
        d = get(MON, limit=1000, offset=off)
        if not d:
            break
        chunk = d.get("results") or []
        rows.extend(chunk)
        off += len(chunk)
        if len(chunk) < 1000:
            break
    return rows


def variable(vid):
    out, off = [], 0
    while True:
        d = get("%s/%s" % (MON, vid), limit=1000, offset=off)
        if not d or not d.get("results"):
            break
        det = d["results"][0].get("detalle") or []
        out.extend(det)
        off += len(det)
        total = d.get("metadata", {}).get("resultset", {}).get("count", 0)
        if not det or off >= total:
            break
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    cat = catalogue()
    (out_dir / "catalogue.json").write_text(json.dumps(cat, ensure_ascii=False))
    files.append(str(out_dir / "catalogue.json"))
    ids = [c["idVariable"] for c in cat]
    if limit is not None:
        ids = ids[:limit]
    vdir = out_dir / "variables"
    vdir.mkdir(exist_ok=True)
    for vid in ids:
        dest = vdir / ("%s.json" % vid)
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        det = variable(vid)
        dest.write_text(json.dumps({"idVariable": vid, "detalle": det}))
        files.append(str(dest))
        n += len(det)
    divs = get(B + "estadisticascambiarias/v1.0/Maestros/Divisas")
    (out_dir / "divisas.json").write_text(json.dumps(divs, ensure_ascii=False))
    files.append(str(out_dir / "divisas.json"))
    codes = sorted({d["codigo"] for d in (divs or {}).get("results", [])})
    if limit is not None:
        codes, start = ["USD"], "2024-01-01"
    else:
        start = "2002-01-01"
    ent = get(B + "cheques/v1.0/entidades")
    (out_dir / "cheques_entidades.json").write_text(json.dumps(ent, ensure_ascii=False))
    files.append(str(out_dir / "cheques_entidades.json"))
    end = dt.date.today().isoformat()
    for code in codes:
        dest = out_dir / "cotizaciones" / ("%s.json" % code)
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        rows, off = [], 0
        while True:  # one request per 1000 dated rows (about 6,150 business days per currency since 2002)
            d = get(B + "estadisticascambiarias/v1.0/Cotizaciones/" + code, fechadesde=start, fechahasta=end, limit=1000, offset=off)
            chunk = (d or {}).get("results") or []
            rows.extend(chunk)
            off += 1000
            if len(chunk) == 0 or off >= (d or {}).get("metadata", {}).get("resultset", {}).get("count", 0):
                break
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(rows, ensure_ascii=False))
        files.append(str(dest))
        n += len(rows)
    return {"files": files, "records": n, "notes": "%d catalogue variables" % len(cat)}

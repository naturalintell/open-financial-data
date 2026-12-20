"""Fetch chile-cmf-api: Chile CMF (Comision para el Mercado Financiero) Bancos API v3. Needs a free API key.

Routes below follow https://api.cmfchile.cl/documentacion/index.html (read in full; the key is passed as ?apikey=...&formato=json):
  <resource>/<year>                        indicators, one request per year: dolar, euro, uf, utm, ipc, tmc, tip
  balances/<year>/<month>/instituciones    monthly balance sheet of EVERY bank in one call (accounts x institutions)
  resultados/<year>/<month>/instituciones  monthly income statement of every bank in one call
A key has a quota of 10,000 requests per month; the full run below needs about 700, so it can be repeated.
Without a key the service answers HTTP 422 'API key no ha sido suministrada' (confirmed live), so the routes are real.
The response shapes of the balance and income-statement calls are untested (no key): they are stored raw.
Other documented routes left to a later pass (they need institution codes, one call per bank and month):
  perfil/instituciones/<code>/<year>/<month>, adecuacion/anhos/<y>/meses/<m>/instituciones/<code>/..., accionistas/..., integrantes/...

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N indicator resources for the last 2 years, plus one recent month of balances and results
  limit=None -> every resource since 1990, balances and results for every month since 2009; one file each; resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

B = "https://api.cmfchile.cl/api-sbifv3/recursos_api/"
RES = ["dolar", "euro", "uf", "utm", "ipc", "tmc", "tip"]


def get(path, key):
    try:
        return http.get_json(B + path, params={"apikey": key, "formato": "json"}, timeout=120)
    except http.FetchError as e:
        if e.status in (404, 422, 400):  # year or month outside the resource's history
            return None
        raise


def fetch(out_dir, limit=None):
    key = config.require("CMF_API_KEY", "Free key: request form linked from https://api.cmfchile.cl/uso-de-api-key.html")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    this = today.year
    files, n = [], 0
    first = this - 1 if limit is not None else 1990
    for r in RES[:limit] if limit is not None else RES:
        dest = out_dir / ("%s.json" % r)
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        by_year = {}
        for y in range(first, this + 1):
            d = get("%s/%d" % (r, y), key)
            if d:
                by_year[str(y)] = d
                n += sum(len(v) for v in d.values() if isinstance(v, list))
        dest.write_text(json.dumps(by_year, ensure_ascii=False))
        files.append(str(dest))
    if limit is not None:
        last = (today.replace(day=1) - dt.timedelta(days=45)).replace(day=1)
        months = [(last.year, last.month)]
    else:
        months = [(y, m) for y in range(2009, this + 1) for m in range(1, 13) if (y, m) < (this, today.month)]
    for kind in ("balances", "resultados"):
        for y, m in months:
            dest = out_dir / kind / str(y) / ("%02d.json" % m)
            if dest.exists() and limit is None:
                files.append(str(dest))
                continue
            d = get("%s/%d/%02d/instituciones" % (kind, y, m), key)
            if d:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(json.dumps(d, ensure_ascii=False))
                files.append(str(dest))
                n += 1
    return {"files": files, "records": n, "notes": "indicator series by year; monthly all-bank balance sheets and results"}

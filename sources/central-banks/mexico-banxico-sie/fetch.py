"""Fetch mexico-banxico-sie: Banco de Mexico Sistema de Informacion Economica (SIE) REST API. Needs a free token.

  GET https://www.banxico.org.mx/SieAPIRest/service/v1/series/<id1,id2,...>/datos/<yyyy-mm-dd>/<yyyy-mm-dd>   header: Bmx-Token
      up to 20 series per call; documented limits 200 calls per 5 minutes and 10,000 per calendar day per token
  GET https://www.banxico.org.mx/SieAPIRest/service/v1/series/<id>                                           metadata

The API has no series-listing route, so the full run builds the id list keylessly from the public SIE directory pages:
  https://www.banxico.org.mx/SieInternet/                                                     sectors
  .../consultarDirectorioInternetAction.do?sector=N&accion=consultarDirectorioCuadros&locale=es   tables (cuadros) of a sector
  .../consultarDirectorioInternetAction.do?sector=N&accion=consultarCuadro&idCuadro=CFxxx&locale=es  one table; its HTML
      lists the series ids (SF..., SP..., SE..., SL..., SN..., SR...). Ids per table are cached in catalog/<cuadro>.json.
The token needs a human step (image CAPTCHA at https://www.banxico.org.mx/SieAPIRest/service/v1/token), see source.json.
Not run live here (no token): the route answers 'Token invalido' without one, which confirms the URL grammar.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N documented seed series (headline FX, rates, UDI), 2020 onward
  limit=None -> seed series plus every id found in the directory, full history; one JSON per call; resumable
"""

import datetime as dt
import json
import re
import time
from pathlib import Path

from ofd import config, http

B = "https://www.banxico.org.mx/SieAPIRest/service/v1/series/"
SIE = "https://www.banxico.org.mx/SieInternet/"
# Series named on Banxico's own token page (replacement list for the old SOAP DgieWS service), so known to exist.
SEED = [
    "SF43718",
    "SF60653",
    "SF61745",
    "SF60648",
    "SF60649",
    "SF60633",
    "SF43707",
    "SF46410",
    "SF46406",
    "SF46407",
    "SF60632",
    "SP68257",
    "SP74665",
    "SP1",
]
ID_RE = re.compile(r"\bS[A-Z]\d{1,7}\b")
PAUSE = 1.6  # seconds between API calls: stays under 200 calls per 5 minutes


def directory_ids(out_dir):
    """Series ids from the public SIE directory, cached per table so the crawl can be resumed."""
    cache = Path(out_dir) / "catalog"
    cache.mkdir(parents=True, exist_ok=True)
    root = http.get_text(SIE, timeout=120)
    ids = set()
    for sec in sorted(set(re.findall(r"sector=(\d+)&accion=consultarDirectorioCuadros", root)), key=int):
        page = http.get_text(
            "%sconsultarDirectorioInternetAction.do?sector=%s&accion=consultarDirectorioCuadros&locale=es" % (SIE, sec), timeout=120
        )
        for cuadro in sorted(set(re.findall(r"accion=consultarCuadro&idCuadro=([A-Z]{2}\d+)", page))):
            f = cache / (cuadro + ".json")
            if f.exists():
                found = json.loads(f.read_text())
            else:
                html = http.get_text(
                    "%sconsultarDirectorioInternetAction.do?sector=%s&accion=consultarCuadro&idCuadro=%s&locale=es" % (SIE, sec, cuadro),
                    timeout=180,
                )
                found = sorted(set(ID_RE.findall(html)))
                f.write_text(json.dumps(found))
            ids.update(found)
    return sorted(ids)


def call(ids, start, end, hdr):
    url = "%s%s/datos/%s/%s" % (B, ",".join(ids), start, end)
    time.sleep(PAUSE)
    try:
        return http.get_json(url, headers=hdr, timeout=120)
    except http.FetchError as e:
        if e.status in (400, 404) and len(ids) > 1:  # one unknown id can fail the whole batch: retry one by one
            merged = []
            for one in ids:
                try:
                    time.sleep(PAUSE)
                    merged.extend(
                        http.get_json("%s%s/datos/%s/%s" % (B, one, start, end), headers=hdr, timeout=120).get("bmx", {}).get("series", [])
                    )
                except http.FetchError as e2:
                    if e2.status not in (400, 404):
                        raise
            return {"bmx": {"series": merged}}
        if e.status in (400, 404):
            return {"bmx": {"series": []}}
        raise


def fetch(out_dir, limit=None):
    token = config.require("BANXICO_TOKEN", "Free token (image CAPTCHA form): https://www.banxico.org.mx/SieAPIRest/service/v1/token")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hdr = {"Bmx-Token": token, "Accept": "application/json"}
    if limit is not None:
        ids = SEED[:limit]
    else:
        ids = list(SEED)
        ids += [i for i in directory_ids(out_dir) if i not in set(SEED)]
    start = "2020-01-01" if limit is not None else "1900-01-01"
    end = dt.date.today().isoformat()
    files, n = [], 0
    for i in range(0, len(ids), 20):
        batch = ids[i : i + 20]
        dest = out_dir / ("series_%05d.json" % (i // 20))
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        d = call(batch, start, end, hdr)
        dest.write_text(json.dumps(d, ensure_ascii=False))
        files.append(str(dest))
        n += sum(len(s.get("datos", [])) for s in d.get("bmx", {}).get("series", []))
    return {"files": files, "records": n, "notes": "%d series ids requested" % len(ids)}

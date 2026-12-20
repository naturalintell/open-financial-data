"""Fetch inegi-bie-indicators: INEGI (Mexico's national statistics institute) Banco de Indicadores / BIE web service.

~ 100,000+ indicators (national accounts, INPC prices, ENOE labour, industry, trade, monetary and financial series). Needs a free API token (see manual_setup).
Endpoints (JSON): https://www.inegi.org.mx/app/api/indicadores/desarrolladores/jsonxml/
  CL_INDICATOR/{bank code}/es/BIE/2.0/{token}?type=json                  indicator catalogue by bank (BIE = economic information bank, BISE = indicators)
  INDICATOR/{id}/es/00/false/BIE/2.0/{token}?type=json                   full series, national level (00)
Saved files: catalogue/{bank}.json, data/{indicator}.json, data/_failed.txt

fetch(out_dir, limit=None)
  limit=N    -> sample: N indicators from a priority list (INPC 628194, IGAE, unemployment, Banxico FX ...), full history each
  limit=None -> every indicator in the catalogue, resumable by file
"""

import json
import time
from pathlib import Path

from ofd import config, http

BASE = "https://www.inegi.org.mx/app/api/indicadores/desarrolladores/jsonxml"
PRIORITY = ["628194", "737121", "444644", "444612", "6207019014", "6207019015", "444603", "720332", "493911", "381016"]


def fetch(out_dir, limit=None):
    token = config.require(
        "INEGI_API_TOKEN",
        "Free token: https://www.inegi.org.mx/app/desarrolladores/generaToken/Usuarios/token_Verify (enter e-mail, token is shown)",
    )
    out_dir = Path(out_dir)
    for sub in ("catalogue", "data"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    ids = list(PRIORITY)
    bank_of = {i: "BIE" for i in ids}
    if limit is None:
        for bank in ("BIE", "BISE"):
            try:
                cat = http.get_json("%s/CL_INDICATOR/0/es/%s/2.0/%s" % (BASE, bank, token), params={"type": "json"}, timeout=300)
            except http.FetchError:
                continue
            (out_dir / "catalogue" / (bank + ".json")).write_text(json.dumps(cat, ensure_ascii=False), encoding="utf-8")
            for x in cat.get("CODE") or cat.get("code") or []:
                i = str(x.get("Value") or x.get("value"))
                bank_of.setdefault(i, bank)  # an id listed in both banks is fetched from BIE first
                ids.append(i)
    ids = list(dict.fromkeys(ids))[: (limit or None)]
    files, failed, n = [], [], 0
    for i in ids:
        dest = out_dir / "data" / (i + ".json")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        try:
            d = http.get_text(
                "%s/INDICATOR/%s/es/00/false/%s/2.0/%s" % (BASE, i, bank_of.get(i, "BIE"), token), params={"type": "json"}, timeout=120
            )
            if '"Series"' not in d and '"series"' not in d:
                raise http.FetchError("no series in response: %s" % d[:100])
        except http.FetchError as e:
            failed.append("%s\t%s" % (i, str(e)[:150]))
            continue
        dest.write_text(d, encoding="utf-8")
        files.append(str(dest))
        n += 1
        time.sleep(0.2)
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": n, "notes": "%d indicators, %d failures" % (n, len(failed))}

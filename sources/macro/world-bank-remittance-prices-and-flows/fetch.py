"""Fetch world-bank-remittance-prices-and-flows: remittance costs (RPW) and remittance flows from the World Bank Indicators API.

  SI.RMT.COST.OB.ZS / .IB.ZS  Remittance Prices Worldwide: average cost of sending (outbound, source 76) or
                              receiving (inbound, source 77) $200 remittances by country and quarter (2011-2020 vintage)
  BX.TRF.PWKR.CD.DT           personal remittances received (current US$), WDI / KNOMAD balance-of-payments data
  BX.TRF.PWKR.DT.GD.ZS        personal remittances received (% of GDP)
  BM.TRF.PWKR.CD.DT           personal remittances paid (current US$)
  BX.TRF.PWKR.CD              personal remittances received (BoP basis)
  SM.POP.NETM / SM.POP.TOTL(.ZS)  net migration, international migrant stock and its share of population

Corridor-level RPW (provider, corridor, fee, FX margin) lives on remittanceprices.worldbank.org, which sits behind
a Cloudflare challenge and is not fetched here; see leads.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of every indicator
  limit=None -> every country and period of every indicator
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.worldbank.org/v2/country/all/indicator/%s"
# (indicator, source id or None for WDI default)
INDICATORS = [
    ("SI.RMT.COST.OB.ZS", 76),
    ("SI.RMT.COST.IB.ZS", 77),
    ("BX.TRF.PWKR.CD.DT", None),
    ("BX.TRF.PWKR.DT.GD.ZS", None),
    ("BM.TRF.PWKR.CD.DT", None),
    ("BX.TRF.PWKR.CD", None),
    ("SM.POP.NETM", None),
    ("SM.POP.TOTL", None),
    ("SM.POP.TOTL.ZS", None),
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for ind, src in INDICATORS:
        rows, page = [], 1
        while True:
            params = {"format": "json", "per_page": 20000 if limit is None else limit, "page": page}
            if src:
                params["source"] = src
            res = http.get_json(API % ind, params=params, timeout=120)
            if not isinstance(res, list) or len(res) < 2 or res[1] is None:
                break
            rows.extend(res[1])
            if limit is not None or page >= int(res[0].get("pages") or 1):
                break
            page += 1
        dest = out_dir / (ind + ".jsonl")
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
    return {"files": files, "records": n, "notes": "%d indicators" % len(INDICATORS)}

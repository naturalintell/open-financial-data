"""Fetch hkma-svf-licensees-register: HKMA registers of Stored Value Facility licensees and bank service points.

HKMA open API (keyless), bank-svf-info family:
  register-svf-licensees?segment=SVFLic            licensed stored value facility issuers (Octopus, AlipayHK, WeChat Pay HK...)
  register-svf-licensees?segment=LBIssuingSVF      licensed banks that issue SVF
  register-svf-licensees?segment=LBNotIssuingSVF   licensed banks that do not
  register-ambs                                    approved money brokers
  banks-branch-locator                             every bank branch (address, hours, coordinates)
  banks-atm-locator                                every bank ATM (functions, currencies, networks, coordinates)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N records of each endpoint
  limit=None -> every record, paged by offset
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://api.hkma.gov.hk/public/bank-svf-info/"
ENDPOINTS = [
    ("svf_licensees", "register-svf-licensees", {"segment": "SVFLic"}),
    ("banks_issuing_svf", "register-svf-licensees", {"segment": "LBIssuingSVF"}),
    ("banks_not_issuing_svf", "register-svf-licensees", {"segment": "LBNotIssuingSVF"}),
    ("approved_money_brokers", "register-ambs", {}),
    ("bank_branches", "banks-branch-locator", {}),
    ("bank_atms", "banks-atm-locator", {}),
]
PAGE = 1000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name, ep, extra in ENDPOINTS:
        rows, offset = [], 0
        while True:
            size = PAGE if limit is None else min(PAGE, limit - len(rows))
            if size <= 0:
                break
            params = {"lang": "en", "pagesize": size, "offset": offset}
            params.update(extra)
            res = http.get_json(BASE + ep, params=params)
            if not res.get("header", {}).get("success"):
                raise http.FetchError("HKMA API error: %s" % res.get("header"), None, BASE + ep)
            recs = res["result"].get("records") or []
            rows.extend(recs)
            offset += len(recs)
            if len(recs) < size:
                break
        dest = out_dir / (name + ".jsonl")
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        total += len(rows)
    return {"files": files, "records": total, "notes": "6 endpoints"}

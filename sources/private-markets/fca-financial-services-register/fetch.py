"""Fetch fca-financial-services-register: the UK FCA Financial Services Register via its free REST API
(firms, permissions, individuals, disciplinary history, appointed representatives). It lists every UK-authorised
fund manager, private equity / venture / hedge-fund adviser, and the funds (collective investment schemes) they run.

API (developer guide: https://register.fca.org.uk/Developer/s/):
  base    https://register.fca.org.uk/services/V0.1/
  search  GET Search?q=<text>&type=firm&pgnp=<page>      -> {"Data": [...], "ResultInfo": {...}}
  firm    GET Firm/<FRN>, Firm/<FRN>/Permissions, Firm/<FRN>/Requirements, Firm/<FRN>/Individuals,
          Firm/<FRN>/Disciplinary, Firm/<FRN>/Names, Firm/<FRN>/Address
Auth: two headers, X-Auth-Email and X-Auth-Key, from a free developer account (a human step; see manual_setup).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N firms matching "private equity" with Firm + Permissions JSON
  limit=None -> search for each keyword in KEYWORDS, page through all results, save Firm, Permissions and
                Individuals JSON per FRN (resumable)
"""

import json
from pathlib import Path

from ofd import config, http

BASE = "https://register.fca.org.uk/services/V0.1"
KEYWORDS = [
    "private equity",
    "venture capital",
    "hedge fund",
    "capital partners",
    "asset management",
    "investment management",
    "fund managers",
    "alternative investment",
]
PARTS = ["", "/Permissions", "/Individuals"]


def _headers():
    email = config.require("FCA_API_EMAIL", "Email you registered at https://register.fca.org.uk/Developer/s/ (see manual_setup).")
    key = config.require("FCA_API_KEY", "API key shown in your FCA developer profile (see manual_setup).")
    return {"X-Auth-Email": email, "X-Auth-Key": key, "Content-Type": "application/json"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "firms").mkdir(parents=True, exist_ok=True)
    h = _headers()
    frns, seen = [], set()
    for q in KEYWORDS[:1] if limit is not None else KEYWORDS:
        page = 1
        while True:
            r = http.get_json(BASE + "/Search", params={"q": q, "type": "firm", "pgnp": page}, headers=h)
            data = r.get("Data") or []
            for item in data:
                frn = str(item.get("Reference Number") or item.get("FRN") or "")
                if frn and frn not in seen:
                    seen.add(frn)
                    frns.append(frn)
            info = r.get("ResultInfo") or {}
            if not data or not info.get("next") or (limit is not None and len(frns) >= limit):
                break
            page += 1
    if limit is not None:
        frns = frns[:limit]
    files = []
    for frn in frns:
        dest = out_dir / "firms" / (frn + ".json")
        if not dest.exists():
            bundle = {}
            for part in PARTS[:2] if limit is not None else PARTS:
                try:
                    bundle[part.strip("/") or "firm"] = http.get_json("%s/Firm/%s%s" % (BASE, frn, part), headers=h)
                except http.FetchError as e:
                    if e.status != 404:
                        raise
            dest.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
    return {"files": files[:60], "records": len(files), "notes": "%d firms" % len(files)}

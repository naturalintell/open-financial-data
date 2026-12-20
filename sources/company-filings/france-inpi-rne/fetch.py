"""Fetch france-inpi-rne: INPI Registre national des entreprises (RNE), formalities and annual accounts.

The RNE API (https://registre-national-entreprises.inpi.fr/api) needs a free data.inpi.fr account:
POST /api/sso/login {"username","password"} -> {"token"}; then Bearer-token calls
  GET /api/companies/diff?from=YYYY-MM-DD&to=YYYY-MM-DD&pageSize=100&page=N   companies changed in a window
  GET /api/companies/{siren}                                                    full formalities record
  GET /api/bilans?siren={siren}                                                 annual accounts filed (comptes annuels)
  GET /api/bilans/{id}                                                          structured accounts (liasse)
Endpoints are taken from INPI's technical documentation (formalites v2.5, comptes annuels v1.3), as mirrored in
the MIT-licensed kanta-inc/inpi-rne-php client, and have NOT been run here because they need credentials.
(The same data also exists as a nightly stock on INPI's SFTP for account holders.)

Credentials come from the environment (.env), never from code: INPI_RNE_USERNAME, INPI_RNE_PASSWORD.

Output: companies/YYYY-MM-DD.jsonl (changed companies) and bilans/<siren>.json

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N companies changed in the last 3 days plus their accounts index
  limit=None -> companies changed month by month from 2017-01-01 (resumable) and the accounts of each
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

BASE = "https://registre-national-entreprises.inpi.fr/api"


def _token():
    user = config.require("INPI_RNE_USERNAME", "Free account: https://data.inpi.fr/register then put INPI_RNE_USERNAME in .env")
    pw = config.require("INPI_RNE_PASSWORD", "Password of the same data.inpi.fr account, INPI_RNE_PASSWORD in .env")
    return http.get_json(BASE + "/sso/login", json_body={"username": user, "password": pw}, method="POST")["token"]


def _get(path, params, hdr):
    try:
        return http.get_json(BASE + path, params=params, headers=hdr)
    except http.FetchError as e:
        if e.status in (404, 204):
            return None
        raise


def _changed(a, b, hdr, cap):
    page, out = 1, []
    while len(out) < cap:
        rows = _get("/companies/diff", {"from": a.isoformat(), "to": b.isoformat(), "pageSize": 100, "page": page}, hdr)
        if not rows:
            break
        out += rows
        if len(rows) < 100:
            break
        page += 1
    return out[:cap]


def fetch(out_dir, limit=None):
    hdr = {"Authorization": "Bearer " + _token()}
    out_dir = Path(out_dir)
    (out_dir / "companies").mkdir(parents=True, exist_ok=True)
    (out_dir / "bilans").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    today = dt.date.today()
    windows = [(today - dt.timedelta(days=3), today)] if limit is not None else []
    if limit is None:
        d = dt.date(2017, 1, 1)
        while d < today:
            nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            windows.append((d, min(nxt, today)))
            d = nxt
    for a, b in windows:
        dest = out_dir / "companies" / ("%s.jsonl" % a.isoformat())
        if dest.exists() and limit is None:
            continue
        rows = _changed(a, b, hdr, limit - n if limit is not None else 10**9)
        with open(dest, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                siren = (r.get("company") or r).get("siren") or r.get("siren")
                if siren and not (out_dir / "bilans" / (siren + ".json")).exists():
                    idx = _get("/bilans", {"siren": siren}, hdr)
                    if idx:
                        (out_dir / "bilans" / (siren + ".json")).write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
                n += 1
        files.append(str(dest))
        if limit is not None and n >= limit:
            break
    return {"files": files[:20], "records": n, "notes": "%d changed companies" % n}

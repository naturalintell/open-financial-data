"""Fetch bcb-sgs: Banco Central do Brasil SGS (Sistema Gerenciador de Series Temporais), via the BCB open-data catalogue + SGS JSON API.

The CKAN catalogue at dadosabertos.bcb.gov.br lists ~3,580 SGS series (field codigo_sgs) with title, unit, periodicity, start.
Each series is then pulled from https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados (keyless JSON, daily series limited to 10-year windows).
Saved files:
  catalogue.jsonl           one line per catalogue dataset that has an SGS code (title, unit, periodicity, start, licence, notes)
  series/{code}.json        [{"data": "dd/mm/yyyy", "valor": "..."}, ...] full history (daily series stitched from 10-year windows)
  series/_failed.txt        series the API refused

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N series after sorting the policy-relevant ones first (Selic, IPCA, FX, credit), full history each
  limit=None -> every series, resumable (existing files are skipped)
"""

import datetime as dt
import json
import socket
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

CKAN = "https://dadosabertos.bcb.gov.br/api/3/action/package_search"
API = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.%s/dados"
PRIORITY = ["432", "11", "4390", "433", "1", "10813", "13522", "4189", "20542", "24363", "1207", "22707", "7326", "22099", "4380"]


def catalogue():
    rows, start = [], 0
    while True:
        r = http.get_json(CKAN, params={"rows": 1000, "start": start}, timeout=120)["result"]
        res = r["results"]
        rows.extend(res)
        start += 1000
        if start >= r["count"] or not res:
            break
    out = {}
    for x in rows:
        code = (x.get("codigo_sgs") or "").strip()
        if code.isdigit() and code not in out:
            out[code] = {
                "code": code,
                "title": x.get("title"),
                "unit": x.get("unidade_medida"),
                "periodicity": (x.get("periodicidade") or "").lower(),
                "start": x.get("inicio_periodo"),
                "end": x.get("fim_periodo"),
                "license": x.get("license_id"),
                "maintainer": x.get("maintainer"),
                "notes": (x.get("notes") or "")[:600],
                "ckan": x.get("name"),
            }
    return out


def _d(s):
    try:
        return dt.datetime.strptime(s, "%d-%m-%Y").date()
    except (TypeError, ValueError):
        return dt.date(1980, 1, 1)


def series(code, meta):
    today = dt.date.today()
    if meta.get("periodicity") == "diária":
        a = _d(meta.get("start"))
        data = []
        while a <= today:
            b = min(dt.date(a.year + 9, 12, 31), today)
            try:
                part = http.get_json(
                    API % code,
                    params={"formato": "json", "dataInicial": a.strftime("%d/%m/%Y"), "dataFinal": b.strftime("%d/%m/%Y")},
                    timeout=120,
                )
                data.extend(part)
            except http.FetchError as e:
                if e.status != 404:  # 404 = no observations in this window
                    raise
            a = b + dt.timedelta(days=1)
        return data
    return http.get_json(API % code, params={"formato": "json"}, timeout=120)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "series").mkdir(parents=True, exist_ok=True)
    cat = catalogue()
    if not cat:
        raise RuntimeError("catalogue empty (CKAN changed?)")
    (out_dir / "catalogue.jsonl").write_text("\n".join(json.dumps(v, ensure_ascii=False) for v in cat.values()) + "\n", encoding="utf-8")
    codes = sorted(cat, key=lambda c: (PRIORITY.index(c) if c in PRIORITY else 99, int(c)))
    if limit is not None:
        codes = codes[:limit]
    files, failed, n = [str(out_dir / "catalogue.jsonl")], [], 0
    for c in codes:
        dest = out_dir / "series" / (c + ".json")
        if not dest.exists():
            try:
                data = series(c, cat[c])
            except http.FetchError as e:
                failed.append("%s\t%s" % (c, str(e)[:160]))
                continue
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
        n += 1
    if failed:
        (out_dir / "series" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": n, "notes": "%d of %d catalogued series fetched (%d failed)" % (n, len(codes), len(failed))}

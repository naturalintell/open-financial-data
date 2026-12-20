"""Fetch brazil-stj-integras-decisoes: full texts of STJ decisions (Diario da Justica) from the STJ open-data CKAN portal.

Two CKAN datasets, one resource pair per publication day (textosYYYYMMDD.zip of .txt files + metadadosYYYYMMDD.json):
  integras-de-decisoes-terminativas-e-acordaos-2008-2020
  integras-de-decisoes-terminativas-e-acordaos-do-diario-da-justica   (2021 to date, updated daily)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent day-zips (plus the matching metadata JSON) from the 2021+ dataset
  limit=None -> every day-zip and metadata JSON of both datasets, resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

API = "https://dadosabertos.web.stj.jus.br/api/3/action/package_show?id="
DATASETS = [
    "integras-de-decisoes-terminativas-e-acordaos-do-diario-da-justica",
    "integras-de-decisoes-terminativas-e-acordaos-2008-2020",
]


def _day(r):
    m = re.search(r"(\d{8})", (r.get("name") or "") + " " + (r.get("url") or ""))
    return m.group(1) if m else None


def _resources(pkg):
    res = http.get_json(API + pkg)["result"]["resources"]
    days = {}
    for r in res:
        d = _day(r)
        fmt = (r.get("format") or "").upper()
        if not d or fmt not in ("ZIP", "JSON"):
            continue
        days.setdefault(d, {})["zip" if fmt == "ZIP" else "meta"] = r
    return days


def _dl(r, dest):
    if dest.exists() and dest.stat().st_size > 0:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    http.download(r["url"], dest)
    return True


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    pkgs = DATASETS[:1] if limit is not None else DATASETS
    for pkg in pkgs:
        days = _resources(pkg)
        for d in sorted(days, reverse=True):
            item = days[d]
            if "zip" not in item:
                continue
            if limit is not None and int(item["zip"].get("size") or 0) < 100000:
                continue  # skip near-empty recess days in the sample
            z = out_dir / "textos" / ("%s.zip" % d)
            _dl(item["zip"], z)
            files.append(str(z))
            if "meta" in item:
                m = out_dir / "metadados" / ("%s.json" % d)
                _dl(item["meta"], m)
                files.append(str(m))
            n += 1
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "%d day-zips (txt decisions) with metadata" % n}
    return {"files": files[:20], "records": n, "notes": "%d day-zips, both datasets" % n}

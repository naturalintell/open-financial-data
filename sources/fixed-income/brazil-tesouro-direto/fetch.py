"""Fetch brazil-tesouro-direto: Brazilian National Treasury "Tesouro Direto" open datasets (Tesouro Transparente CKAN).

Datasets found by CKAN package_search "tesouro direto": prices and rates of offered bonds
(precotaxatesourodireto.csv, daily since 2002), sales, redemptions, coupon payments, buy-backs,
maturities, stock (outstanding), investors, and per-year operations CSVs. The fetcher lists the
packages through the CKAN API and downloads every dataset file (CSV, or its ZIP for the big yearly files). The .gz
bundles that repeat the yearly files and the PDF metadata sheets are skipped; ODbL licence.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N resources as CSV, each cut at about 400 KB
  limit=None -> every resource in full, taking the ZIP where a yearly CSV also exists as ZIP (about 3.0 GB
                instead of 12.8 GB); resumable: finished files are skipped
"""

import json
import re
import time
import urllib.request
from pathlib import Path

from ofd import http

API = "https://www.tesourotransparente.gov.br/ckan/api/3/action/package_search"
SAMPLE_CAP = 400_000
ORDER = [
    "taxas-dos-titulos-ofertados-pelo-tesouro-direto",
    "vendas-do-tesouro-direto",
    "resgates-do-tesouro-direto",
    "estoque-do-tesouro-direto",
    "operacoes-do-tesouro-direto",
    "investidores-do-tesouro-direto",
]


def _resources(prefer_zip):
    """List (package, file name, url, size) per dataset file. The .gz bundles repeat the per-year files and are skipped.

    Large yearly CSVs (up to 1 GB) are also published as ZIPs about five times smaller; the server resets long
    transfers and cannot resume (HTTP 416 on Range), so with prefer_zip the ZIP is taken when one exists.
    """
    res = http.get_json(API, params={"q": "tesouro direto", "rows": 50})["result"]["results"]
    out = []
    for pkg in sorted(res, key=lambda p: (ORDER.index(p["name"]) if p["name"] in ORDER else 99, p["name"])):
        by_stem = {}
        for r in pkg.get("resources", []):
            fmt = (r.get("format") or "").upper()
            if fmt in ("CSV", "ZIP"):
                name = re.sub(r"[^A-Za-z0-9._-]", "_", r["url"].rsplit("/", 1)[-1])
                by_stem.setdefault(name.rsplit(".", 1)[0], {})[fmt] = (name, r["url"], int(r.get("size") or 0))
        for stem in sorted(by_stem):
            fm = by_stem[stem]
            pick = fm["ZIP"] if (prefer_zip and "ZIP" in fm) else fm.get("CSV") or fm.get("ZIP")
            out.append((pkg["name"], pick[0], pick[1], pick[2]))
    return out


def _download(url, dest, cap=None):
    """Stream url to dest. The server rejects Range requests (HTTP 416), so the cap is applied while reading."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": http.USER_AGENT, "Accept": "*/*"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(part, "wb") as fh:
                done = 0
                while True:
                    buf = r.read(1 << 17 if cap is None else min(1 << 17, cap - done))
                    if not buf:
                        break
                    fh.write(buf)
                    done += len(buf)
                    if cap is not None and done >= cap:
                        break
            break
        except (OSError, http.FetchError):  # connection resets happen on the larger files
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    part.replace(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _resources(prefer_zip=limit is None)
    (out_dir / "resources.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    if limit is not None:
        items = items[:limit]
    files, lines = [str(out_dir / "resources.json")], 0
    for pkg, name, url, _size in items:
        dest = out_dir / pkg / name
        if not dest.exists():
            _download(url, dest, SAMPLE_CAP if limit is not None else None)
        files.append(str(dest))
        if dest.suffix.lower() == ".csv":
            lines += sum(1 for _ in open(dest, "rb"))
    return {"files": files, "records": lines, "notes": "%d resources; records = CSV lines (sample files are truncated)" % len(items)}

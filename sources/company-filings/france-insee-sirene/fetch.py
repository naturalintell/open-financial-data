"""Fetch france-insee-sirene: INSEE Sirene register (every French legal unit and establishment).

The monthly stock files are listed on data.gouv.fr (dataset
base-sirene-des-entreprises-et-de-leurs-etablissements-siren-siret): StockUniteLegale (legal units),
StockEtablissement (establishments), the two Historique files (field-level history) and succession links,
each as zip-of-CSV (the parquet variants are skipped; same content).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the StockUniteLegale CSV streamed out of the remote zip
  limit=None -> all stock zips listed (about 6.5 GB; resumable, existing files skipped)
"""

import io
from pathlib import Path

from ofd import http

API = "https://www.data.gouv.fr/api/1/datasets/base-sirene-des-entreprises-et-de-leurs-etablissements-siren-siret/"


def _stock_zips():
    d = http.get_json(API)
    out = {}
    for r in d.get("resources", []):
        title = r.get("title", "")
        if r.get("format") == "zip" and "Stock" in title and "Doublons" not in title:
            key = title.split("Fichier ")[1].split(" - ")[0].strip()
            out[key] = r["url"]
    if "StockUniteLegale" not in out:
        raise http.FetchError("StockUniteLegale zip not found in data.gouv.fr dataset listing")
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = _stock_zips()
    if limit is None:
        files = []
        for name, url in zips.items():
            dest = out_dir / (name + ".zip")
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
        return {"files": files, "records": None, "notes": "%d stock zips" % len(files)}
    z = http.open_remote_zip(zips["StockUniteLegale"])
    member = z.namelist()[0]
    dest = out_dir / "StockUniteLegale.sample.csv"
    n = 0
    with z.open(member) as src, open(dest, "w", encoding="utf-8", newline="") as fh:
        for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
            fh.write(line)
            if i > 0:
                n += 1
            if n >= limit:
                break
    info = z.getinfo(member)
    return {"files": [str(dest)], "records": n, "notes": "first %d legal units; full CSV is %d bytes" % (n, info.file_size)}

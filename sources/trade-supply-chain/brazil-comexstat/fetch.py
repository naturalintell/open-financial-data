"""Fetch brazil-comexstat: Brazil Comex Stat foreign trade microdata (MDIC / Secex), NCM 8-digit by country, state, mode, month.

Bulk csv files (semicolon separated, keyless) listed on
https://www.gov.br/mdic/pt-br/assuntos/comercio-exterior/estatisticas/base-de-dados-bruta :
  https://balanca.mdic.gov.br/balanca/bd/comexstat-bd/ncm/{EXP,IMP}_<YYYY>.csv      by NCM (HS8) x country x UF x via x URF x month
  https://balanca.mdic.gov.br/balanca/bd/comexstat-bd/mun/{EXP,IMP}_<YYYY>_MUN.csv  by HS4 x country x municipality x month
  https://balanca.mdic.gov.br/balanca/bd/tabelas/*.csv                              code tables (NCM, PAIS, UF, VIA, URF, NCM_SH, ...)
(The old host balanca.economia.gov.br has a broken certificate chain and is not used.)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the code tables whole, and the first N rows of EXP_<latest year>.csv and IMP_<latest year>.csv
                (partial download cut at a line boundary)
  limit=None -> every yearly csv from 1997 (plus NBM-nomenclature files 1989-1996) to the latest, both flows and both grains, plus the code tables; resumable.
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://balanca.mdic.gov.br/balanca/bd/"
TABLES = [
    "NCM",
    "NCM_SH",
    "PAIS",
    "PAIS_BLOCO",
    "UF",
    "UF_MUN",
    "VIA",
    "URF",
    "NCM_UNIDADE",
    "NCM_CUCI",
    "NCM_ISIC",
    "NCM_FAT_AGREG",
    "ISIC_CUCI",
]
FIRST_YEAR = 1997
NBM_YEARS = range(1989, 1997)  # pre-NCM history on the Brazilian NBM nomenclature (~0.3 GB for 1989-1996)


def _yearly(year):
    for flow in ("EXP", "IMP"):
        yield "comexstat-bd/ncm/%s_%d.csv" % (flow, year)
        yield "comexstat-bd/mun/%s_%d_MUN.csv" % (flow, year)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for t in TABLES:
        dest = out_dir / "tabelas" / (t + ".csv")
        dest.parent.mkdir(exist_ok=True)
        try:
            dest.write_bytes(http.get(BASE + "tabelas/%s.csv" % t).content)
        except http.FetchError as e:
            if e.status != 404:
                raise
            continue
        files.append(str(dest))
    year = dt.date.today().year
    if limit is not None:
        for flow in ("EXP", "IMP"):
            for y in (year, year - 1):  # the current year may not be published yet
                url = BASE + "comexstat-bd/ncm/%s_%d.csv" % (flow, y)
                try:
                    raw = http.get(url, max_bytes=limit * 80 + 4000).content
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
                raw = raw[: raw.rfind(b"\n") + 1]
                dest = out_dir / ("sample_%s_%d.csv" % (flow, y))
                dest.write_bytes(raw)
                files.append(str(dest))
                records += raw.count(b"\n") - 1
                break
        return {"files": files, "records": records, "notes": "partial yearly files plus code tables"}
    for y in range(year, FIRST_YEAR - 1, -1):
        for rel in _yearly(y):
            dest = out_dir / rel.replace("/", "_")
            if dest.exists():
                files.append(str(dest))
                continue
            try:
                http.download(BASE + rel, dest)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            files.append(str(dest))
    for y in NBM_YEARS:
        for flow in ("EXP", "IMP"):
            rel = "comexstat-bd/nbm/%s_%d_NBM.csv" % (flow, y)
            dest = out_dir / rel.replace("/", "_")
            if not dest.exists():
                try:
                    http.download(BASE + rel, dest)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
            files.append(str(dest))
    return {"files": files[:40], "records": records, "notes": "%d files" % len(files)}

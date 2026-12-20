"""Fetch mexico-inegi-enigh: INEGI ENIGH (Encuesta Nacional de Ingresos y Gastos de los Hogares), Mexico's household income and expenditure survey.

https://www.inegi.org.mx/contenidos/programas/enigh/nc/{year}/microdatos/enigh{year}_ns_{table}_csv.zip  for the biennial editions 2016, 2018, 2020, 2022, 2024.
Tables: concentradohogar (household income/expenditure summary), hogares, poblacion (persons), ingresos (income lines), trabajos, gastoshogar (expenditure lines),
gastospersona, gastotarjetas, erogaciones, noagro, agro, viviendas. Each zip holds one csv.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N rows of concentradohogar.csv for the newest edition, read through Range requests from the remote zip
  limit=None -> all tables of all editions (about 0.6 GB of zips), resumable. A year or table that does not exist returns an HTML page and is skipped.
"""

from pathlib import Path

from ofd import http

URL = "https://www.inegi.org.mx/contenidos/programas/enigh/nc/%d/microdatos/enigh%d_ns_%s_csv.zip"
YEARS = [2024, 2022, 2020, 2018, 2016]
TABLES = [
    "concentradohogar",
    "hogares",
    "poblacion",
    "ingresos",
    "trabajos",
    "gastoshogar",
    "gastospersona",
    "gastotarjetas",
    "erogaciones",
    "noagro",
    "agro",
    "viviendas",
]


def _is_zip(url):
    return http.get(url, max_bytes=8).content[:2] == b"PK"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        for year in YEARS:
            url = URL % (year, year, "concentradohogar")
            if _is_zip(url):
                break
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        with z.open(member) as fh:
            lines = [fh.readline() for _ in range(limit + 1)]
        dest = out_dir / ("enigh%d_concentradohogar_head.csv" % year)
        dest.write_bytes(b"".join(lines))
        return {"files": [str(dest)], "records": len(lines) - 1, "notes": "%s (%d bytes uncompressed)" % (url, z.getinfo(member).file_size)}
    for year in YEARS:
        for table in TABLES:
            url = URL % (year, year, table)
            dest = out_dir / str(year) / ("enigh%d_ns_%s_csv.zip" % (year, table))
            if not dest.exists():
                if not _is_zip(url):
                    continue
                http.download(url, dest)
            files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d zips downloaded; each holds one csv" % len(files)}

"""Fetch brazil-camara-dados-abertos: Brazil's Chamber of Deputies open data - bills, roll calls and per-deputy votes, events.

Static yearly CSV files from https://dadosabertos.camara.leg.br/arquivos/<family>/csv/<family>-<year>.csv:
  proposicoes (+Autores, Temas)             every bill / motion filed: type, number, ementa (summary), keywords, status, authors
  votacoes, votacoesVotos, votacoesProposicoes
                                            every floor vote, how each deputy voted, which bills it touched, party orientation
  eventos, eventosPresencaDeputados         committee and plenary sessions with agenda and attendance
  deputados.csv                             deputies (single file)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N KiB of each family for the newest year that exists (HTTP Range)
  limit=None -> every family for every year it exists (404 = year not published), resumable
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://dadosabertos.camara.leg.br/arquivos/"
FAMILIES = [
    "proposicoes",
    "proposicoesAutores",
    "proposicoesTemas",
    "votacoes",
    "votacoesVotos",
    "votacoesProposicoes",
    "eventos",
    "eventosPresencaDeputados",
]
FIRST_YEAR = 1934


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is None or limit:
        dest = out_dir / "deputados.csv"
        if limit is None:
            if not dest.exists():
                http.download(BASE + "deputados/csv/deputados.csv", dest)
        else:
            dest.write_bytes(http.get(BASE + "deputados/csv/deputados.csv", max_bytes=limit * 1024).content)
        files.append(str(dest))
    this_year = dt.date.today().year
    for fam in FAMILIES:
        for year in range(this_year, (this_year - 3 if limit is not None else FIRST_YEAR) - 1, -1):
            url = "%s%s/csv/%s-%d.csv" % (BASE, fam, fam, year)
            dest = out_dir / fam / ("%s-%d.csv" % (fam, year))
            try:
                if limit is None:
                    if not dest.exists():
                        http.download(url, dest)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    raw = http.get(url, max_bytes=limit * 1024).content
                    if b"\n" in raw and len(raw) >= limit * 1024:
                        raw = raw[: raw.rindex(b"\n") + 1]
                    dest.write_bytes(raw)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue  # year not published for this family
                raise
            n += 1
            files.append(str(dest))
            if limit is not None:
                break  # sample: newest year only
    return {"files": files[:20], "records": n, "notes": "%d yearly files" % n}

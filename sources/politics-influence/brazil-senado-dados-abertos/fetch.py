"""Fetch brazil-senado-dados-abertos: Brazil's Federal Senate open data (legis.senado.leg.br/dadosabertos + adm.senado.gov.br).

  /processo?ano=YYYY                           every bill / motion (processo, successor of the deprecated /materia/pesquisa) of a year
  /votacao?dataInicio=YYYY-MM-DD&dataFim=...   nominal floor votes (each senator's vote) for a whole year (the deprecated
                                               /plenario/lista/votacao silently truncates windows over ~30 days)
  /senador/lista/legislatura/N.json            senators per legislature (N = 1..57), with party and state
  adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/YYYY   CEAPS expense reimbursements per senator

fetch(out_dir, limit=None)
  limit=N    -> sample mode: one old year of each family (processo 2000, votes 2013, legislature 56, CEAPS 2012)
  limit=None -> all years/legislatures; one JSON file each; resumable (existing files skipped, except the current year)
"""

import datetime as dt
import time
from pathlib import Path

from ofd import http

API = "https://legis.senado.leg.br/dadosabertos/"
CEAPS = "https://adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/%d"
HDR = {"Accept": "application/json"}


def _save(url, dest, files, refresh=False):
    if dest.exists() and not refresh:
        files.append(str(dest))
        return 0
    data = None
    for attempt in range(4):  # the server sometimes cuts large responses short (IncompleteRead)
        try:
            data = http.get(url, headers=HDR, timeout=300).content
            break
        except http.FetchError as e:
            if e.status in (400, 404):
                return 0
            raise
        except Exception:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    files.append(str(dest))
    return 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this = dt.date.today().year
    files, n = [], 0
    if limit is None:
        mat_years, vote_years, legs, ceaps = range(1900, this + 1), range(1999, this + 1), range(1, 58), range(2008, this + 1)
    else:
        mat_years, vote_years, legs, ceaps = [2000], [2013], [56], [2012]
    for y in mat_years:
        n += _save(API + "processo?ano=%d" % y, out_dir / "processo" / ("%d.json" % y), files, y == this)
    for y in vote_years:
        n += _save(API + "votacao?dataInicio=%d-01-01&dataFim=%d-12-31" % (y, y), out_dir / "votacao" / ("%d.json" % y), files, y == this)
    for g in legs:
        n += _save(API + "senador/lista/legislatura/%d.json" % g, out_dir / "senador" / ("leg_%d.json" % g), files)
    for y in ceaps:
        n += _save(CEAPS % y, out_dir / "ceaps" / ("%d.json" % y), files, y == this)
    return {"files": files, "records": n, "notes": "records = JSON files written; each holds many rows"}

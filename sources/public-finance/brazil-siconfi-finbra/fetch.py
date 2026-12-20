"""Fetch brazil-siconfi-finbra: SICONFI / FINBRA, accounts of every Brazilian state and municipality.

Brazilian National Treasury (STN) SICONFI open-data API, keyless (apidatalake.tesouro.gov.br/ords/siconfi/tt):
  /entes                            the ~5,600 reporting entities (IBGE code, UF, population, CNPJ)
  /dca?an_exercicio&no_anexo&id_ente   Declaracao de Contas Anuais (annual accounts, the successor of FINBRA):
        annexes I-AB (balance sheet assets/liabilities), I-C (revenue), I-D (expenses by function), I-E, I-F, I-G, I-HI
One request returns every line of one annex for one entity-year (a few hundred rows).
Not fetched here (same API, other endpoints): /rreo (bimonthly budget execution), /rgf (fiscal responsibility
reports), /msc_* (monthly accounting matrices), /extrato_entregas (filing status).

  limit=N    -> sample mode: N entities spread evenly over the entity list (so big and small), year 2023, all 7 annexes
  limit=None -> every entity, every year from 2014 to the latest, all 7 annexes; one JSONL file per entity-year,
                resumable (existing files skipped). About 470,000 requests.
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/"
ANEXOS = ["DCA-Anexo I-AB", "DCA-Anexo I-C", "DCA-Anexo I-D", "DCA-Anexo I-E", "DCA-Anexo I-F", "DCA-Anexo I-G", "DCA-Anexo I-HI"]
FIRST_YEAR = 2014  # the DCA API returns no rows for 2013 (checked all 7 annexes)
SAMPLE_YEAR = 2023


def _entity_year(ente, year, dest):
    rows = []
    for anexo in ANEXOS:
        offset = 0
        while True:
            r = http.get_json(BASE + "dca", params={"an_exercicio": year, "no_anexo": anexo, "id_ente": ente["cod_ibge"], "offset": offset})
            rows += r.get("items", [])
            if not r.get("hasMore"):
                break
            offset += r.get("limit") or len(r["items"]) or 5000
    with open(dest, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    entes = http.get_json(BASE + "entes")["items"]
    ep = out_dir / "entes.json"
    ep.write_text(json.dumps(entes, ensure_ascii=False), encoding="utf-8")
    files, records = [str(ep)], 0
    if limit is not None:
        step = max(1, len(entes) // limit)
        work = [(e, SAMPLE_YEAR) for e in entes[::step][:limit]]
    else:
        last = max(e["exercicio"] for e in entes) - 1  # the current year is not yet reported
        work = [(e, y) for y in range(last, FIRST_YEAR - 1, -1) for e in entes]
    for e, y in work:
        dest = out_dir / "dca" / str(y) / ("%s.jsonl" % e["cod_ibge"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        records += _entity_year(e, y, dest)
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d entity-year files; %d annex rows this run" % (len(files) - 1, records)}

"""Fetch brazil-compras-gov-contratacoes: Compras.gov.br open-data API, public purchases under Law 14.133/2021 (PNCP).

Keyless REST API of the Brazilian federal procurement system (https://dadosabertos.compras.gov.br, docs at /swagger-ui):
  /modulo-contratacoes/1_consultarContratacoes_PNCP_14133   one record per purchase (organ, unit, UF, municipality,
                                                            modality, legal basis, object text, estimated and
                                                            homologated values, dates), filter by publication date
                                                            and modality code (required)
  /modulo-contratacoes/2_consultarItensContratacoes_PNCP_14133   one record per purchase item (description, catalogue
                                                            code, unit, quantity, unit price, winning supplier CNPJ
                                                            and name), filter by inclusion date and modality
Modalities with data in practice: 3 (concorrencia), 5 (pregao), 6 (dispensa), 7 (inexigibilidade) plus a few more; the
fetcher queries codes 1..14 and skips the empty ones. Pages of up to 500 rows, one JSONL file per month-modality-kind.

  limit=N    -> sample mode: one page of N rows (max 500) for purchases and for items, January 2025, modality 6
  limit=None -> every month from 2021-04 to the current month, every modality, both kinds, all pages (very many
                requests, resumable by month-modality file)
"""

import datetime
import json
from pathlib import Path

from ofd import http

BASE = "https://dadosabertos.compras.gov.br/modulo-contratacoes/"
KINDS = {
    "contratacoes": ("1_consultarContratacoes_PNCP_14133", "dataPublicacaoPncpInicial", "dataPublicacaoPncpFinal"),
    "itens": ("2_consultarItensContratacoes_PNCP_14133", "dataInclusaoPncpInicial", "dataInclusaoPncpFinal"),
}
MODALITIES = range(1, 15)
PAGE = 500


def _month_range(y, m):
    first = datetime.date(y, m, 1)
    last = datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)
    return first.isoformat(), last.isoformat()


def _query(kind, y, m, mod, page, size):
    path, lo, hi = KINDS[kind]
    a, b = _month_range(y, m)
    return http.get_json(BASE + path, params={"pagina": page, "tamanhoPagina": size, lo: a, hi: b, "codigoModalidade": mod}, timeout=120)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    if limit is not None:
        for kind in KINDS:
            r = _query(kind, 2025, 1, 6, 1, min(limit, PAGE))
            dest = out_dir / ("%s-2025-01-mod6-sample.jsonl" % kind)
            with open(dest, "w", encoding="utf-8") as fh:
                for row in r.get("resultado", []):
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            records += len(r.get("resultado", []))
            files.append(str(dest))
        return {"files": files, "records": records, "notes": "one page per kind; total purchases that month and modality: see test notes"}
    today = datetime.date.today()
    months = [
        (y, m) for y in range(2021, today.year + 1) for m in range(1, 13) if (y, m) >= (2021, 4) and (y, m) <= (today.year, today.month)
    ]
    for y, m in months:
        for kind in KINDS:
            for mod in MODALITIES:
                dest = out_dir / kind / ("%04d-%02d-mod%d.jsonl" % (y, m, mod))
                if dest.exists():
                    files.append(str(dest))
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                page, n = 1, 0
                tmp = dest.with_name(dest.name + ".part")
                with open(tmp, "w", encoding="utf-8") as fh:
                    while True:
                        try:
                            r = _query(kind, y, m, mod, page, PAGE)
                        except http.FetchError as e:
                            if e.status == 404:  # no rows for this combination
                                break
                            raise
                        for row in r.get("resultado", []):
                            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                        n += len(r.get("resultado", []))
                        if page >= (r.get("totalPaginas") or 0):
                            break
                        page += 1
                tmp.replace(dest)
                records += n
                files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d month-modality-kind files" % len(files)}

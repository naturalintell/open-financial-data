"""Fetch brazil-bcb-focus-expectations: Banco Central do Brasil Focus market-expectations survey (Olinda OData).

Service: https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/<EntitySet>?$format=json&$top=N&$skip=K
Entity sets hold daily statistics (mean, median, std dev, min, max, respondents) of survey forecasts for IPCA, GDP,
Selic, FX, fiscal and external variables, by horizon (annual, monthly, quarterly, 12/24-month inflation, Selic by
Copom meeting) plus Top-5 forecasters. $count is blocked (403) so paging runs until an empty page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of each of the first 4 entity sets (newest first)
  limit=None -> every entity set paged in 100k-row pages to .jsonl; resumable per set
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
SETS = [
    "ExpectativasMercadoAnuais",
    "ExpectativaMercadoMensais",
    "ExpectativasMercadoSelic",
    "ExpectativasMercadoTrimestrais",
    "ExpectativasMercadoInflacao12Meses",
    "ExpectativasMercadoInflacao24Meses",
    "ExpectativasMercadoTop5Anuais",
    "ExpectativasMercadoTop5Mensais",
    "ExpectativaMercadoTop5Trimestral",
    "ExpectativasMercadoTop5Selic",
    "ExpectativasMercadoTop5Inflacao12Meses",
    "ExpectativasMercadoTop5Inflacao24Meses",
    "DatasReferencia",
]
PAGE = 100000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for name in SETS[:4] if limit is not None else SETS:
        dest = out_dir / (name + ".jsonl")
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        skip, got = 0, 0
        tmp = dest.with_suffix(".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            while True:
                size = PAGE if limit is None else min(PAGE, limit - got)
                if size <= 0:
                    break
                url = "%s%s?$format=json&$top=%d&$skip=%d" % (BASE, name, size, skip)
                if name != "DatasReferencia":
                    url += "&$orderby=Data%20desc"  # literal %20: the service rejects '+'
                rows = http.get_json(url, timeout=180).get("value") or []
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                got += len(rows)
                skip += len(rows)
                if len(rows) < size:
                    break
        tmp.rename(dest)
        files.append(str(dest))
        n += got
    return {"files": files, "records": n, "notes": "entity sets paged until empty ($count is blocked)"}

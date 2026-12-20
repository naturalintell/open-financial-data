"""Fetch brazil-bcb-ifdata: Banco Central do Brasil IF.data (selected financial data of every supervised institution).

Quarterly reports (since 2000) for each prudential conglomerate, financial conglomerate and individual institution:
summary, assets, liabilities, income statement, capital, segmentation, and the active credit portfolio broken down by
indexer, risk level, region, number of clients, individual (PF) product and maturity, corporate (PJ) sector (CNAE),
product, and borrower size, plus FX activity. One record is institution x report x account x quarter.

Documented OData service (Olinda): https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/documentacao
  ListaDeRelatorio()                                    -> the 16 report numbers
  IfDataCadastro(AnoMes=YYYYMM)                         -> institution register for the quarter
  IfDataValores(AnoMes, TipoInstituicao 1|2|3, Relatorio) -> values in long format

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the register plus N reports (default order: newest quarter, TipoInstituicao 1)
  limit=None -> every quarter 2000Q1..latest x 3 institution types x 16 reports (CSV per combination, resumable)
"""

import datetime as dt
import json
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/"
FIRST = (2000, 3)


def _url(fn, args, extra):
    q = "&".join("%s=%s" % (k, urllib.parse.quote(str(v), safe="'/")) for k, v in extra.items())
    return "%s%s(%s)?%s" % (BASE, fn, ",".join("%s=%s" % kv for kv in args), q)


def _quarters_newest_first():
    today = dt.date.today()
    y, m = today.year, (today.month - 1) // 3 * 3
    if m == 0:
        y, m = y - 1, 12
    while (y, m) >= FIRST:
        yield y * 100 + m
        m -= 3
        if m == 0:
            y, m = y - 1, 12


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    reports = http.get_json(BASE + "ListaDeRelatorio()?$format=json", timeout=120)["value"]
    (out_dir / "reports.json").write_text(json.dumps(reports, ensure_ascii=False))
    files, n, got = [str(out_dir / "reports.json")], 0, 0
    failures = 0
    for ym in _quarters_newest_first():
        try:
            reg = http.get(_url("IfDataCadastro", [("AnoMes", ym)], {"$format": "text/csv"}), timeout=120, retries=1)
            failures = 0
        except http.FetchError as e:
            failures += 1
            # the newest quarter may not be published yet, but several failures in a row mean the service is down
            if failures >= 3:
                raise http.FetchError(
                    "IF.data OData service is failing (last: %s); data functions returned errors for %d quarters in a row" % (e, failures),
                    getattr(e, "status", 0),
                    BASE,
                )
            continue
        if not reg.content.strip():
            continue
        dest = out_dir / ("cadastro_%d.csv" % ym)
        dest.write_bytes(reg.content)
        files.append(str(dest))
        for tipo in (1, 2, 3):
            for rep in reports:
                if limit and got >= limit:
                    return {"files": files, "records": n, "notes": "sample: %d report files" % got}
                dest = out_dir / ("valores_%d_t%d_r%s.csv" % (ym, tipo, rep["NumeroRelatorio"]))
                if dest.exists() and dest.stat().st_size:
                    files.append(str(dest))
                    continue
                url = _url(
                    "IfDataValores",
                    [("AnoMes", ym), ("TipoInstituicao", tipo), ("Relatorio", "'%s'" % rep["NumeroRelatorio"])],
                    {"$format": "text/csv"},
                )
                r = http.get(url, timeout=600, retries=2)
                dest.write_bytes(r.content)
                n += max(r.content.count(b"\n") - 1, 0)
                got += 1
                files.append(str(dest))
        if limit and got >= limit:
            break
    return {"files": files[:25], "records": n, "notes": "%d report files" % got}

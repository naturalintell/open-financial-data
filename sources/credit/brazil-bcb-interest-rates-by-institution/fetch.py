"""Fetch brazil-bcb-interest-rates-by-institution: Banco Central do Brasil "Taxas de juros" (taxaJuros v2, Olinda OData).

For every credit modality (personal loan, payroll loan, overdraft, revolving card credit, vehicle finance, working
capital, mortgage ...) the BCB publishes the average interest rate each financial institution charged, ranked, per
5-business-day window (daily-type modalities, from 2012) or per month (monthly-type modalities). One record is
institution x modality x period.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent periods listed by ConsultaDatas (one request each)
  limit=None -> every period since 2012 (~3,900 requests, ~1 GB of JSON lines), resumable (existing files are skipped)
"""

import json
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://olinda.bcb.gov.br/olinda/servico/taxaJuros/versao/v2/odata/"


def _get(entity, params):
    q = "&".join("%s=%s" % (k, urllib.parse.quote(v, safe="'")) for k, v in params.items())
    return http.get_json(BASE + entity + "?" + q, timeout=120)["value"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dates = _get("ConsultaDatas", {"$format": "json"})
    (out_dir / "ConsultaDatas.json").write_text(json.dumps(dates))
    params = _get("ParametrosConsulta", {"$format": "json"})
    (out_dir / "ParametrosConsulta.json").write_text(json.dumps(params))
    files = [str(out_dir / "ConsultaDatas.json"), str(out_dir / "ParametrosConsulta.json")]
    periods = sorted({(d["inicioPeriodo"], d["fimPeriodo"]) for d in dates}, reverse=True)
    if limit:
        periods = periods[:limit]
    rows = n = 0
    for ini, fim in periods:
        dest = out_dir / ("rates_%s_%s.jsonl" % (ini, fim))
        if dest.exists() and dest.stat().st_size:
            files.append(str(dest))
            continue
        flt = "InicioPeriodo eq '%s' and FimPeriodo eq '%s'" % (ini, fim)
        vals = _get("ConsultaUnificada", {"$format": "json", "$filter": flt})
        with open(dest, "w", encoding="utf-8") as fh:
            for v in vals:
                fh.write(json.dumps(v, ensure_ascii=False) + "\n")
        rows += len(vals)
        n += 1
        files.append(str(dest))
    return {
        "files": files[:25],
        "records": rows,
        "notes": "%d period files fetched of %d periods listed (%d modalities in ParametrosConsulta)" % (n, len(periods), len(params)),
    }

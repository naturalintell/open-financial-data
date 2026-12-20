"""Fetch bcb-pix-statistics: Banco Central do Brasil Pix open data (Olinda OData service Pix_DadosAbertos).

One JSON-lines file per dataset, paged with $top/$skip:
  EstatisticasTransacoesPix   monthly Pix transactions by payer/receiver type, region, age, initiation, purpose
  TransacoesPixPorMunicipio   monthly Pix value and count per Brazilian municipality (IBGE code)
  CnaePorteRecebedor          Pix receipts by business size and CNAE section
  EstatisticasFraudesPix      monthly fraud contestations and MED refund statistics
  ChavesPix                   Pix keys registered per participant institution (ISPB), by key type
  PixUsuariosCadastradosDICT  registered users in the DICT directory

The function "parameter" (Database/Data) is the FIRST period returned (data from that month onward), and $skip is
not supported, so each dataset is pulled one month at a time with $filter on the month column, with the
parameter fixed at the launch month so that every month is reachable.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent months of every dataset
  limit=None -> every month since Pix launched (2020-11), resumable: existing month files are skipped
"""

import calendar
import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://olinda.bcb.gov.br/olinda/servico/Pix_DadosAbertos/versao/v1/odata/"
# name, function path, URL parameter, filter template ({ym} = YYYYMM, {day} = YYYY-MM-DD month end)
MONTHLY = [
    ("EstatisticasTransacoesPix", "EstatisticasTransacoesPix(Database=@Database)", "@Database=%27202011%27", "AnoMes eq {ym}"),
    ("TransacoesPixPorMunicipio", "TransacoesPixPorMunicipio(DataBase=@DataBase)", "@DataBase=%27202011%27", "AnoMes eq {ym}"),
    ("CnaePorteRecebedor", "CnaePorteRecebedor(Database=@Database)", "@Database=%27202011%27", "AnoMes eq {ym}"),
    ("EstatisticasFraudesPix", "EstatisticasFraudesPix(Database=@Database)", "@Database=%27202011%27", "AnoMes eq {ym}"),
    ("ChavesPix", "ChavesPix(Data=@Data)", "@Data=%272020-11-30%27", "Data eq {day}"),
]
FIRST = (2020, 11)


def _months():
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= FIRST:
        yield y, m
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def _rows(path, param, flt):
    url = "%s%s?%s&$filter=%s&$top=1000000&$format=json" % (BASE, path, param, flt.replace(" ", "%20"))
    return http.get_json(url, timeout=300).get("value") or []


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    months = list(_months())
    if limit is not None:
        months = months[: max(limit, 1) + 1]  # the newest month is often still empty
    for name, path, param, tmpl in MONTHLY:
        d = out_dir / name
        d.mkdir(exist_ok=True)
        got = 0
        for y, m in months:
            if limit is not None and got >= limit:
                break
            dest = d / ("%s_%04d%02d.jsonl" % (name, y, m))
            if dest.exists():
                files.append(str(dest))
                got += 1
                continue
            day = "%04d-%02d-%02d" % (y, m, calendar.monthrange(y, m)[1])
            rows = _rows(path, param, tmpl.format(ym="%04d%02d" % (y, m), day=day))
            if not rows:
                continue
            tmp = dest.with_name(dest.name + ".part")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            tmp.replace(dest)  # atomic, so an interrupted run never leaves a truncated month that resume would skip
            files.append(str(dest))
            total += len(rows)
            got += 1
    users = out_dir / "PixUsuariosCadastradosDICT.jsonl"
    rows = http.get_json(BASE + "PixUsuariosCadastradosDICT?$format=json&$top=100000").get("value") or []
    users.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files.append(str(users))
    total += len(rows)
    return {"files": files, "records": total, "notes": "5 monthly Olinda datasets plus the DICT user counts"}

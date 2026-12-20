"""Fetch bcb-payment-means-and-spi-statistics: Banco Central do Brasil payment instrument, card market and SPI statistics.

Two Olinda OData services, one request per table (the function parameter is the first period returned, so the
earliest period is passed to get everything; $filter and $skip are not supported on these functions):

MPV_DadosAbertos (Estatisticas de Meios de Pagamento)
  MeiosdePagamentosMensalDA / TrimestralDA  Pix, TED, DOC, boleto, cheque, cards, direct debit: counts and values
  INTERCAMDA   interchange fees (weighted) and volumes by card product, scheme, capture method, instalments
  DESCONTODA   merchant discount rates (MDR) and volumes
  Quantidadeetransacoesdecartoes, PORTADORDA, EstabCredTransDA, INFRTERMDA, INFRESTADA, ESTATATMDA, TRANSOPADA, OPEINTRADA
SPI (instant payment system settlement)
  PixLiquidadosAtual, PixLiquidadosIntradia, PixRemuneracaoContaPI, PixDisponibilidadeSPI, PixInterrupcaoSPI(Eventos)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of every table ($top=N)
  limit=None -> every row of every table
"""

import json
from pathlib import Path

from ofd import http

MPV = "https://olinda.bcb.gov.br/olinda/servico/MPV_DadosAbertos/versao/v1/odata/"
SPI = "https://olinda.bcb.gov.br/olinda/servico/SPI/versao/v1/odata/"
QUARTERLY = [
    "INTERCAMDA",
    "DESCONTODA",
    "Quantidadeetransacoesdecartoes",
    "PORTADORDA",
    "EstabCredTransDA",
    "INFRTERMDA",
    "INFRESTADA",
    "ESTATATMDA",
    "TRANSOPADA",
    "OPEINTRADA",
    "MeiosdePagamentosTrimestralDA",
]
SPI_SETS = [
    "PixLiquidadosAtual",
    "PixLiquidadosIntradia",
    "PixRemuneracaoContaPI",
    "PixDisponibilidadeSPI",
    "PixInterrupcaoSPI",
    "PixInterrupcaoSPIEventos",
]


def _save(url, dest, limit):
    # Olinda rejects percent-encoded "@" and "$" and quotes, so the query string is written out by hand
    top = 10000000 if limit is None else limit
    if dest.exists() and limit is None:
        return 0
    rows = http.get_json(url.replace("{top}", str(top)), timeout=600).get("value") or []
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(dest)
    return len(rows)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name in QUARTERLY:
        dest = out_dir / ("mpv_%s.jsonl" % name)
        total += _save("%s%s(trimestre=@trimestre)?@trimestre=%%2720001%%27&$top={top}&$format=json" % (MPV, name), dest, limit)
        files.append(str(dest))
    dest = out_dir / "mpv_MeiosdePagamentosMensalDA.jsonl"
    total += _save("%sMeiosdePagamentosMensalDA(AnoMes=@AnoMes)?@AnoMes=%%27200001%%27&$top={top}&$format=json" % MPV, dest, limit)
    files.append(str(dest))
    for name in SPI_SETS:
        dest = out_dir / ("spi_%s.jsonl" % name)
        total += _save("%s%s?$top={top}&$format=json" % (SPI, name), dest, limit)
        files.append(str(dest))
    return {"files": files, "records": total, "notes": "12 MPV tables and 6 SPI tables; whole tables in one request each"}

"""Fetch brazil-portal-transparencia: Portal da Transparencia (CGU) federal spending bulk downloads.

The portal's download-de-dados pages 302-redirect to static zips on dadosabertos-download.cgu.gov.br
(no key; the separate REST API needs a registered key and is not used):
  despesas-execucao/YYYYMM_Despesas.zip       monthly budget execution (commitment, liquidation, payment by item)
  licitacoes/YYYYMM_Licitacoes.zip            monthly procurement processes, items, participants, contracts
  compras/YYYYMM_Compras.zip                  monthly direct purchases and contracts (Compras)
  orcamento-despesa/YYYY_OrcamentoDespesa.zip yearly budget law by programme and action
  emendas-parlamentares/EmendasParlamentares.zip   all parliamentary amendments (one file)
  viagens/YYYY_<date>_Viagens.zip is date-stamped so it is left to leads.
Files are CSV (semicolon, Latin-1) inside the zips. Missing months answer 403, 404 or 405 and are skipped.

  limit=N    -> sample mode: the N newest monthly files, one dataset round-robin (despesas-execucao, licitacoes,
                compras), downloaded whole
  limit=None -> every month from 2013-01 to today for the three monthly datasets plus yearly budgets (2013-) and
                the emendas file; resumable (existing files skipped)
"""

import datetime as dt
import time
from pathlib import Path

from ofd import http

BASE = "https://portaldatransparencia.gov.br/download-de-dados/"
MONTHLY = ["despesas-execucao", "licitacoes", "compras"]
FIRST = dt.date(2013, 1, 1)


def _months():
    t = dt.date.today()
    y, m = t.year, t.month
    while (y, m) >= (FIRST.year, FIRST.month):
        yield "%04d%02d" % (y, m)
        m -= 1
        if m == 0:
            y, m = y - 1, 12


PAUSE = 4.0  # seconds between requests: the CloudFront WAF in front of the portal answers 202/405 to bursts


def _get(url, dest):
    time.sleep(PAUSE)
    try:
        n = http.download(url, dest, retries=1, resume=False)["bytes"]
    except http.FetchError as e:
        if e.status in (403, 404, 500):  # month not published
            return None
        if e.status == 405:  # WAF challenge on the file host (missing months also answer 405 on the portal)
            return None
        raise
    if n == 0:  # 202 with an empty body = bot-challenge page, not data
        Path(dest).unlink()
        raise http.FetchError("empty response (WAF challenge, slow down or retry later): %s" % url, 202, url)
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, nbytes, got, skipped = [], 0, 0, 0
    jobs = []
    for ym in _months():
        for ds in MONTHLY:
            jobs.append((ds, ym))
    if limit is None:
        for y in range(dt.date.today().year, FIRST.year - 1, -1):
            jobs.append(("orcamento-despesa", str(y)))
        jobs.append(("emendas-parlamentares", "202401"))
    for ds, key in jobs:
        if limit is not None and got >= limit:
            break
        dest = out_dir / ds / ("%s.zip" % key)
        if not dest.exists():
            n = _get(BASE + "%s/%s" % (ds, key), dest)
            if n is None:
                skipped += 1
                if got == 0 and skipped > 12:  # nothing ever downloads: blocked, not "month missing"
                    raise http.FetchError(
                        "12 requests in a row refused (403/405/404): the WAF is blocking or the URL scheme changed", 405, BASE
                    )
                continue
            nbytes += n
        files.append(str(dest))
        got += 1
    return {"files": files, "records": got, "notes": "%d zip files, %d new bytes" % (got, nbytes)}

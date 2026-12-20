"""Fetch brazil-tse-campaign-finance: Superior Electoral Court (TSE) campaign and party finance open data.

CKAN catalogue: https://dadosabertos.tse.jus.br/api/3/action/package_show?id=<package>
  prestacao-de-contas-eleitorais-<year>   (2002-2026, even years) candidate and party-organ campaign accounts: revenue
                                           (donations with donor CPF/CNPJ), expenses (supplier CNPJ), bank statements, FEFC/FP funds
  prestacao-de-contas-partidarias-<year>  (2014-2026) annual party accounts, bank statements and invoices
  (2022 campaign package is published under id dadosabertos-tse-jus-br-dataset-prestacao-de-contas-eleitorais-2022)
The 2018+ candidate-account zips (prestacao_de_contas_eleitorais_candidatos_YYYY) are skipped: they belong to
brazil-tse-candidates-assets-donations. Each resource is a zip of CSVs (latin-1, ';' separated) on cdn.tse.jus.br.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the 2002 campaign-accounts zip, first member only, first N KiB read through HTTP Range
  limit=None -> every zip resource of every package, downloaded whole; resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

CKAN = "https://dadosabertos.tse.jus.br/api/3/action/package_show"


def packages():
    ids = ["prestacao-de-contas-eleitorais-%d" % y for y in range(2002, 2027, 2)]
    ids[ids.index("prestacao-de-contas-eleitorais-2022")] = "dadosabertos-tse-jus-br-dataset-prestacao-de-contas-eleitorais-2022"
    ids += ["prestacao-de-contas-partidarias-%d" % y for y in range(2014, 2027)]
    return ids


def resources(pkg):
    try:
        res = http.get_json(CKAN, params={"id": pkg})["result"]["resources"]
    except http.FetchError as e:
        if e.status == 404:
            return []
        raise
    out = []
    for r in res:
        url = (r.get("url") or "").lower()
        m = re.search(r"prestacao_de_contas_eleitorais_candidatos_(\d{4})\.zip$", url)
        if not url.endswith(".zip") or (m and int(m.group(1)) >= 2018):
            continue  # 2018+ candidate accounts belong to brazil-tse-candidates-assets-donations
        out.append(r)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        res = resources("prestacao-de-contas-eleitorais-2002")
        url = res[0]["url"]
        z = http.open_remote_zip(url)
        for name in z.namelist()[:1]:
            with z.open(name) as fh:
                raw = fh.read(limit * 1024)
            if b"\n" in raw:
                raw = raw[: raw.rindex(b"\n") + 1]
            dest = out_dir / ("sample_" + Path(name).name)
            dest.write_bytes(raw)
            files.append(str(dest))
            n += raw.count(b"\n")
        return {"files": files, "records": n, "notes": "head of first CSV member of %s (members: %s)" % (url, z.namelist()[:6])}
    seen = set()  # the same zip (e.g. extrato_bancario_partido_YYYY) is listed in two packages
    for pkg in packages():
        for r in resources(pkg):
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            dest = out_dir / pkg.replace("dadosabertos-tse-jus-br-dataset-", "") / Path(r["url"]).name
            if not dest.exists():
                http.download(r["url"], dest)
            files.append(str(dest))
            n += 1
    return {"files": files, "records": n, "notes": "records = zip files downloaded"}

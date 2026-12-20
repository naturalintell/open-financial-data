"""Fetch brazil-tse-candidates-assets-donations: Brazil TSE (Superior Electoral Court) open data on candidates, declared assets and campaign revenue.

Static zip files on https://cdn.tse.jus.br/estatistica/sead/odsele/ (CKAN catalogue: dadosabertos.tse.jus.br, CC-BY):
  consulta_cand/consulta_cand_<year>.zip              every candidate: name, CPF, party, office, declared occupation, education, outcome
  bem_candidato/bem_candidato_<year>.zip              each asset the candidate declared (type, description, value in BRL)
  prestacao_contas/prestacao_de_contas_eleitorais_candidatos_<year>.zip   (2018 onward) campaign receipts and expenses: donor name,
                                                       donor CPF/CNPJ, CNAE sector of corporate donors, amount, date
General elections are in even years divisible by 4+2 (2002, 2006, ... 2022), municipal elections in 2004, 2008, ... 2024.
Pre-2018 receipts live under different file names (prestacao_final_<year>.zip, prestacao_contas_<year>.zip); see full_fetch_notes.

fetch(out_dir, limit=None)
  limit=N    -> for the 2022 election, the first N lines of the candidate, asset and receipts (one state) CSV members, read from the
                remote zips with HTTP Range requests (no full download)
  limit=None -> every year's candidate and asset zips plus the 2018+ candidate-accounts zips, kept as zips (resumable)
"""

from pathlib import Path

from ofd import http

BASE = "https://cdn.tse.jus.br/estatistica/sead/odsele/"
YEARS = list(range(2002, 2028, 2))
ACCOUNTS_FROM = 2018


def _urls(year):
    out = [BASE + "consulta_cand/consulta_cand_%d.zip" % year]
    if year >= 2006:
        out.append(BASE + "bem_candidato/bem_candidato_%d.zip" % year)
    if year >= ACCOUNTS_FROM:
        out.append(BASE + "prestacao_contas/prestacao_de_contas_eleitorais_candidatos_%d.zip" % year)
    return out


def _head_lines(zf, member, n):
    out = []
    with zf.open(member) as fh:
        for i, line in enumerate(fh):
            out.append(line)
            if i >= n:
                break
    return b"".join(out)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is None:
        for year in YEARS:
            for url in _urls(year):
                dest = out_dir / url.rsplit("/", 1)[1]
                if dest.exists():
                    files.append(str(dest))
                    continue
                try:
                    http.download(url, dest, timeout=900)
                    files.append(str(dest))
                except http.FetchError as e:
                    if e.status != 404:
                        raise
        return {"files": files[:20], "records": 0, "notes": "%d zips downloaded; rows not counted in full mode" % len(files)}
    year = 2022
    plan = [
        (BASE + "consulta_cand/consulta_cand_%d.zip" % year, "consulta_cand_%d_BRASIL.csv" % year),
        (BASE + "bem_candidato/bem_candidato_%d.zip" % year, "bem_candidato_%d_BRASIL.csv" % year),
        (BASE + "prestacao_contas/prestacao_de_contas_eleitorais_candidatos_%d.zip" % year, "receitas_candidatos_%d_AC.csv" % year),
    ]
    for url, member in plan:
        zf = http.open_remote_zip(url)
        names = zf.namelist()
        if member not in names:  # fall back to the first csv member of the archive
            member = next(n for n in names if n.lower().endswith(".csv"))
        data = _head_lines(zf, member, limit)
        dest = out_dir / member
        dest.write_bytes(data)
        files.append(str(dest))
        rows += data.count(b"\n") - 1
    return {
        "files": files,
        "records": rows,
        "notes": "2022 election: candidates, assets and one state's campaign receipts (latin-1 CSV, ';' separated)",
    }

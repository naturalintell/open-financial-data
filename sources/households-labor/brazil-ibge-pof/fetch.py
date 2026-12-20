"""Fetch brazil-ibge-pof: IBGE POF (Pesquisa de Orcamentos Familiares), Brazil's household budget survey, microdata for every edition.

https://ftp.ibge.gov.br/Orcamentos_Familiares/Pesquisa_de_Orcamentos_Familiares_{YYYY_YYYY}/Microdados/ : Dados.zip (fixed-width .txt per table: MORADOR,
DESPESA_INDIVIDUAL, DESPESA_COLETIVA, RENDIMENTO_TRABALHO, OUTROS_RENDIMENTOS, CONSUMO_ALIMENTAR, INVENTARIO, ...), plus Documentacao (layouts), Tradutores
(code tables), reading programs and questionnaires. Editions 1995-96, 2002-03, 2008-09, 2017-18, 2024-25.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N lines of MORADOR.txt (or the first member) of the newest Dados zip, read by Range from the remote zip
  limit=None -> Dados, Documentacao, Tradutores, Memoria de Calculo and reading-program zips for every edition (dated duplicates skipped), resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://ftp.ibge.gov.br/Orcamentos_Familiares/"
WANT = re.compile(
    r"^(Dados|Documentacao|Tradutores|Memoria_de_Calculo|Programas_de_Leitura|Porgramas_de_Leitura|Cadastro_de_Produtos|Leia)", re.I
)


def _list(url):
    """(name, is_dir) entries of an Apache-style index page."""
    html = http.get_text(url)
    out = []
    for h in re.findall(r'<a href="([^"?/][^"]*)"', html):
        if h.startswith(("http", "/")):
            continue
        out.append((h, h.endswith("/")))
    return out


def _walk(url, depth, accept):
    for name, is_dir in _list(url):
        if is_dir:
            if depth > 0:
                yield from _walk(url + name, depth - 1, accept)
        elif accept(name):
            yield url + name


def _editions():
    return sorted(n for n, d in _list(BASE) if d and n.startswith("Pesquisa_de_Orcamentos_Familiares_"))


def _micro_zips(edition):
    try:
        names = [n for n, d in _list("%s%s/Microdados/" % (BASE, edition)) if not d and n.lower().endswith(".zip") and WANT.match(n)]
    except http.FetchError:
        return []
    base = lambda n: re.sub(r"_\d{8}(?=\.zip$)", "", n)
    have = {n for n in names if base(n) == n}
    # keep the undated name when both exist; otherwise the dated one
    return sorted(n for n in names if base(n) == n or base(n) not in have)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        for edition in reversed(_editions()):
            dados = [n for n in _micro_zips(edition) if n.lower().startswith("dados")]
            if dados:
                break
        url = "%s%s/Microdados/%s" % (BASE, edition, dados[0])
        z = http.open_remote_zip(url)
        members = {i.filename: i.file_size for i in z.infolist()}
        member = "MORADOR.txt" if "MORADOR.txt" in members else sorted(members)[0]
        with z.open(member) as fh:
            lines = [fh.readline() for _ in range(limit)]
        dest = out_dir / (member.rsplit(".", 1)[0] + "_head.txt")
        dest.write_bytes(b"".join(lines))
        return {
            "files": [str(dest)],
            "records": len(lines),
            "notes": "%s %s of %d bytes; members %s" % (edition, member, members[member], members),
        }
    for edition in _editions():
        for name in _micro_zips(edition):
            dest = out_dir / edition / name
            if not dest.exists():
                http.download("%s%s/Microdados/%s" % (BASE, edition, name), dest)
            files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d zips; tables are fixed-width, layouts in Documentacao zips" % len(files)}

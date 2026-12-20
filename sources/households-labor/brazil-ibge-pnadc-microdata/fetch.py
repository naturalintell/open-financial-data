"""Fetch brazil-ibge-pnadc-microdata: IBGE PNAD Contínua quarterly household labour-force microdata (Brazil).

ftp.ibge.gov.br (served over HTTPS) path:
  .../Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Trimestral/Microdados/{year}/PNADC_{QQ}{year}[_{date}].zip
    one fixed-width .txt per quarter (about 450,000 persons x ~ 400 columns of employment, income, education, household)
  .../Trimestral/Microdados/Documentacao/{Dicionario_e_input_*.zip, Deflatores.zip, Variaveis_PNADC_Trimestral.xls, ...}
    layout (SAS/Stata/R input scripts), deflators and variable list needed to decode the .txt

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N lines of the newest quarter's .txt (Range read inside the remote zip) plus
                the small documentation zip with the layout
  limit=None -> every quarterly zip 2012-latest and the documentation files (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

B = "https://ftp.ibge.gov.br/Trabalho_e_Rendimento/Pesquisa_Nacional_por_Amostra_de_Domicilios_continua/Trimestral/Microdados/"
DOC_DIR = "Documentacao/"


def _docs():
    """Documentation files (layout scripts, deflators, variable lists) found in the live listing, so a renamed
    dated dictionary zip is still picked up."""
    return [DOC_DIR + n for n in _names(B + DOC_DIR) if n.lower().endswith((".zip", ".xls", ".xlsx", ".pdf"))]


def _dictionary():
    return [d for d in _docs() if "Dicionario_e_input" in d][0]


def _names(url):
    return re.findall(r'<a href="([^"?/][^"]*)"', http.get_text(url))


def _quarter_zips():
    """[(year, filename)] newest first."""
    out = []
    years = sorted((int(y) for y in re.findall(r'<a href="(\d{4})/"', http.get_text(B))), reverse=True)
    for y in years:
        names = sorted((n for n in _names("%s%d/" % (B, y)) if n.lower().endswith(".zip")), reverse=True)
        out += [(y, n) for n in names]
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    quarters = _quarter_zips()
    files, rows = [], 0
    if limit is not None:
        y, name = quarters[0]
        z = http.open_remote_zip("%s%d/%s" % (B, y, name))
        member = [m for m in z.namelist() if m.lower().endswith(".txt")][0]
        dest = out_dir / member
        with z.open(member) as src, open(dest, "w", encoding="latin-1") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="latin-1", newline="")):
                if i >= limit:
                    break
                fh.write(line if line.endswith("\n") else line + "\n")
                rows += 1
        files.append(str(dest))
        d = out_dir / "Dicionario_e_input.zip"
        http.download(B + _dictionary(), d)
        files.append(str(d))
        return {"files": files, "records": rows, "notes": "%s; %d quarterly zips in total" % (name, len(quarters))}
    for rel in _docs():
        dest = out_dir / "docs" / rel.split("/")[-1]
        if not dest.exists():
            http.download(B + rel, dest)
        files.append(str(dest))
    for y, name in quarters:
        dest = out_dir / str(y) / name
        if not dest.exists():
            http.download("%s%d/%s" % (B, y, name), dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d quarterly zips" % len(quarters)}

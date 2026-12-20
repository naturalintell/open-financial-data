"""Fetch brazil-cvm-open-data: CVM Dados Abertos, listed-company (CIA_ABERTA) disclosure files.

Families (all under https://dados.cvm.gov.br/dados/CIA_ABERTA/):
  DOC/DFP   annual financial statements (yearly zips of CSV)      DOC/ITR   quarterly statements
  DOC/FRE   Formulario de Referencia (reference form, text-heavy)  DOC/FCA   Formulario Cadastral
  DOC/IPE   periodic/eventual documents index (material facts, notices, meeting minutes, with PDF links)
  DOC/VLMO  insider trading of securities  DOC/CGVN  corporate governance code report
  CAD       company register (cad_cia_aberta.csv)

fetch(out_dir, limit=None)
  limit=N    -> sample: for every family, open the NEWEST yearly zip remotely (HTTP Range) and
                keep the first N lines of up to 4 members (default sample N=200)
  limit=None -> download every yearly zip of every family (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://dados.cvm.gov.br/dados/CIA_ABERTA/"
FAMILIES = ["DFP", "ITR", "FRE", "FCA", "IPE", "VLMO", "CGVN"]
CAD = BASE + "CAD/DADOS/cad_cia_aberta.csv"


def _zips(family):
    html = http.get_text("%sDOC/%s/DADOS/" % (BASE, family))
    return sorted(set(re.findall(r'href="([^"/]+\.zip)"', html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    # company register
    dest = out_dir / "cad_cia_aberta.csv"
    if limit is None:
        if not dest.exists():
            http.download(CAD, dest)
    else:
        dest.write_bytes(http.get(CAD, max_bytes=min(200_000, 1000 * limit)).content)
    files.append(str(dest))
    for fam in FAMILIES:
        names = _zips(fam)
        if not names:
            continue
        if limit is None:
            for name in names:
                dest = out_dir / fam / name
                if dest.exists():
                    continue
                http.download("%sDOC/%s/DADOS/%s" % (BASE, fam, name), dest)
                files.append(str(dest))
        else:
            name = names[-1]
            z = http.open_remote_zip("%sDOC/%s/DADOS/%s" % (BASE, fam, name))
            members = [m for m in z.namelist() if m.endswith(".csv")]
            # prefer the consolidated/individual statements and the main text tables
            for m in members[:4]:
                with z.open(m) as fh:
                    lines = []
                    for _ in range(limit + 1):
                        ln = fh.readline()
                        if not ln:
                            break
                        lines.append(ln)
                dest = out_dir / fam / ("%s__%s" % (name[:-4], m))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"".join(lines))
                records += max(0, len(lines) - 1)
                files.append(str(dest))
    return {
        "files": files[:30],
        "records": records,
        "notes": "CSV is ISO-8859-1; sample = head of up to 4 members of the newest zip per family",
    }

"""Fetch brazil-cvm-sanctioning-processes: CVM sanctioning proceedings (processo administrativo sancionador) and the accused parties.

One zip on the CVM open data portal (keyless, ODbL):
  https://dados.cvm.gov.br/dados/PROCESSO/SANCIONADOR/DADOS/processo_sancionador.zip
The zip is saved as is and its CSV members (semicolon separated, Latin-1) are extracted next to it.
Refreshed daily by CVM. Sample and full mode run the same two steps (the zip is small).

fetch(out_dir, limit=None) -> {"files", "records", "notes"}; limit is ignored.
"""

import zipfile
from pathlib import Path

from ofd import http

URL = "https://dados.cvm.gov.br/dados/PROCESSO/SANCIONADOR/DADOS/processo_sancionador.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zpath = out_dir / URL.rsplit("/", 1)[-1]
    http.download(URL, zpath, resume=False)
    files, rows = [str(zpath)], 0
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            if not name.lower().endswith(".csv"):
                continue
            dest = out_dir / name
            dest.write_bytes(z.read(name))
            files.append(str(dest))
            with open(dest, "rb") as fh:
                rows += max(0, sum(1 for _ in fh) - 1)
    if rows == 0:
        raise RuntimeError("zip contained no CSV rows")
    return {"files": files, "records": rows, "notes": "%d csv files" % (len(files) - 1)}

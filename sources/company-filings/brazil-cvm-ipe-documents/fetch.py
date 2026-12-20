"""Fetch brazil-cvm-ipe-documents: the documents behind the CVM IPE index (material facts, notices, minutes, releases).

Step 1: yearly IPE index zips (dados.cvm.gov.br, open, keyless) give one row per document with a
        Link_Download to rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx.
Step 2: each link is downloaded as the original file (mostly PDF; a few are HTML/DOC/ZIP) into docs/<year>/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the index of the newest full year plus N documents spread across that index
  limit=None -> every year 2003-present, resumable (existing files skipped); keep to ~1 request / 2 s
Convert PDFs to text later with `pdftotext -layout` (scans yield nothing).
"""

import csv
import io
import json
import re
import zipfile
from pathlib import Path

from ofd import http

INDEX = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_%d.zip"
FIRST_YEAR = 2003


def _index(out_dir, year):
    zpath = out_dir / "index" / ("ipe_cia_aberta_%d.zip" % year)
    http.download(INDEX % year, zpath, retries=2)
    z = zipfile.ZipFile(zpath)
    text = z.read(z.namelist()[0]).decode("latin-1")
    return list(csv.DictReader(io.StringIO(text), delimiter=";"))


def _name(row):
    m = re.search(r"numProtocolo=(\d+)&numSequencia=(\d+)&numVersao=(\d+)", row["Link_Download"])
    return "%s_%s_%s" % m.groups() if m else re.sub(r"\W", "_", row["Protocolo_Entrega"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    import datetime as dt

    this = dt.date.today().year
    years = [this - 1] if limit else list(range(this, FIRST_YEAR - 1, -1))
    files, n, errors = [], 0, 0
    for year in years:
        rows = _index(out_dir, year)
        rows = [r for r in rows if r.get("Link_Download")]
        if limit:
            step = max(1, len(rows) // limit)
            rows = rows[::step][:limit]
        meta = out_dir / "docs" / str(year) / "index.jsonl"
        meta.parent.mkdir(parents=True, exist_ok=True)
        with open(meta, "a", encoding="utf-8") as mf:
            for r in rows:
                dest = out_dir / "docs" / str(year) / (_name(r) + ".bin")
                if dest.exists():
                    continue
                try:
                    http.download(r["Link_Download"], dest, retries=0, timeout=60)
                except Exception as exc:  # a few links are dead; log and go on
                    errors += 1
                    mf.write(json.dumps({"error": str(exc)[:200], **r}, ensure_ascii=False) + "\n")
                    continue
                n += 1
                files.append(str(dest))
                mf.write(
                    json.dumps(
                        {
                            "file": dest.name,
                            **{
                                k: r[k]
                                for k in (
                                    "CNPJ_Companhia",
                                    "Nome_Companhia",
                                    "Codigo_CVM",
                                    "Data_Referencia",
                                    "Categoria",
                                    "Tipo",
                                    "Especie",
                                    "Assunto",
                                    "Data_Entrega",
                                    "Protocolo_Entrega",
                                    "Versao",
                                )
                            },
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
    return {"files": files, "records": n, "notes": "%d documents downloaded, %d link errors" % (n, errors)}

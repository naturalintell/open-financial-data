"""Fetch brazil-tcu-acordaos: Tribunal de Contas da Uniao (Brazil federal audit court) jurisprudence open data.

The TCU publishes its whole case law as pipe-delimited CSV files (full text of every acordao 1992-present,
one file per year, plus selected case law, consultation answers, summaries and bulletins). The index is
  https://sites.tcu.gov.br/dados-abertos/jurisprudencia/arquivos/jurisprudencia-arquivos.csv
(first line = update date, then BASE|ANO|TAMANHO|ARQUIVO rows, pipe-delimited and quoted).

  limit=N    -> sample mode: the newest acordao year files first, then one older year, N files in all,
                 each cut to the first 1 MB (HTTP Range) at a line boundary
  limit=None -> every file in the index except the AI-generated overview file (resumable: existing files skipped)
"""

import csv
import io
from pathlib import Path

from ofd import http

INDEX = "https://sites.tcu.gov.br/dados-abertos/jurisprudencia/arquivos/jurisprudencia-arquivos.csv"
SAMPLE_BYTES = 1 << 20


def _index():
    text = http.get_text(INDEX)
    rows = list(csv.reader(io.StringIO(text), delimiter="|"))
    out = []
    for r in rows:
        if len(r) == 4 and r[0] != "BASE" and r[3].startswith("http"):
            out.append({"base": r[0], "year": r[1], "size": r[2], "url": r[3]})
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = [i for i in _index() if not i["url"].endswith("acordao-completo-resumo.csv")]
    if not items:
        raise http.FetchError("no files listed in the TCU index (layout changed?)", None, INDEX)
    if limit is not None:
        by_year = sorted([i for i in items if i["base"].startswith("Ac") and i["year"]], key=lambda i: i["year"], reverse=True)
        pick = by_year[: max(1, limit - 1)] + by_year[-1:] if limit > 1 else by_year[:1]
        items = pick[:limit]
    files, nbytes, rows = [], 0, 0
    for i in items:
        dest = out_dir / i["url"].rsplit("/", 1)[1]
        if limit is not None or not dest.exists():
            info = http.download(i["url"], dest, max_bytes=SAMPLE_BYTES if limit is not None else None, resume=False)
            nbytes += info["bytes"]
            if info["truncated"]:
                b = dest.read_bytes()
                dest.write_bytes(b[: b.rfind(b"\n") + 1])
        files.append(str(dest))
        if limit is not None:
            rows += dest.read_bytes().count(b"\n")
    return {"files": files, "records": rows, "notes": "%d files, %d bytes downloaded this run" % (len(files), nbytes)}

"""Fetch brazil-bcb-copom-documents: Banco Central do Brasil Copom minutes (atas) and statements (comunicados), Portuguese, 1998-present.

Keyless JSON API behind bcb.gov.br:
  /api/servico/sitebcb/copom/atas?quantidade=N&filtro=            list of meetings with minutes (number, dates, title)
  /api/servico/sitebcb/copom/atas_detalhes?nro_reuniao=<n>        full minutes as HTML + PDF URL
  /api/servico/sitebcb/copom/comunicados?quantidade=N&filtro=     list of statements
  /api/servico/sitebcb/copom/comunicados_detalhes?nro_reuniao=<n> full statement HTML

fetch(out_dir, limit=None)
  limit=N    -> newest N meetings
  limit=None -> every meeting (about 285); resumable
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.bcb.gov.br/api/servico/sitebcb/copom/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("atas", "comunicados"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    atas = http.get_json(API + "atas", params={"quantidade": 5000, "filtro": ""})["conteudo"]
    coms = http.get_json(API + "comunicados", params={"quantidade": 5000, "filtro": ""})["conteudo"]
    (out_dir / "atas_list.json").write_text(json.dumps(atas, ensure_ascii=False), encoding="utf-8")
    (out_dir / "comunicados_list.json").write_text(json.dumps(coms, ensure_ascii=False), encoding="utf-8")
    meetings = sorted({m["nroReuniao"] for m in atas} | {m["nro_reuniao"] for m in coms}, reverse=True)
    if limit:
        meetings = meetings[:limit]
    files, n = [], 0
    for nro in meetings:
        for kind, endpoint in (("atas", "atas_detalhes"), ("comunicados", "comunicados_detalhes")):
            dest = out_dir / kind / ("%d.json" % nro)
            if not dest.exists():
                try:
                    data = http.get_json(API + endpoint, params={"nro_reuniao": nro})
                except http.FetchError:
                    continue
                if not data.get("conteudo"):
                    continue  # e.g. minutes not yet published for the newest meeting: do not cache an empty file
                dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            n += 1
    return {"files": files, "records": n, "notes": "%d meetings; %d detail documents" % (len(meetings), n)}

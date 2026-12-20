"""Fetch spain-boe-legislation: Spanish consolidated legislation from the BOE open data API.

  list     https://www.boe.es/datosabiertos/api/legislacion-consolidada?limit=N&offset=M   (JSON metadata: id, rank,
           department, titles, dates, validity, ELI)
  text     https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{BOE-A-id}/texto   (XML: every block of
           the norm with all dated versions)
  metadata https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{id}/metadatos
  The same API also serves the daily gazette summaries (/boe/sumario/YYYYMMDD) and individual gazette items
  (https://www.boe.es/diario_boe/xml.php?id=BOE-A-...), which this fetcher does not walk (see full_fetch_notes).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recently updated norms (metadata row + consolidated text XML)
  limit=None -> every consolidated norm (about 12-13 thousand), resumable: existing XML files are skipped
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.boe.es/datosabiertos/api/legislacion-consolidada"
PAGE = 5000


def _list(limit):
    rows, offset = [], 0
    while limit is None or len(rows) < limit:
        want = PAGE if limit is None else min(PAGE, limit - len(rows))
        data = http.get_json(API, params={"limit": want, "offset": offset}, headers={"Accept": "application/json"})["data"]
        rows += data
        if len(data) < want:
            break
        offset += len(data)
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    rows = _list(limit)
    (out_dir / "norms.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files = [str(out_dir / "norms.jsonl")]
    for r in rows:
        dest = out_dir / "text" / (r["identificador"] + ".xml")
        if not dest.exists():
            data = http.get(API + "/id/%s/texto" % r["identificador"], headers={"Accept": "application/xml"}).content
            dest.write_bytes(data)
        files.append(str(dest))
    return {"files": files[:20], "records": len(rows), "notes": "%d consolidated norms" % len(rows)}

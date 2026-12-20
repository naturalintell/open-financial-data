"""Fetch slovakia-registeruz-annual-reports: annual reports (vyrocne spravy) in the Slovak Register of Financial Statements.

Open API (CC0, no key) of registeruz.sk (Ministry of Finance): /api/vyrocne-spravy lists report ids (cursor
pokracovat-za-id), /api/vyrocna-sprava?id= returns the report header and its attachment list (PDF, DOC/DOCX, ZIP), and
/domain/financialreport/attachment/{id} serves each attachment. The structured financial statements are the separate
source slovakia-registeruz; this one is the narrative annual report documents (the text).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N report ids from the newest 10,000 ids and all their attachments
  limit=None -> every report id (about 155,000), header JSONL plus every attachment; resumable (existing files skipped,
                id cursor kept in state.json)
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.registeruz.sk/cruz-public/api/"
ATT = "https://www.registeruz.sk/cruz-public/domain/financialreport/attachment/%s"
EXT = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/zip": ".zip",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}


def _ids(cursor, size):
    d = http.get_json(API + "vyrocne-spravy", params={"zmenene-od": "2000-01-01", "max-zaznamov": size, "pokracovat-za-id": cursor})
    return d.get("id") or [], bool(d.get("existujeDalsieId"))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    att_dir = out_dir / "attachments"
    att_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "state.json"
    cursor = 0
    if limit is None and state_path.exists():
        cursor = json.loads(state_path.read_text()).get("cursor", 0)
    elif limit is not None:
        cursor = 7_000_000  # sample from the recent end of the id range (ids run to about 7.2M)
    meta_path = out_dir / "reports.jsonl"
    files, n, nfiles = [], 0, 0
    with open(meta_path, "a" if limit is None else "w", encoding="utf-8") as meta:
        while True:
            ids, more = _ids(cursor, 10000 if limit is None else 200)
            for rid in ids:
                cursor = rid
                try:
                    d = http.get_json(API + "vyrocna-sprava", params={"id": rid})
                except http.FetchError:
                    continue
                if d.get("stav") == "ZMAZANÉ" or not d.get("prilohy"):
                    continue
                meta.write(json.dumps(d, ensure_ascii=False) + "\n")
                for p in d["prilohy"]:
                    dest = att_dir / ("%s_%s%s" % (rid, p["id"], EXT.get(p.get("mimeType"), ".bin")))
                    if not dest.exists():
                        http.download(ATT % p["id"], dest, max_bytes=100_000_000)
                    files.append(str(dest))
                    nfiles += 1
                n += 1
                if limit is not None and n >= limit:
                    break
                if limit is None and n % 500 == 0:
                    state_path.write_text(json.dumps({"cursor": cursor}))
            if limit is not None and n >= limit:
                break
            if not ids or not more:
                break
            if limit is None:
                state_path.write_text(json.dumps({"cursor": cursor}))
    return {"files": [str(meta_path)] + files[:19], "records": n, "notes": "%d reports, %d attachments" % (n, nfiles)}

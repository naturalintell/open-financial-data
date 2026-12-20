"""Fetch korea-law-go-kr-open-api: Korea Ministry of Government Legislation, National Law Information Center open API.

Documented API (https://open.law.go.kr/LSO/openApi/guideList.do). All calls need the registered user id as OC:
  list:  GET http://www.law.go.kr/DRF/lawSearch.do?OC=<OC>&target=law&type=JSON&display=100&page=N
           -> {"LawSearch": {"totalCnt": "...", "law": [{"법령일련번호","법령ID","법령명한글","공포일자","시행일자","소관부처명",...}]}}
  body:  GET http://www.law.go.kr/DRF/lawService.do?OC=<OC>&target=law&MST=<법령일련번호>&type=JSON
  precedents: target=prec (lawSearch.do list, lawService.do?target=prec&ID=<판례일련번호>)
Language: Korean (the same service offers some English translations via target=elaw).

fetch(out_dir, limit=None)
  limit=N    -> first N statutes (list page + body each) and N court precedents
  limit=None -> all current statutes (about 5,500 incl. enforcement decrees and rules) and all precedents (about 190,000),
                bodies saved as JSONL, resumable by page file
Needs OC (see source.json manual_setup); raises NeedsSetup otherwise. NOTE: written from the published guide; verify field
names with ./ofd test once the OC is available.
"""

import json
from pathlib import Path

from ofd import config, http

BASE = "http://www.law.go.kr/DRF/"
TARGETS = [("law", "law", "법령일련번호", "MST"), ("prec", "prec", "판례일련번호", "ID")]


def _list(oc, target, page):
    d = http.get_json(BASE + "lawSearch.do", params={"OC": oc, "target": target, "type": "JSON", "display": 100, "page": page})
    root = next(iter(d.values())) if isinstance(d, dict) and len(d) == 1 else d
    total = int(str(root.get("totalCnt", 0) or 0))
    rows = root.get(target) or []
    if isinstance(rows, dict):
        rows = [rows]
    return total, rows


def fetch(out_dir, limit=None):
    oc = config.require("KOREA_LAW_OC", "Register at https://open.law.go.kr/ (free) and apply for API use; OC is your registered id.")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for target, tname, idfield, idparam in TARGETS:
        out = out_dir / (target + ".jsonl")
        files.append(str(out))
        seen = set()
        if limit is None and out.exists():
            for line in open(out, encoding="utf-8"):
                try:
                    seen.add(json.loads(line)["list"][idfield])
                except Exception:
                    pass
        taken, page = 0, 1
        with open(out, "w" if limit is not None else "a", encoding="utf-8") as fh:
            while True:
                total, rows = _list(oc, target, page)
                if not rows:
                    break
                for row in rows:
                    rid = row.get(idfield)
                    if rid in seen:
                        continue
                    body = http.get_json(BASE + "lawService.do", params={"OC": oc, "target": target, "type": "JSON", idparam: rid})
                    fh.write(json.dumps({"list": row, "body": body}, ensure_ascii=False) + "\n")
                    n += 1
                    taken += 1
                    if limit is not None and taken >= limit:
                        break
                if (limit is not None and taken >= limit) or page * 100 >= total:
                    break
                page += 1
    return {"files": files, "records": n, "notes": "statutes and precedents"}

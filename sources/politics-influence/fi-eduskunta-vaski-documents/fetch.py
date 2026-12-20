"""Fetch fi-eduskunta-vaski-documents: Finnish Parliament (Eduskunta) documents from the Open Data API, table VaskiData.

Official Eduskunta open data API (no key):
  GET https://avoindata.eduskunta.fi/api/v1/tables/VaskiData/rows?perPage=100&page=N
Each row is one parliamentary document as Vaski XML (column XmlData) with columns Id, XmlData, Status, Created, Eduskuntatunnus,
AttachmentGroupId, Imported. Document types (SanomatyyppiNimi in the XML): GovernmentProposal (HE), CommitteeReport (mietinto),
CommitteeStatement (lausunto), Record / RecordArticle (plenary minutes, PTK), WrittenQuestion, BudgetaryMotion, ExpertStatement,
each in _fi and _sv versions. About 359,000 rows (3,590 pages of 100).

Output: vaski/pages-NNNN-NNNN.jsonl with the row fields, XmlData kept as is.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N rows from page 2000 (documents of early 2022)
  limit=None -> all pages, resumable in blocks of 50 pages (existing block files skipped)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://avoindata.eduskunta.fi/api/v1/tables/VaskiData/rows"
PER = 100
BLOCK = 50


def _page(page, per):
    d = http.get_json(URL, params={"perPage": per, "page": page}, timeout=120)
    cols = d.get("columnNames") or []
    return [dict(zip(cols, r)) for r in d.get("rowData") or []]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir) / "vaski"
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        rows = _page(2000, min(limit, PER))
        dest = out_dir / "sample-page2000.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return {"files": [str(dest)], "records": len(rows), "notes": "%d rows from page 2000" % len(rows)}
    files, n, page, done = [], 0, 0, False
    while not done:
        dest = out_dir / ("pages-%04d-%04d.jsonl" % (page, page + BLOCK - 1))
        if dest.exists():
            files.append(str(dest))
            page += BLOCK
            continue
        part = dest.with_name(dest.name + ".part")
        k = 0
        with open(part, "w", encoding="utf-8") as fh:
            for p in range(page, page + BLOCK):
                rows = _page(p, PER)
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                k += len(rows)
                if len(rows) < PER:
                    done = True
                    break
        part.rename(dest)
        files.append(str(dest))
        n += k
        page += BLOCK
    return {"files": files[:20], "records": n, "notes": "%d rows" % n}

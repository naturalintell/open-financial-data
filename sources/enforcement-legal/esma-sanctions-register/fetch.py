"""Fetch esma-sanctions-register: ESMA's register of administrative sanctions and measures imposed by national authorities.

ESMA publishes the register through its Solr index (the same backend as the other ESMA registers, no key):

  https://registers.esma.europa.eu/solr/esma_registers_sanctions/select?q=*:*&sort=sn_sanctionEsmaID asc&start=N&rows=500&wt=json   (fq=entity_type:sn drops the index's one lastModification stub)

One document is one sanction or measure: sanctioned entity (HTML link into the ESMA entity register, plus LEI when known),
legal framework (MiFID, UCITS, EMIR, MAR, MAD), sanctioning national authority and country, date, nature, the original-language
decision text and, for many, an English translation.

Output: sanctions/page-NNNNN.jsonl, 500 documents per file.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N documents (one request)
  limit=None -> all documents, paged by start offset (resumable: existing pages are skipped)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://registers.esma.europa.eu/solr/esma_registers_sanctions/select"
ROWS = 500


def _page(start, rows):
    return http.get_json(
        URL,
        params={"q": "*:*", "fq": "entity_type:sn", "sort": "sn_sanctionEsmaID asc", "start": start, "rows": rows, "wt": "json"},
        timeout=120,
    )["response"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir) / "sanctions"
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, start = [], 0, 0
    while True:
        rows = ROWS if limit is None else min(ROWS, limit - n)
        if rows <= 0:
            break
        dest = out_dir / ("page-%05d.jsonl" % (start // ROWS))
        if dest.exists() and limit is None:
            docs = [json.loads(l) for l in dest.read_text(encoding="utf-8").splitlines() if l]
            total = None
        else:
            resp = _page(start, rows)
            docs, total = resp["docs"], resp["numFound"]
            dest.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")
        files.append(str(dest))
        n += len(docs)
        start += len(docs)
        if not docs or (total is not None and start >= total) or (limit is not None and n >= limit):
            break
        if total is None and len(docs) < ROWS:
            break
    return {"files": files, "records": n, "notes": "%d sanction documents" % n}

"""Fetch esma-registers: ESMA fund and manager registers (Solr application-to-application API).

Cores (all keyless, JSON):
  esma_registers_funds        AIF / EuSEF / EuVECA funds notified by national authorities (~220k docs)
  esma_registers_funds_cbdif  cross-border marketing of AIFs, UCITS, ELTIFs (~283k docs)
  esma_registers_mmf04        authorised EU money market funds (~680 docs)
  esma_registers_upreg        MiFID/UCITS/AIFMD entity register: UCITS management cos, AIFMs, investment firms

Paged with Solr cursorMark (sort id asc), 1000 docs per request, one JSONL file per core.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N docs of every core
  limit=None -> every doc of every core (resumable per core: a finished core has a .done marker)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://registers.esma.europa.eu/solr/%s/select"
CORES = ["esma_registers_funds", "esma_registers_funds_cbdif", "esma_registers_mmf04", "esma_registers_upreg"]
PAGE = 1000


def _core(core, out_dir, limit):
    done = out_dir / (core + ".done")
    dest = out_dir / (core + ".jsonl")
    if limit is None and done.exists():
        return str(dest), 0, None
    cursor, n = "*", 0
    with open(dest, "w", encoding="utf-8") as fh:
        while True:
            rows = PAGE if limit is None else min(PAGE, limit - n)
            data = http.get_json(BASE % core, params={"q": "*:*", "sort": "id asc", "rows": rows, "wt": "json", "cursorMark": cursor})
            docs = data["response"]["docs"]
            for d in docs:
                fh.write(json.dumps(d, ensure_ascii=False) + "\n")
            n += len(docs)
            nxt = data.get("nextCursorMark")
            if not docs or nxt == cursor or (limit is not None and n >= limit):
                total = data["response"]["numFound"]
                break
            cursor = nxt
    if limit is None:
        done.write_text(str(n))
    return str(dest), n, total


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total_docs, notes = [], 0, []
    for core in CORES:
        f, n, total = _core(core, out_dir, limit)
        files.append(f)
        total_docs += n
        notes.append("%s: %s of %s" % (core, n, total))
    return {"files": files, "records": total_docs, "notes": "; ".join(notes)}

"""Fetch esma-prospectus-register-final-terms: ESMA Prospectus III register, final terms.

The register (https://registers.esma.europa.eu/publication/searchRegister?core=esma_registers_priii_documents) is
backed by a keyless Solr core. Each parent record carries `document_rfss_id` = "<fileId>,<checksum>", and the PDF is
served by ESMA itself at /publication/downloadFile?fileId=..&checksum=.. (no login). This fetcher pages the core with
cursorMark in monthly windows (newest first), keeps the metadata as JSONL and downloads the PDF of every record whose
document_type is FTWS (final terms, about 48.7 million records, 2012 to now; the other document types are the separate
source esma-prospectus-register-documents).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest matching records and their PDFs
  limit=None -> every matching record, 2012 to now; resumable (existing PDFs are skipped, per-window cursor in state.json)
"""

import datetime
import json
from pathlib import Path

from ofd import http

SOLR = "https://registers.esma.europa.eu/solr/esma_registers_priii_documents/select"
DL = "https://registers.esma.europa.eu/publication/downloadFile"
ROWS = 200
FL = (
    "id,document_type,document_type_descr,prospectus_type_code,home_member_state_code,approval_filing_date,"
    "party_name,instrument_isins,member_states,national_document_id,document_rfss_id,prospetus_id_fk,"
    "related_prospectuses,is_passported,eu_growth_prosp_cat_descr"
)
FQ_TYPE = "document_type:ftws"


def _windows():
    t = datetime.date.today()
    y, m = t.year, t.month
    while y >= 2012:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        yield "[%d-%02d-01T00:00:00Z TO %d-%02d-01T00:00:00Z}" % (y, m, ny, nm)
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "state.json"
    state = json.loads(state_path.read_text()) if (limit is None and state_path.exists()) else {}
    meta_path = out_dir / "records.jsonl"
    files, n, nbytes = [], 0, 0
    with open(meta_path, "a" if limit is None else "w", encoding="utf-8") as meta:
        for win in _windows():
            if state.get(win) == "done":
                continue
            cursor = state.get(win) or "*"
            while True:
                d = http.get_json(
                    SOLR,
                    params={
                        "q": "type_s:parent",
                        "fq": [FQ_TYPE, "approval_filing_date:" + win],
                        "fl": FL,
                        "wt": "json",
                        "rows": ROWS if limit is None else min(ROWS, limit - n),
                        "sort": "approval_filing_date desc,id asc",
                        "cursorMark": cursor,
                    },
                    timeout=180,
                )
                docs = d["response"]["docs"]
                for doc in docs:
                    meta.write(json.dumps(doc, ensure_ascii=False) + "\n")
                    rid = doc.get("document_rfss_id")
                    if rid and "," in rid:
                        fid, ck = rid.split(",", 1)
                        dest = pdf_dir / ("%s.pdf" % doc["id"])
                        if not dest.exists():
                            r = http.download(DL, dest, params={"fileId": fid, "checksum": ck}, max_bytes=80_000_000)
                            nbytes += r["bytes"]
                        files.append(str(dest))
                    n += 1
                    if limit is not None and n >= limit:
                        break
                nxt = d.get("nextCursorMark")
                if limit is not None and n >= limit:
                    return {
                        "files": [str(meta_path)] + files[:19],
                        "records": n,
                        "notes": "%d records, %d PDFs, %.1f MB downloaded" % (n, len(files), nbytes / 1e6),
                    }
                if not docs or nxt == cursor:
                    break
                cursor = nxt
                state[win] = cursor
                if limit is None:
                    state_path.write_text(json.dumps(state))
            state[win] = "done"
            if limit is None:
                state_path.write_text(json.dumps(state))
    return {
        "files": [str(meta_path)] + files[:19],
        "records": n,
        "notes": "%d records, %d PDFs, %.1f MB downloaded" % (n, len(files), nbytes / 1e6),
    }

"""Fetch bis-entity-list: US export-control and trade restriction lists (BIS Entity List and the Consolidated Screening List).

  1. Consolidated Screening List (CSL), CSV, ~26k rows / 17 MB, published by the International Trade Administration:
     https://data.trade.gov/downloadable_consolidated_screening_list/v1/consolidated.csv
     Contains BIS lists (Entity List, Denied Persons, Unverified, Military End User) plus State (ITAR debarred, ISN) and
     Treasury (SDN, SSI, CMIC...) lists. Columns: source, name, type, programs, addresses, federal_register_notice,
     start_date, license_requirement, license_policy, alt_names, ids, remarks...
  2. The Federal Register rules that add, remove or modify Entity List entries and other EAR export-control rules
     (Bureau of Industry and Security, search term "Entity List"): metadata via the federalregister.gov API and the
     plain-text rule body via raw_text_url.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~N CSL rows (partial download cut at a row boundary) and the N newest rules
  limit=None -> the whole CSL and every matching rule (metadata + full text), resumable (existing rule texts skipped)
"""

import json
from pathlib import Path

from ofd import http

CSL = "https://data.trade.gov/downloadable_consolidated_screening_list/v1/consolidated.csv"
FR = "https://www.federalregister.gov/api/v1/documents.json"
FIELDS = [
    "document_number",
    "title",
    "type",
    "abstract",
    "publication_date",
    "effective_on",
    "agencies",
    "docket_ids",
    "regulation_id_numbers",
    "cfr_references",
    "citation",
    "html_url",
    "pdf_url",
    "raw_text_url",
]
ROW_BYTES = 700  # typical CSL row size, used to turn a row limit into a byte range in sample mode


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "rules").mkdir(parents=True, exist_ok=True)
    csl = out_dir / "consolidated.csv"
    if limit is None:
        if not csl.exists():
            http.download(CSL, csl)
        rows = sum(1 for _ in open(csl, "rb")) - 1
    else:
        raw = http.get(CSL, max_bytes=limit * ROW_BYTES + 4000).content
        cut = raw.rfind(b"\n")
        csl.write_bytes(raw[: cut + 1])  # CSL fields contain no embedded newlines at row level; cut at a row boundary
        rows = csl.read_bytes().count(b"\n") - 1
    files = [str(csl)]
    meta_path = out_dir / "rules_meta.jsonl"
    n_rules, page = 0, 1
    with open(meta_path, "w", encoding="utf-8") as meta:
        while True:
            per = 1000 if limit is None else min(limit, 1000)
            data = http.get_json(
                FR,
                params={
                    "per_page": per,
                    "page": page,
                    "order": "newest",
                    "fields[]": FIELDS,
                    "conditions[agencies][]": "industry-and-security-bureau",
                    "conditions[term]": '"Entity List"',
                },
            )
            for doc in data.get("results") or []:
                meta.write(json.dumps(doc, ensure_ascii=False) + "\n")
                txt = out_dir / "rules" / (doc["document_number"] + ".txt")
                if doc.get("raw_text_url") and not txt.exists():
                    txt.write_bytes(http.get(doc["raw_text_url"]).content)
                n_rules += 1
            if limit is not None or page >= int(data.get("total_pages") or 1):
                break
            page += 1
    files.append(str(meta_path))
    return {
        "files": files,
        "records": rows + n_rules,
        "notes": "%d CSL rows, %d Federal Register rules (of %s matching)" % (rows, n_rules, data.get("count")),
    }

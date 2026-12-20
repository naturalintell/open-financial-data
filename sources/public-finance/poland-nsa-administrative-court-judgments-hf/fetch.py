"""Fetch poland-nsa-administrative-court-judgments-hf: Polish administrative court judgments (NSA and 16 WSA), Hugging Face parquet.

Dataset JuDDGES/pl-nsa (1.9M judgments from orzeczenia.nsa.gov.pl, CBOSA, up to 2025-03), 46 parquet shards of about 700 MB in data/.
Columns include judgment_id, docket_number, judgment_type, judgment_date, court_name, judges, case_type_description (symbol and
subject, e.g. '6110 Podatek od towarow i uslug'), keywords, challenged_authority, decision, text_legal_bases, thesis,
full_text (sentencja), reasons_for_judgment (uzasadnienie), dissenting_opinion.

Raw parquet is saved; decode with pyarrow/duckdb in the parsing stage and keep tax, customs, insurance and financial symbols (61xx, 63xx, 6xxx per the CBOSA symbol list).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest shards (the smallest is 52 MB)
  limit=None -> all shards (about 31 GB), resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

REPO = "JuDDGES/pl-nsa"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/data" % REPO
RAW = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    shards = [(e["path"], e.get("size", 0)) for e in http.get_json(TREE) if e["type"] == "file" and e["path"].endswith(".parquet")]
    if limit is not None:
        shards = sorted(shards, key=lambda x: x[1])[:limit]
    files = []
    for path, size in shards:
        dest = out_dir / path
        if not dest.exists() or dest.stat().st_size != size:
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(RAW + path, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d parquet shards" % len(files)}

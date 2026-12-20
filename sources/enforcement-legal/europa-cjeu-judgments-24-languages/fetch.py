"""Fetch europa-cjeu-judgments-24-languages: Court of Justice of the EU judgments in all 24 EU languages (Hugging Face NCube/europa).

The EUROPA dataset (ACL 2024, keyphrase generation) holds 284,957 judgment-language records (about 19,300 CJEU judgments
x up to 24 languages, scraped from EUR-Lex in 2023). Columns: celex_id, lang, input_text (full judgment text), keyphrases.

  Parquet files  https://huggingface.co/datasets/NCube/europa/resolve/main/data/{train-0000N-of-00009,valid-0000N-of-00006,test-0000N-of-00010}.parquet
  Row preview    https://datasets-server.huggingface.co/first-rows?dataset=NCube/europa&config=default&split={train|valid|test}

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N rows taken from the datasets-server preview of the three splits (the same records as the
                parquet files; the preview is size-capped so it returns a handful of long rows per split)
  limit=None -> downloads the 25 parquet files (5.2 GB). Resumable: finished files are skipped. Reading them needs
                pyarrow or pandas (not installed in the harness), so the raw parquet is saved.
"""

import json
from pathlib import Path

from ofd import http

HF = "https://huggingface.co/datasets/NCube/europa/resolve/main/data/%s-%05d-of-%05d.parquet"
SPLITS = {"train": 9, "valid": 6, "test": 10}
PREVIEW = "https://datasets-server.huggingface.co/first-rows"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        n, files = 0, []
        for split in SPLITS:
            data = http.get_json(PREVIEW, params={"dataset": "NCube/europa", "config": "default", "split": split}, timeout=90)
            dest = out_dir / ("%s.first_rows.jsonl" % split)
            with open(dest, "w", encoding="utf-8") as f:
                for item in data["rows"]:
                    if n >= limit:
                        break
                    f.write(json.dumps(item["row"], ensure_ascii=False) + "\n")
                    n += 1
            files.append(str(dest))
        return {"files": files, "records": n, "notes": "first-rows preview of train, valid and test (same records as the parquet files)"}
    files, got = [], 0
    for split, parts in SPLITS.items():
        for i in range(parts):
            dest = out_dir / ("%s-%05d-of-%05d.parquet" % (split, i, parts))
            if dest.exists():
                continue
            http.download(HF % (split, i, parts), dest, timeout=300)
            got += 1
            if len(files) < 20:
                files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d parquet files downloaded; read with pyarrow" % got}

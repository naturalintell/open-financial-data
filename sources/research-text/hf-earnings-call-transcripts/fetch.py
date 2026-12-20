"""Fetch hf-earnings-call-transcripts: 33,362 earnings call transcripts (2005-2025) for 685 S&P 500 / US large-cap companies.

Hugging Face dataset kurry/sp500_earnings_transcripts (label: MIT; identical mirror Bose345/sp500_earnings_transcripts).
Fields: symbol, company_name, company_id (Capital IQ id), year, quarter, date, content (raw transcript), structured_content
([{speaker, text}]). Single parquet shard parquet_files/part-0.parquet (1.8 GB).
Provenance of the underlying transcripts is not stated on the card; the MIT label covers the compilation only.

fetch(out_dir, limit=None)
  limit=N    -> N transcripts via the keyless datasets-server rows API (JSON lines), spread over the file.
  limit=None -> the full parquet shard, resumable (read with pyarrow in the collection run).
"""

import json
from pathlib import Path

from ofd import http

DS = "kurry/sp500_earnings_transcripts"
ROWS = "https://datasets-server.huggingface.co/rows"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        total = http.get_json("https://datasets-server.huggingface.co/size", params={"dataset": DS})["size"]["dataset"]["num_rows"]
        dest = out_dir / "transcripts_sample.jsonl"
        n = 0
        batches = max(1, limit // 10)
        with open(dest, "w") as f:
            for i in range(batches):
                d = http.get_json(
                    ROWS,
                    params={
                        "dataset": DS,
                        "config": "default",
                        "split": "train",
                        "offset": (total // batches) * i,
                        "length": min(10, limit),
                    },
                    timeout=120,
                )
                for r in d["rows"]:
                    row = r["row"]
                    row.pop("structured_content", None)  # duplicate of content, split by speaker
                    f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
                    n += 1
        return {"files": [str(dest)], "records": n, "notes": "%d of %d transcripts (structured_content dropped in the sample)" % (n, total)}
    dest = out_dir / "part-0.parquet"
    if not dest.exists():
        http.download("https://huggingface.co/datasets/%s/resolve/main/parquet_files/part-0.parquet" % DS, dest, timeout=1800)
    return {"files": [str(dest)], "records": 33362, "notes": "full parquet"}

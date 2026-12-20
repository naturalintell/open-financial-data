"""Fetch tcepi-bidcorpus-brazil-tenders: BidCorpus raw, ~374k sections of Brazilian public tender documents (editais).

Hugging Face dataset tcepi/bidCorpus, config bidCorpus_raw (columns ID-LICITACAO, ID-ARQUIVO, OBJETO, JULGAMENTO,
CONDICAO_PARTICIPACAO, HABILITACAO, CREDENCIAMENTO), licence Apache-2.0. Only the raw config is fetched; the other
configs are labelled subsets derived from it.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N megabytes of the raw CSV (a real, uncut prefix of the same rows as the parquet)
  limit=None -> the 9 raw parquet shards (about 1.8 GB), resumable (existing shards skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/tcepi/bidCorpus/resolve/main/"
TREE = "https://huggingface.co/api/datasets/tcepi/bidCorpus/tree/main/bidCorpus_raw"
CSV = "bidCorpus_csvs/bid_corpus_raw/train.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest = out_dir / "bid_corpus_raw_head.csv"
        res = http.download(BASE + CSV, dest, max_bytes=int(limit) * 1_000_000)
        return {"files": [str(dest)], "records": None, "notes": "first %d MB of the raw CSV (%s bytes)" % (limit, res.get("bytes"))}
    files = []
    for ent in http.get_json(TREE):
        if ent.get("type") == "file" and ent["path"].endswith(".parquet"):
            dest = out_dir / Path(ent["path"]).name
            if not dest.exists() or dest.stat().st_size != ent.get("size"):
                http.download(BASE + ent["path"], dest)
            files.append(str(dest))
    return {"files": files, "records": 373650, "notes": "%d parquet shards (read with pyarrow/pandas)" % len(files)}

"""Fetch hf-fabhaus-equities-5m-enriched: fabhaus/equities_5m_stockprices on Hugging Face.

27 monthly JSONL shards (2024-01 .. 2026-03, 15-23 GB each, about 450 GB), one row per ticker per 5-minute bar, with
technical indicators, macro series and SEC fundamentals joined onto every row. File list from the keyless Hub tree API,
files from https://huggingface.co/datasets/fabhaus/equities_5m_stockprices/resolve/main/<file>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README plus the first N x 1.5 MB of the oldest shard, cut at a line boundary (valid JSONL)
  limit=None -> every shard (resumable: existing files skipped); about 450 GB
"""

from pathlib import Path

from ofd.kit import huggingface


DS = "fabhaus/equities_5m_stockprices"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = huggingface.list_files(DS)
    shards = sorted(x["path"] for x in tree if x["path"].endswith(".jsonl"))
    files = [huggingface.download_file(DS, "README.md", out_dir / "README.md")]
    if limit is not None:
        files.append(huggingface.jsonl_head(DS, shards[0], out_dir / (shards[0] + ".head"), int(max(1, limit) * 1_500_000)))
        return {
            "files": files,
            "records": 1,
            "notes": "head of %s; %d shards, %.0f GB in total" % (shards[0], len(shards), sum(x["size"] for x in tree) / 1e9),
        }
    for p in shards:
        files.append(huggingface.download_file(DS, p, out_dir / p))
    return {"files": files, "records": len(shards), "notes": "%d shards" % len(shards)}

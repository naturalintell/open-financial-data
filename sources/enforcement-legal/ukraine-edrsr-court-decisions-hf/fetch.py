"""Fetch ukraine-edrsr-court-decisions-hf: 6.7M civil and commercial decisions of Ukrainian courts (facts section), Hugging Face parquet.

Dataset overthelex/ua-case-outcome-6m (CC-BY-4.0, ungated), extracted from the State Register of Court Decisions
(reyestr.court.gov.ua, EDRSR). Configs pre_war (2008-2013), hybrid_war (2014-2021), full_scale (2022-2026), each with
train/validation/test parquet shards: text (facts section of the decision, full length), label (approved / dismissed /
partial), jurisdiction (civil / commercial), adjudication_date, doc_id.

The shards are saved as raw parquet (decode with pyarrow or duckdb in the parsing stage).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest parquet shards of the repository
  limit=None -> every shard of the three configs (about 36 GB), resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

REPO = "overthelex/ua-case-outcome-6m"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/" % REPO
RAW = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
CONFIGS = ("pre_war", "hybrid_war", "full_scale")


def _shards():
    out = []
    for c in CONFIGS:
        for e in http.get_json(TREE + c):
            if e["type"] == "file" and e["path"].endswith(".parquet"):
                out.append((e["path"], e.get("size", 0)))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    shards = _shards()
    if limit is not None:
        shards = sorted(shards, key=lambda x: x[1])[:limit]
    files = []
    for path, size in shards:
        dest = out_dir / path
        if not dest.exists() or dest.stat().st_size == 0:
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(RAW + path, dest)
        files.append(str(dest))
    return {"files": files[:30], "records": len(files), "notes": "%d parquet shards" % len(files)}

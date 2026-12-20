"""Fetch hf-fabhaus-equities-5m-options: fabhaus/equities_5m_options on Hugging Face.

5-minute OHLCV bars for US listed equity option contracts (about 13.3k underlyings), 2024-01 to 2026-03, one JSONL
file per month (27 shards, 60.6 GB, about 77 million rows). Each row repeats strike, expiry, side parsed from the OCC
symbol plus macro_ columns (CPI, unemployment, rates) as-of the bar date.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README plus the first N MB (default 3) of the first monthly JSONL shard, cut at a line end
  limit=None -> every *.jsonl shard (resumable: existing files are skipped), about 60 GB
"""

from pathlib import Path

from ofd import http
from ofd.kit import huggingface

DS = "fabhaus/equities_5m_options"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = huggingface.list_files(DS)
    shards = sorted((x for x in tree if x["path"].endswith(".jsonl")), key=lambda x: x["path"])
    readme = out_dir / "README.md"
    if not readme.exists():
        http.download(huggingface.resolve_url(DS, "README.md"), readme)
    files = [str(readme)]
    if limit is not None:
        # a mid-year shard so the sample has several expiries and strikes, not just the first bars of January
        first = shards[min(len(shards) - 1, 12)]
        dest = out_dir / first["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = http.get(huggingface.resolve_url(DS, first["path"]), max_bytes=max(1, limit) * 1_000_000)
        data = huggingface.cut_at_last_newline(r.content)
        dest.write_bytes(data)
        files.append(str(dest))
        return {
            "files": files,
            "records": data.count(b"\n"),
            "notes": "first %.1f MB of %s; repo has %d shards, %.1f GB"
            % (len(data) / 1e6, first["path"], len(shards), sum(x["size"] for x in shards) / 1e9),
        }
    for x in shards:
        dest = out_dir / x["path"]
        if not dest.exists():
            http.download(huggingface.resolve_url(DS, x["path"]), dest)
        files.append(str(dest))
    return {"files": files, "records": len(shards), "notes": "%d monthly shards" % len(shards)}

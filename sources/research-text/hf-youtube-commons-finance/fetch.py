"""Fetch hf-youtube-commons-finance: PleIAs/YouTube-Commons, transcripts of CC-BY YouTube videos (finance share).

The Hub repo holds 439 parquet shards (about 163 GB, about 50,000 rows each: video_id, title, text, channel,
channel_id, date, license, original_language, transcription_language, word_count, character_count). Every video
appears once per language of transcript: the original-language transcript plus automatic translations.

Per run the fetcher saves:
  card.json    Hub metadata (licence tag, downloads)
  files.json   repo file tree with shard sizes
  shards/cctube_<n>.parquet   raw parquet (sample: shard 0 cut to 8 MB; full: all shards, resumable)
Selecting the finance share needs a parquet reader (pyarrow or DuckDB) and is described in
source.json construction.steps; this fetcher is standard-library only and stores raw shards.

fetch(out_dir, limit=None)
  limit=N    -> N shards, each truncated to 8 MB
  limit=None -> every shard (163 GB), skipping files that already exist
"""

import json
from pathlib import Path

from ofd import http

REPO = "PleIAs/YouTube-Commons"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "shards").mkdir(parents=True, exist_ok=True)
    card = http.get_json("https://huggingface.co/api/datasets/" + REPO)
    (out_dir / "card.json").write_text(json.dumps(card), encoding="utf-8")
    tree = http.get_json("https://huggingface.co/api/datasets/%s/tree/main" % REPO, params={"recursive": "true"})
    (out_dir / "files.json").write_text(json.dumps(tree), encoding="utf-8")
    shards = [t for t in tree if t.get("type") == "file" and t["path"].endswith(".parquet")]
    shards.sort(key=lambda t: int(t["path"].split("_")[-1].split(".")[0]))
    total = sum(t["size"] for t in shards)
    if limit is not None:
        shards = shards[:limit]
    files = [str(out_dir / "card.json"), str(out_dir / "files.json")]
    for t in shards:
        dest = out_dir / "shards" / t["path"]
        if not (dest.exists() and dest.stat().st_size > 0):
            http.download(
                "https://huggingface.co/datasets/%s/resolve/main/%s" % (REPO, t["path"]),
                dest,
                max_bytes=8_000_000 if limit is not None else None,
            )
        files.append(str(dest))
    return {
        "files": files,
        "records": len(shards),
        "notes": "%d shards fetched; repo has %.0f GB of parquet; licence tag %s"
        % (len(shards), total / 1e9, (card.get("cardData") or {}).get("license")),
    }

"""Fetch financial-news-multisource-hf: 57.1M news rows, 1990-2025, merged from 24 public news datasets (Hugging Face
Brianferrell787/financial-news-multisource; licence label "other", per-source terms).

Gated dataset (access "auto"): a Hugging Face account must accept the terms on the dataset page, then HF_TOKEN is sent as a
Bearer header. 157 parquet files under data/<subset>/<subset>.NNN.parquet; subsets include fnspid_news (59 shards),
bloomberg_reuters (17), frontpage_news, headlines_10sites_2007_2022, nyt_headlines_1990_2020, nyt_articles_2000_present,
all_the_news_2, benzinga_6000stocks, cnbc_headlines, yahoo_finance_articles, wikinews_articles, reddit_finance_sp500 ...

fetch(out_dir, limit=None)
  limit=N    -> the first 8 MB of the first N parquet shards (a truncated parquet is not readable; the sample only proves
                access, the size is what matters), plus the file listing with sizes.
  limit=None -> every parquet shard, resumable.
"""

import json
from pathlib import Path

from ofd import config, http

DS = "Brianferrell787/financial-news-multisource"


def fetch(out_dir, limit=None):
    token = config.require("HF_TOKEN", "Hugging Face read token for an account that accepted the dataset terms (see manual_setup.steps)")
    hdr = {"Authorization": "Bearer " + token}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = http.get_json("https://huggingface.co/api/datasets/%s" % DS, params={"blobs": "true"}, headers=hdr)
    shards = [s for s in info["siblings"] if s["rfilename"].endswith(".parquet")]
    (out_dir / "listing.json").write_text(json.dumps([{"path": s["rfilename"], "size": s.get("size")} for s in shards]))
    files = [str(out_dir / "listing.json")]
    if limit is not None:
        shards = shards[:limit]
    for s in shards:
        dest = out_dir / s["rfilename"]
        if dest.exists():
            continue
        http.download(
            "https://huggingface.co/datasets/%s/resolve/main/%s" % (DS, s["rfilename"]),
            dest,
            headers=hdr,
            max_bytes=8_000_000 if limit is not None else None,
            timeout=900,
        )
        files.append(str(dest))
    return {"files": files[:50], "records": len(shards), "notes": "%d parquet shards" % len(shards)}

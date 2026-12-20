"""Fetch dolma3-pool-cc-finance-business: Dolma 3 pool: Common Crawl web text in the WebOrganizer topic finance_and_business

Hugging Face allenai/dolma3_pool (ODC-By 1.0). The Common Crawl part of the pool (104 dumps, English, exact + MinHash +
substring deduplicated across all dumps) is stored in folders data/common_crawl-<topic>-<vigintile>; the topic
finance_and_business has vigintile folders 0002..0019 of *.jsonl.zst shards. Each record carries a `weborganizer`
topic probability and a `dolma2_qc` quality score in its metadata.

  tree : https://huggingface.co/api/datasets/allenai/dolma3_pool/tree/main/data/common_crawl-finance_and_business-<q>?limit=1000 (+ Link rel=next)
  file : https://huggingface.co/datasets/allenai/dolma3_pool/resolve/main/data/<folder>/<shard>.jsonl.zst

fetch(out_dir, limit=None)
  limit=N    -> sample: N shard files spread across the listing, each cut to its first 2 MB, decoded to
                JSON lines (needs the `zstd` binary for .zst; otherwise the raw prefix is kept) - same listing and
                requests as the full run, fewer of them.
  limit=None -> every shard of the selected partitions, resumable (existing files are skipped), kept as the
                original compressed files. Finance selection is a downstream step (see source.json size.method).
"""

from pathlib import Path

from ofd.kit import huggingface, shards


REPO = "allenai/dolma3_pool"
TOPIC = "common_crawl-finance_and_business"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/data/%s-%s"
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/%s"
VIGINTILES = ["%04d" % i for i in range(2, 20)]


def _list_folder(q, max_pages=None):
    entries = huggingface.list_paged(TREE % (REPO, TOPIC, q) + "?limit=1000", max_pages=max_pages)
    return [(x["path"], x.get("size", 0)) for x in entries if x.get("type") == "file"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        folders = shards.spread(VIGINTILES, max(1, limit))
        urls = []
        for q in folders:
            fl = _list_folder(q, max_pages=1)
            urls.append(RESOLVE % (REPO, shards.spread([p for p, _ in fl], 3)[1]))
        files, docs, notes = shards.sample_shards(urls, len(urls), "zst", out_dir)
        return {
            "files": files,
            "records": docs,
            "notes": "%d shards from vigintile folders %s; %s" % (len(urls), folders, "; ".join(notes) or "decoded prefixes"),
        }
    manifest, urls = [], []
    for q in VIGINTILES:
        for p, s in _list_folder(q):
            manifest.append({"path": p, "size": s})
            urls.append(RESOLVE % (REPO, p))
    files = shards.download_shards(urls, out_dir, manifest)
    return {
        "files": files[:50],
        "records": len(urls),
        "notes": "%d shards listed (%.2f TB), %d downloaded this run" % (len(urls), sum(m["size"] for m in manifest) / 1e12, len(files)),
    }

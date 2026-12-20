"""Fetch dclm-baseline-finance: DCLM-Baseline 1.0: fastText-quality-filtered, deduplicated Common Crawl text

Hugging Face mlfoundations/dclm-baseline-1.0 (CC-BY-4.0): about 4T tokens from 2013-2022 Common Crawl dumps selected
by the DCLM fastText classifier, in global_shard_*/local_shard_* folders of *.jsonl.zst.

  tree : https://huggingface.co/api/datasets/mlfoundations/dclm-baseline-1.0/tree/main?recursive=true&limit=1000 (+ Link rel=next)
  file : https://huggingface.co/datasets/mlfoundations/dclm-baseline-1.0/resolve/main/<path>

fetch(out_dir, limit=None)
  limit=N    -> sample: N shard files spread across the listing, each cut to its first 2 MB, decoded to
                JSON lines (needs the `zstd` binary for .zst; otherwise the raw prefix is kept) - same listing and
                requests as the full run, fewer of them.
  limit=None -> every shard of the selected partitions, resumable (existing files are skipped), kept as the
                original compressed files. Finance selection is a downstream step (see source.json size.method).
"""

from pathlib import Path

from ofd.kit import huggingface, shards


REPO = "mlfoundations/dclm-baseline-1.0"
TREE = "https://huggingface.co/api/datasets/%s/tree/main?recursive=true&limit=1000" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/%s"


def _list(max_pages=None):
    entries = huggingface.list_paged(TREE, max_pages=max_pages)
    return [(x["path"], x.get("size", 0)) for x in entries if x.get("type") == "file" and x["path"].endswith(".zst")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        fl = _list(max_pages=2)
        urls = [RESOLVE % (REPO, p) for p, _ in fl]
        files, docs, notes = shards.sample_shards(urls, limit, "zst", out_dir)
        return {
            "files": files,
            "records": docs,
            "notes": "%d shards from the first listing pages; %s" % (limit, "; ".join(notes) or "decoded prefixes"),
        }
    fl = _list()
    urls = [RESOLVE % (REPO, p) for p, _ in fl]
    files = shards.download_shards(urls, out_dir, [{"path": p, "size": s} for p, s in fl])
    return {
        "files": files[:50],
        "records": len(urls),
        "notes": "%d shards (%.2f TB), %d downloaded this run" % (len(urls), sum(s for _, s in fl) / 1e12, len(files)),
    }
